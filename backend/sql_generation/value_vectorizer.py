"""
Individual Value Vectorization Module

Handles vectorization of unique values from medium-cardinality columns.
This enables semantic matching and validation of categorical values.
"""

from typing import Dict, List, Tuple, Any, Optional
import numpy as np
import os
from openai import OpenAI
from pgvector_store import get_db_connection
from .csv_analyzer import sanitize_column_name


def _env_bool(name: str, default: bool = False) -> bool:
    """Read a boolean-ish environment variable."""
    return str(os.getenv(name, str(default))).strip().lower() in {"1", "true", "yes", "y", "on"}


def _env_int(name: str, default: int) -> int:
    """Read an integer environment variable with a safe fallback."""
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


# Guardrails to keep ingestion fast and avoid thousands of OpenAI calls on large columns
VALUE_VECTORIZER_MAX_VALUES = _env_int("VALUE_VECTORIZER_MAX_VALUES", 500)
VALUE_VECTORIZER_ENABLE_OPENAI = _env_bool("VALUE_VECTORIZER_ENABLE_OPENAI", False)
VALUE_VECTORIZER_OPENAI_MAX_VALUES = _env_int("VALUE_VECTORIZER_OPENAI_MAX_VALUES", 50)


def detect_medium_cardinality_columns(analysis: Dict[str, Any], min_ratio: float = 0.005, max_ratio: float = None) -> Dict[str, Dict[str, Any]]:
    """
    Identify columns suitable for value vectorization.

    Medium-cardinality columns have:
    - Uniqueness ratio between min_ratio and max_ratio (dynamic based on dataset size)
    - Categorical, text, or suitable integer data type
    - Not too sparse (at least 2 unique values)

    Args:
        analysis: Column analysis from CSV analyzer
        min_ratio: Minimum uniqueness ratio (default 0.5%)
        max_ratio: Maximum uniqueness ratio (dynamic: 80% for <100 rows, 60% for <1000 rows, 40% for larger)

    Returns:
        Dictionary mapping column names to their cardinality info and selection reason
    """
    columns_dict = analysis.get('columns', {})
    row_count = analysis.get('row_count', 0)

    # Dynamic max_ratio based on dataset size
    if max_ratio is None:
        if row_count < 100:
            max_ratio = 0.80  # 80% for small datasets
        elif row_count < 1000:
            max_ratio = 0.60  # 60% for medium datasets
        else:
            max_ratio = 0.40  # 40% for large datasets

    print(f"[VECTORIZER] Dataset size: {row_count} rows, using max_ratio: {max_ratio:.1%}")

    medium_cardinality = {}

    for col_name, col_analysis in columns_dict.items():
        unique_count = col_analysis.get('unique_count', 0)
        data_type = col_analysis.get('data_type', '').lower()

        # Calculate uniqueness ratio
        if row_count > 0:
            uniqueness_ratio = unique_count / row_count
        else:
            uniqueness_ratio = 0

        # Decision criteria
        decision = {
            'column_name': col_name,
            'data_type': data_type,
            'unique_count': unique_count,
            'uniqueness_ratio': uniqueness_ratio,
            'uniqueness_percentage': uniqueness_ratio * 100,
            'selected': False,
            'reason': '',
            'sample_values': col_analysis.get('sample_values', [])[:5]
        }

        # Apply selection criteria
        # Accept categorical, text, and integer types (integers can represent codes/IDs)
        if data_type not in ['text', 'string', 'categorical', 'integer']:
            decision['reason'] = f'Data type not suitable for vectorization (type: {data_type})'
        elif unique_count < 2:
            decision['reason'] = f'Too few unique values ({unique_count} < 2)'
        elif uniqueness_ratio < min_ratio:
            decision['reason'] = f'Uniqueness too low ({uniqueness_ratio:.1%} < {min_ratio:.1%})'
        elif uniqueness_ratio > max_ratio:
            decision['reason'] = f'Uniqueness too high ({uniqueness_ratio:.1%} > {max_ratio:.1%})'
        else:
            decision['selected'] = True
            decision['reason'] = f'Selected for vectorization (uniqueness: {uniqueness_ratio:.1%})'

        medium_cardinality[col_name] = decision

        # Debug logging
        print(f"[VECTORIZER] Column '{col_name}': {data_type} type, {unique_count} unique, {uniqueness_ratio:.1%} uniqueness -> {'SELECTED' if decision['selected'] else 'REJECTED'} ({decision['reason']})")

    selected_count = sum(1 for d in medium_cardinality.values() if d['selected'])
    total_count = len(medium_cardinality)
    print(f"[VECTORIZER] Analysis complete: {selected_count}/{total_count} columns selected for vectorization")

    return medium_cardinality


def extract_column_values(values_list: List[Any], frequencies: Optional[Dict[str, int]] = None) -> List[Dict[str, Any]]:
    """
    Extract and prepare unique values with their metadata.

    Args:
        values_list: List of unique values from a column
        frequencies: Optional dict mapping values to their frequency counts

    Returns:
        List of dicts containing value and its metadata
    """
    extracted = []

    for value in values_list:
        if value is None or (isinstance(value, float) and np.isnan(value)):
            continue

        # Convert to string for vectorization
        value_str = str(value).strip()
        if not value_str:
            continue

        frequency = 1
        if frequencies and value_str in frequencies:
            frequency = frequencies[value_str]

        extracted.append({
            'value': value_str,
            'frequency': frequency
        })

    return extracted


def vectorize_values(values_with_meta: List[Dict[str, Any]],
                    column_name: str,
                    dataset_name: str,
                    return_plan: bool = False) -> Any:
    """
    Generate embeddings for a list of unique values.

    For now, returns values with placeholder embeddings.
    In production, would call OpenAI API to generate real embeddings.

    Args:
        values_with_meta: List of dicts with 'value' and 'frequency'
        column_name: Name of the column
        dataset_name: Name of the dataset
        return_plan: When True, also return the plan used for embeddings/truncation

    Returns:
        List of dicts ready for storage with embeddings (and optional plan)
    """
    values_with_meta, plan = _plan_value_vectorization(values_with_meta, column_name)

    embedding_fn = _generate_real_embedding if plan["embedding_strategy"] == "openai" else _generate_placeholder_embedding

    vectorized = []

    for item in values_with_meta:
        value = item['value']
        frequency = item['frequency']

        # Create document for embedding
        doc_text = f"{value} (in column {column_name} of {dataset_name})"

        # Generate embedding using the selected strategy
        embedding = embedding_fn(doc_text)

        vectorized.append({
            'value': value,
            'doc_text': doc_text,
            'frequency': frequency,
            'embedding': embedding
        })

    if return_plan:
        return vectorized, plan
    return vectorized


def _plan_value_vectorization(values_with_meta: List[Dict[str, Any]], column_name: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Decide how many values to embed and whether to call OpenAI or use placeholders.
    Keeps ingestion responsive by capping high-cardinality columns and defaulting to fast embeddings.
    """
    # Sort by frequency so we keep the most common values when truncating
    ordered_values = sorted(values_with_meta, key=lambda x: x.get("frequency", 0), reverse=True)
    original_count = len(ordered_values)

    plan: Dict[str, Any] = {
        "embedding_strategy": "placeholder",
        "embedding_strategy_reason": "",
        "original_unique_values": original_count,
        "values_considered": original_count,
    }

    if VALUE_VECTORIZER_MAX_VALUES and original_count > VALUE_VECTORIZER_MAX_VALUES:
        ordered_values = ordered_values[:VALUE_VECTORIZER_MAX_VALUES]
        plan["values_considered"] = len(ordered_values)
        plan["truncated_from"] = original_count
        print(f"[VECTORIZER] Column '{column_name}': limiting value embeddings to top {plan['values_considered']} of {original_count} (set VALUE_VECTORIZER_MAX_VALUES to adjust)")

    openai_key_present = bool(os.getenv("OPENAI_API_KEY"))
    openai_allowed = VALUE_VECTORIZER_ENABLE_OPENAI and openai_key_present

    if openai_allowed and plan["values_considered"] <= VALUE_VECTORIZER_OPENAI_MAX_VALUES:
        plan["embedding_strategy"] = "openai"
    else:
        if not VALUE_VECTORIZER_ENABLE_OPENAI:
            plan["embedding_strategy_reason"] = "OpenAI disabled (set VALUE_VECTORIZER_ENABLE_OPENAI=1 to opt in)"
        elif not openai_key_present:
            plan["embedding_strategy_reason"] = "Missing OPENAI_API_KEY"
        elif plan["values_considered"] > VALUE_VECTORIZER_OPENAI_MAX_VALUES:
            plan["embedding_strategy_reason"] = f"Exceeded VALUE_VECTORIZER_OPENAI_MAX_VALUES ({plan['values_considered']} > {VALUE_VECTORIZER_OPENAI_MAX_VALUES})"

    if plan["embedding_strategy"] == "openai":
        print(f"[VECTORIZER] Column '{column_name}': using OpenAI embeddings for {plan['values_considered']} values")
    else:
        reason = plan.get("embedding_strategy_reason") or "Using placeholder embeddings for speed"
        print(f"[VECTORIZER] Column '{column_name}': using placeholder embeddings for {plan['values_considered']} values ({reason})")

    return ordered_values, plan


def _generate_real_embedding(text: str) -> List[float]:
    """
    Generate a real embedding using OpenAI's embedding API.
    Falls back to placeholder if OpenAI API is not available.
    """
    try:
        # Initialize OpenAI client
        client = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))

        # Generate embedding using OpenAI
        response = client.embeddings.create(
            model="text-embedding-3-small",  # More cost-effective than ada-002
            input=text
        )

        return response.data[0].embedding

    except Exception as e:
        print(f"[VECTORIZER] OpenAI API error, falling back to placeholder: {str(e)}")
        return _generate_placeholder_embedding(text)


def _generate_placeholder_embedding(text: str, dimensions: int = 1536) -> List[float]:
    """
    Generate a placeholder embedding for testing.

    In production, this should call OpenAI's embedding API.
    This creates a simple but deterministic embedding based on the text.
    """
    import hashlib

    # Create a seed from the text
    seed = int(hashlib.md5(text.encode()).hexdigest(), 16) % (2**31)

    # Use numpy to generate deterministic random vector
    rng = np.random.RandomState(seed)
    embedding = rng.randn(dimensions)

    # Normalize to unit length
    norm = np.linalg.norm(embedding)
    if norm > 0:
        embedding = embedding / norm

    return embedding.tolist()


def store_value_vectors(dataset_id: int,
                       column_name: str,
                       vectorized_values: List[Dict[str, Any]],
                       db_connection) -> int:
    """
    Store value vectors in the pgvector database.

    Args:
        dataset_id: ID of the dataset
        column_name: Name of the column
        vectorized_values: List of dicts with 'value', 'frequency', and 'embedding'
        db_connection: PostgreSQL connection

    Returns:
        Count of vectors stored
    """
    stored_count = 0

    try:
        with db_connection.cursor() as cur:
            for item in vectorized_values:
                value = item['value']
                frequency = item['frequency']
                embedding = item['embedding']

                # Convert embedding to pgvector format
                embedding_str = '[' + ','.join(str(x) for x in embedding) + ']'

                # Store in value_embeddings table
                cur.execute("""
                    INSERT INTO value_embeddings
                    (dataset_id, column_name, value, frequency, embedding)
                    VALUES (%s, %s, %s, %s, %s::vector)
                    ON CONFLICT (dataset_id, column_name, value)
                    DO UPDATE SET frequency = EXCLUDED.frequency
                """, (dataset_id, column_name, value, frequency, embedding_str))

                stored_count += 1

            db_connection.commit()

    except Exception as e:
        print(f"Error storing value vectors: {str(e)}")
        db_connection.rollback()
        raise

    return stored_count


def search_similar_values(dataset_id: int,
                         column_name: str,
                         search_value: str,
                         db_connection,
                         top_k: int = 5,
                         similarity_threshold: float = 0.3) -> Dict[str, Any]:
    """
    Search for similar values in a column using vector similarity.

    Args:
        dataset_id: ID of the dataset
        column_name: Name of the column to search
        search_value: Value to search for
        db_connection: PostgreSQL connection
        top_k: Number of top results to return (for suggestions below threshold)
        similarity_threshold: Minimum similarity score (0-1)

    Returns:
        Dictionary with:
        - 'threshold_matches': List of values meeting the threshold
        - 'suggested_matches': List of next top_k closest values (below threshold)
    """
    # Generate embedding for search value
    search_embedding = _generate_real_embedding(search_value)
    embedding_str = '[' + ','.join(str(x) for x in search_embedding) + ']'

    try:
        with db_connection.cursor() as cur:
            # Fetch more results than needed to separate threshold matches from suggestions
            fetch_limit = 100  # Fetch more to ensure we have enough suggestions

            # Use vector similarity search
            cur.execute("""
                SELECT
                    value,
                    frequency,
                    1 - (embedding <=> %s::vector) as similarity_score
                FROM value_embeddings
                WHERE dataset_id = %s AND column_name = %s
                ORDER BY embedding <=> %s::vector
                LIMIT %s
            """, (embedding_str, dataset_id, column_name, embedding_str, fetch_limit))

            all_results = []
            for row in cur.fetchall():
                value, frequency, similarity = row
                all_results.append({
                    'value': value,
                    'frequency': frequency,
                    'similarity_score': float(similarity),
                    'match_percentage': float(similarity * 100)
                })

            # Separate threshold matches from suggestions
            threshold_matches = [r for r in all_results if r['similarity_score'] >= similarity_threshold]
            below_threshold = [r for r in all_results if r['similarity_score'] < similarity_threshold]

            # Get top_k suggestions from below threshold
            suggested_matches = below_threshold[:top_k]

            return {
                'threshold_matches': threshold_matches,
                'suggested_matches': suggested_matches,
                'threshold': similarity_threshold,
                'total_threshold_matches': len(threshold_matches),
                'total_suggestions': len(suggested_matches)
            }

    except Exception as e:
        print(f"Error searching similar values: {str(e)}")
        return {
            'threshold_matches': [],
            'suggested_matches': [],
            'threshold': similarity_threshold,
            'error': str(e)
        }


def search_across_all_columns(dataset_id: int,
                             search_query: str,
                             db_connection,
                             top_k: int = 10,
                             similarity_threshold: float = 0.3) -> Dict[str, List[Dict[str, Any]]]:
    """
    Search for similar values across all vectorized columns in a dataset using semantic similarity.

    Args:
        dataset_id: ID of the dataset
        search_query: Natural language query to search for
        db_connection: PostgreSQL connection
        top_k: Number of top results to return per column
        similarity_threshold: Minimum similarity score (0-1)

    Returns:
        Dictionary mapping column names to their similar values with scores
    """
    # Generate embedding for search query
    search_embedding = _generate_real_embedding(search_query)
    embedding_str = '[' + ','.join(str(x) for x in search_embedding) + ']'

    results = {}

    try:
        with db_connection.cursor() as cur:
            # First, get all available columns for this dataset
            cur.execute("""
                SELECT DISTINCT column_name
                FROM value_embeddings
                WHERE dataset_id = %s
                ORDER BY column_name
            """, (dataset_id,))

            columns = [row[0] for row in cur.fetchall()]

            # Search each column separately
            for column_name in columns:
                cur.execute("""
                    SELECT
                        value,
                        frequency,
                        1 - (embedding <=> %s::vector) as similarity_score
                    FROM value_embeddings
                    WHERE dataset_id = %s AND column_name = %s
                      AND 1 - (embedding <=> %s::vector) >= %s
                    ORDER BY embedding <=> %s::vector
                    LIMIT %s
                """, (embedding_str, dataset_id, column_name, embedding_str, similarity_threshold, embedding_str, top_k))

                column_results = []
                for row in cur.fetchall():
                    value, frequency, similarity = row
                    column_results.append({
                        'value': value,
                        'frequency': frequency,
                        'similarity_score': float(similarity),
                        'match_percentage': float(similarity * 100)
                    })

                if column_results:  # Only include columns with results
                    results[column_name] = column_results

        return results

    except Exception as e:
        print(f"Error searching across all columns: {str(e)}")
        return {}


def get_vectorized_columns_info(dataset_id: int, db_connection) -> Dict[str, Dict[str, Any]]:
    """
    Get information about all vectorized columns for a dataset.

    Args:
        dataset_id: ID of the dataset
        db_connection: PostgreSQL connection

    Returns:
        Dictionary mapping column names to their vectorization stats
    """
    try:
        with db_connection.cursor() as cur:
            cur.execute("""
                SELECT
                    column_name,
                    COUNT(*) as value_count,
                    SUM(frequency) as total_frequency,
                    MAX(frequency) as max_frequency,
                    MIN(frequency) as min_frequency,
                    AVG(frequency) as avg_frequency
                FROM value_embeddings
                WHERE dataset_id = %s
                GROUP BY column_name
                ORDER BY value_count DESC
            """, (dataset_id,))

            columns_info = {}
            for row in cur.fetchall():
                col_name = row[0]
                columns_info[col_name] = {
                    'column_name': col_name,
                    'unique_vectorized_values': row[1],
                    'total_occurrences': row[2],
                    'max_frequency': row[3],
                    'min_frequency': row[4],
                    'avg_frequency': float(row[5]) if row[5] else 0
                }

            return columns_info

    except Exception as e:
        print(f"Error retrieving vectorized columns info: {str(e)}")
        return {}


def get_column_value_samples(dataset_id: int,
                            column_name: str,
                            db_connection,
                            limit: int = 50,
                            order_by: str = 'frequency') -> List[Dict[str, Any]]:
    """
    Get sample values from a vectorized column.

    Args:
        dataset_id: ID of the dataset
        column_name: Name of the column
        db_connection: PostgreSQL connection
        limit: Maximum number of values to return
        order_by: Sort by 'frequency' (default) or 'value'

    Returns:
        List of values with their frequencies
    """
    order_clause = 'frequency DESC' if order_by == 'frequency' else 'value ASC'

    try:
        with db_connection.cursor() as cur:
            cur.execute(f"""
                SELECT value, frequency
                FROM value_embeddings
                WHERE dataset_id = %s AND column_name = %s
                ORDER BY {order_clause}
                LIMIT %s
            """, (dataset_id, column_name, limit))

            results = []
            for row in cur.fetchall():
                results.append({
                    'value': row[0],
                    'frequency': row[1]
                })

            return results

    except Exception as e:
        print(f"Error retrieving column value samples: {str(e)}")
        return []


def delete_dataset_vectors(dataset_id: int, db_connection) -> int:
    """
    Delete all value vectors for a dataset.

    Args:
        dataset_id: ID of the dataset
        db_connection: PostgreSQL connection

    Returns:
        Count of vectors deleted
    """
    try:
        with db_connection.cursor() as cur:
            cur.execute("""
                DELETE FROM value_embeddings
                WHERE dataset_id = %s
            """, (dataset_id,))

            deleted_count = cur.rowcount
            db_connection.commit()

            return deleted_count

    except Exception as e:
        print(f"Error deleting dataset vectors: {str(e)}")
        db_connection.rollback()
        return 0
