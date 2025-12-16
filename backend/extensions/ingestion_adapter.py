"""
Adapter for integrating DataSource extensions with the existing ingestion pipeline.

This module bridges DataSource instances with ingest_csv_for_sql to enable
extensible data source ingestion while maintaining backward compatibility.
"""

import logging
from typing import Dict, Any, Optional
from datetime import datetime
from extensions.factory import DataSourceFactory
from models_phase1 import DataSource as DataSourceModel, db

logger = logging.getLogger(__name__)


def ingest_from_data_source(
    data_source_id: int,
    dataset_name: str,
    parent_agent_id: Optional[int] = None
) -> Dict[str, Any]:
    """
    Ingest data from a registered DataSource.

    This is the main entry point for Phase 3 ingestion. It:
    1. Loads the DataSource record
    2. Creates an extension instance via DataSourceFactory
    3. Validates the extension
    4. Calls extension.ingest() to get CSV bytes
    5. Passes to ingest_csv_for_sql for table creation and processing

    Args:
        data_source_id: ID of the DataSource record
        dataset_name: Name for the dataset/report
        parent_agent_id: Optional parent agent for hierarchy

    Returns:
        Dictionary with ingestion results (same format as ingest_csv_for_sql)

    Raises:
        ValueError if DataSource not found or invalid
    """
    try:
        logger.info(f"[ingest_from_data_source] Starting ingestion for DataSource {data_source_id}")

        # Load DataSource record
        data_source = DataSourceModel.query.get(data_source_id)
        if not data_source:
            raise ValueError(f"DataSource {data_source_id} not found")

        logger.info(f"[ingest_from_data_source] Found DataSource: {data_source.display_name}")

        # Create extension instance
        extension = DataSourceFactory.create_from_registry(
            extension_type=data_source.extension_type,
            config=data_source.config
        )

        logger.info(f"[ingest_from_data_source] Created extension: {extension.extension_type}")

        # Validate extension
        is_valid, error_message = extension.validate()
        if not is_valid:
            raise ValueError(f"DataSource validation failed: {error_message}")

        logger.info(f"[ingest_from_data_source] DataSource validation successful")

        # Ingest data
        csv_bytes = extension.ingest()
        logger.info(f"[ingest_from_data_source] Ingested {len(csv_bytes)} bytes")

        # Update DataSource status
        data_source.status = "active"
        data_source.status_message = None
        data_source.last_synced_at = datetime.utcnow()
        db.session.commit()

        # Pass to existing ingestion pipeline
        from sql_generation.sql_ingest import ingest_csv_for_sql

        result = ingest_csv_for_sql(
            file_content=csv_bytes,
            original_filename=data_source.display_name,
            dataset_name=dataset_name,
            parent_agent_id=parent_agent_id
        )

        # If successful, link Report to DataSource
        if result.get('success') and result.get('agent_id'):
            report_id = result.get('report_id')
            if report_id:
                from models_phase1 import Report
                report = Report.query.get(report_id)
                if report:
                    report.data_source_id = data_source_id
                    db.session.commit()
                    logger.info(
                        f"[ingest_from_data_source] Linked Report {report_id} to DataSource {data_source_id}"
                    )

        logger.info(f"[ingest_from_data_source] Ingestion complete, agent_id={result.get('agent_id')}")
        return result

    except ValueError as e:
        logger.error(f"[ingest_from_data_source] Validation error: {str(e)}")
        # Update DataSource status on validation error
        data_source = DataSourceModel.query.get(data_source_id)
        if data_source:
            data_source.status = "error"
            data_source.status_message = str(e)
            db.session.commit()

        return {
            "success": False,
            "error": str(e),
            "data_source_id": data_source_id
        }

    except Exception as e:
        logger.error(f"[ingest_from_data_source] Ingestion failed: {str(e)}")
        import traceback
        traceback.print_exc()

        # Update DataSource status on error
        data_source = DataSourceModel.query.get(data_source_id)
        if data_source:
            data_source.status = "error"
            data_source.status_message = str(e)
            db.session.commit()

        return {
            "success": False,
            "error": str(e),
            "data_source_id": data_source_id
        }


def create_and_ingest_data_source(
    extension_type: str,
    config: Dict[str, Any],
    display_name: str,
    dataset_name: str,
    parent_agent_id: Optional[int] = None
) -> Dict[str, Any]:
    """
    Create a new DataSource and immediately ingest from it.

    Convenience function for creating and ingesting in one step.

    Args:
        extension_type: Type of extension ('csv', 'sap', 'database')
        config: Configuration for the extension
        display_name: Display name for the DataSource
        dataset_name: Name for the resulting dataset/report
        parent_agent_id: Optional parent agent for hierarchy

    Returns:
        Dictionary with ingestion results (includes data_source_id)
    """
    try:
        logger.info(f"[create_and_ingest_data_source] Creating DataSource: {display_name}")

        # Create DataSource record
        data_source = DataSourceModel(
            extension_type=extension_type,
            display_name=display_name,
            config=config,
            status="validating"
        )
        db.session.add(data_source)
        db.session.commit()

        logger.info(
            f"[create_and_ingest_data_source] Created DataSource {data_source.id}, "
            f"now ingesting..."
        )

        # Ingest immediately
        result = ingest_from_data_source(
            data_source_id=data_source.id,
            dataset_name=dataset_name,
            parent_agent_id=parent_agent_id
        )

        # Add data_source_id to result
        result['data_source_id'] = data_source.id

        return result

    except Exception as e:
        logger.error(f"[create_and_ingest_data_source] Failed: {str(e)}")
        import traceback
        traceback.print_exc()

        return {
            "success": False,
            "error": str(e)
        }
