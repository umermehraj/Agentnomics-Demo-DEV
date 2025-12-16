import pandas as pd
from llama_index.core.schema import Document
import io

def ingest_tabular_as_documents(file_path: str, group_size: int = 1):
    try:
        if file_path.endswith(".xlsx") or file_path.endswith(".xls"):
            df = pd.read_excel(file_path)
        elif file_path.endswith(".tsv"):
            df = pd.read_csv(file_path, sep="\t")
        else:
            df = pd.read_csv(file_path)
        print(f"Loaded {df.shape[0]} rows and {df.shape[1]} columns from {file_path}")
    except Exception as e:
        print(f"Failed to read tabular file: {e}")
        return []

    documents = []
    total_rows = df.shape[0]
    for start in range(0, total_rows, group_size):
        chunk = df.iloc[start:start + group_size]
        text_blocks = []
        for idx, row in chunk.iterrows():
            row_text = "\n".join(f"{str(col).strip()}: {val}" for col, val in row.items() if pd.notna(val))
            text_blocks.append(f"Row {idx}:\n{row_text}")
        full_text = "\n\n".join(text_blocks)

        metadata = {
            "rows": f"{start}-{min(start + group_size - 1, total_rows - 1)}",
            "source_file": file_path
        }

        documents.append(Document(text=full_text, metadata=metadata))

    return documents


def ingest_tabular_as_documents_from_bytes(file_content: bytes, group_size: int = 1):
    """
    Ingest tabular data from bytes instead of file path

    Args:
        file_content: CSV file content as bytes
        group_size: Number of rows to group per document chunk

    Returns:
        List of Document objects
    """
    try:
        df = pd.read_csv(io.BytesIO(file_content))
        print(f"Loaded {df.shape[0]} rows and {df.shape[1]} columns from bytes")
    except Exception as e:
        print(f"Failed to read tabular data from bytes: {e}")
        return []

    documents = []
    total_rows = df.shape[0]
    for start in range(0, total_rows, group_size):
        chunk = df.iloc[start:start + group_size]
        text_blocks = []
        for idx, row in chunk.iterrows():
            row_text = "\n".join(f"{str(col).strip()}: {val}" for col, val in row.items() if pd.notna(val))
            text_blocks.append(f"Row {idx}:\n{row_text}")
        full_text = "\n\n".join(text_blocks)

        metadata = {
            "rows": f"{start}-{min(start + group_size - 1, total_rows - 1)}",
            "source": "uploaded_file"
        }

        documents.append(Document(text=full_text, metadata=metadata))

    return documents
