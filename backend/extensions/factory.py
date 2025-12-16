"""
DataSourceFactory for loading and instantiating extensions.

The factory pattern enables dynamic instantiation of extensions based on
the extension_registry configuration stored in the database.
"""

import importlib
import logging
from typing import Dict, Any, Optional, Type
from extensions.base import DataSource

logger = logging.getLogger(__name__)


class DataSourceFactory:
    """
    Factory for creating DataSource instances from registry configuration.

    Usage:
        # Load from database
        factory = DataSourceFactory()
        extension = factory.create_from_registry(
            extension_type='csv',
            config={'file_path': '/path/to/file.csv'}
        )
        csv_bytes = extension.ingest()

        # Or directly by type
        extension = factory.create('csv', config)
    """

    # Cache for loaded extension classes to avoid repeated imports
    _extension_cache: Dict[str, Type[DataSource]] = {}

    @classmethod
    def create(
        cls, extension_type: str, config: Dict[str, Any]
    ) -> DataSource:
        """
        Create a DataSource instance by type name.

        Args:
            extension_type: Type of extension ('csv', 'sap', 'database', etc.)
            config: Configuration dictionary for the extension

        Returns:
            Instantiated DataSource subclass

        Raises:
            ValueError if extension_type is not registered
            ImportError if extension class cannot be imported
        """
        logger.info(f"[DataSourceFactory.create] Creating '{extension_type}' extension")

        extension_class = cls._get_extension_class(extension_type)
        instance = extension_class(config)

        logger.info(
            f"[DataSourceFactory.create] Successfully instantiated {extension_class.__name__}"
        )
        return instance

    @classmethod
    def create_from_registry(
        cls, extension_type: str, config: Dict[str, Any]
    ) -> DataSource:
        """
        Create a DataSource instance using registry configuration.

        This is the primary method for creating extensions from stored database config.

        Args:
            extension_type: Type from extension_registry.extension_type
            config: Configuration dictionary from data_sources.config

        Returns:
            Instantiated DataSource subclass

        Raises:
            ValueError if extension is not registered/enabled
        """
        try:
            # Import database models
            from models_phase1 import ExtensionRegistry

            # Query registry (assuming Flask app context)
            registry = ExtensionRegistry.query.filter_by(
                extension_type=extension_type, is_enabled=True
            ).first()

            if not registry:
                raise ValueError(
                    f"Extension '{extension_type}' not found or disabled in registry"
                )

            logger.info(
                f"[DataSourceFactory.create_from_registry] Found registry for '{extension_type}': "
                f"{registry.python_class_path}"
            )

            # Create instance
            return cls.create(extension_type, config)

        except ImportError:
            logger.warning(
                "[DataSourceFactory.create_from_registry] ExtensionRegistry not available, "
                "falling back to direct creation"
            )
            return cls.create(extension_type, config)

    @classmethod
    def _get_extension_class(cls, extension_type: str) -> Type[DataSource]:
        """
        Get extension class by type, using cache when possible.

        Args:
            extension_type: Type of extension

        Returns:
            Extension class (subclass of DataSource)

        Raises:
            ValueError if extension not found
            ImportError if module cannot be imported
        """
        # Check cache
        if extension_type in cls._extension_cache:
            return cls._extension_cache[extension_type]

        # Map of built-in extensions
        extension_map = {
            "csv": "extensions.csv.CSVExtension",
            "sap": "extensions.sap.SAPExtension",
            "database": "extensions.database.DatabaseExtension",
        }

        if extension_type not in extension_map:
            raise ValueError(f"Unknown extension type: '{extension_type}'")

        class_path = extension_map[extension_type]
        extension_class = cls._import_class(class_path)

        # Cache it
        cls._extension_cache[extension_type] = extension_class

        return extension_class

    @classmethod
    def _import_class(cls, class_path: str) -> Type:
        """
        Dynamically import a class from a module path.

        Args:
            class_path: String like 'extensions.csv.CSVExtension'

        Returns:
            The imported class

        Raises:
            ImportError if module or class cannot be imported
        """
        try:
            # Split path: 'extensions.csv.CSVExtension' -> module='extensions.csv', class='CSVExtension'
            parts = class_path.rsplit(".", 1)
            if len(parts) != 2:
                raise ValueError(f"Invalid class path: {class_path}")

            module_path, class_name = parts

            # Import module
            module = importlib.import_module(module_path)

            # Get class from module
            extension_class = getattr(module, class_name)

            logger.info(
                f"[DataSourceFactory._import_class] Successfully imported {class_path}"
            )
            return extension_class

        except ModuleNotFoundError as e:
            logger.error(f"[DataSourceFactory._import_class] Module not found: {module_path}")
            raise ImportError(f"Cannot import module '{module_path}': {str(e)}")

        except AttributeError as e:
            logger.error(
                f"[DataSourceFactory._import_class] Class not found in module: "
                f"{class_name} in {module_path}"
            )
            raise ImportError(
                f"Cannot find class '{class_name}' in module '{module_path}': {str(e)}"
            )

    @classmethod
    def clear_cache(cls):
        """Clear the extension class cache. Useful for testing."""
        cls._extension_cache.clear()
        logger.info("[DataSourceFactory.clear_cache] Extension cache cleared")
