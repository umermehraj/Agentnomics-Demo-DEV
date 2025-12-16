# backend/ingestion/extension_base.py

from abc import ABC, abstractmethod
from .dataset_format import IngestibleDataset


class DataSourceExtension(ABC):
    """
    Base class for all ingestion extensions (CSV, SAP, DB, API, etc.)
    """

    @abstractmethod
    def validate(self) -> bool:
        """
        Validate that configuration/connection looks OK.
        Should not be heavy (no full scan).
        """
        raise NotImplementedError

    @abstractmethod
    def extract(self):
        """
        Pull raw data from the source system.
        This can populate internal state (e.g., a pandas DataFrame).
        """
        raise NotImplementedError

    @abstractmethod
    def transform(self) -> IngestibleDataset:
        """
        Transform raw data into the standardized internal format.

        The ingestion core will only see IngestibleDataset,
        never source-specific details.
        """
        raise NotImplementedError
