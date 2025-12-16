"""
Utility helpers for interacting with SAP OData services.

This module provides a thin wrapper around the SAP OData HTTP APIs so we can
reuse credential handling, request construction and Atom feed parsing across
the backend. It currently focuses on simple read scenarios which are enough
for our first-pass integrations.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple
from urllib.parse import urljoin

import requests
import urllib3
from requests.auth import HTTPBasicAuth
import xml.etree.ElementTree as ET
import re

# Namespaces used by SAP OData Atom feeds
ATOM_NS = "{http://www.w3.org/2005/Atom}"
METADATA_NS = "{http://schemas.microsoft.com/ado/2007/08/dataservices/metadata}"
DATA_NS = "{http://schemas.microsoft.com/ado/2007/08/dataservices}"

# Invalid control characters are fairly common in SAP test tenants and will
# cause Python's XML parser to bail out with "not well-formed" errors. We strip
# them plus stray ampersands before attempting to parse.
INVALID_XML_CHARS = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]")
UNESCAPED_AMP = re.compile(r"&(?!(?:amp|lt|gt|apos|quot|#[0-9]+|#x[0-9A-Fa-f]+);)")


def _sanitize_atom_payload(payload: bytes) -> bytes:
    """
    Remove control characters and escape stray ampersands so ElementTree
    can parse otherwise-valid SAP Atom feeds.
    """
    decoded = payload.decode("utf-8", errors="ignore")
    decoded = INVALID_XML_CHARS.sub("", decoded)
    decoded = UNESCAPED_AMP.sub("&amp;", decoded)
    return decoded.encode("utf-8")


class SAPODataClientError(RuntimeError):
    """Raised when the SAP OData client fails to fetch or parse a feed."""


def _normalize_bool(value: Optional[str]) -> bool:
    """
    Convert environment string flags into booleans.

    Accepts truthy values such as '1', 'true', 'yes', 'y' (case insensitive).
    """
    if value is None:
        return False
    return value.strip().lower() in {"1", "true", "yes", "y"}


def _strip_namespace(tag: str) -> str:
    """Return the XML tag name without its namespace prefix."""
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def _coerce_value(element: ET.Element) -> Any:
    """
    Convert the XML element into a Python primitive.

    SAP OData properties may expose metadata attributes on each element,
    e.g. m:type="Edm.Decimal" or m:null="true". For the initial pass we map
    null attributes to None and otherwise return the raw text value.
    """
    if element.attrib.get(f"{METADATA_NS}null") == "true":
        return None
    return element.text


@dataclass
class SAPODataConfig:
    """Runtime configuration required to talk to SAP OData services."""

    base_url: str
    username: str
    password: str
    verify_ssl: bool = False

    @classmethod
    def from_env(cls) -> "SAPODataConfig":
        """
        Build configuration from environment variables.

        Expected variables:
            SAP_ODATA_BASE_URL (e.g. https://host:port/)
            SAP_ODATA_USERNAME
            SAP_ODATA_PASSWORD
            SAP_ODATA_VERIFY_SSL (optional, defaults to False)
        """
        base_url = os.getenv("SAP_ODATA_BASE_URL")
        if not base_url:
            raise SAPODataClientError(
                "Missing SAP_ODATA_BASE_URL environment variable."
            )

        username = os.getenv("SAP_ODATA_USERNAME")
        password = os.getenv("SAP_ODATA_PASSWORD")
        if not username or not password:
            raise SAPODataClientError(
                "Missing SAP_OData credentials. "
                "Set SAP_ODATA_USERNAME and SAP_ODATA_PASSWORD."
            )

        verify_ssl = _normalize_bool(os.getenv("SAP_ODATA_VERIFY_SSL"))

        return cls(
            base_url=base_url,
            username=username,
            password=password,
            verify_ssl=verify_ssl,
        )


class SAPODataClient:
    """
    Lightweight HTTP client for SAP OData feeds.

    Example:
        config = SAPODataConfig.from_env()
        client = SAPODataClient(config)
        entries = client.fetch_feed('sap/opu/odata/sap/ZXI_ROLE_VALID_SRV/ZXI_ROLE_VALID')
    """

    def __init__(
        self,
        config: SAPODataConfig,
        session: Optional[requests.Session] = None,
    ) -> None:
        self.config = config
        base_url = config.base_url.rstrip("/") + "/"
        self.base_url = base_url

        self._session = session or requests.Session()
        self._session.auth = HTTPBasicAuth(config.username, config.password)
        self._session.verify = config.verify_ssl
        # Atom feeds are XML; this Accept header helps some services.
        self._session.headers.setdefault("Accept", "application/atom+xml")

        if not config.verify_ssl:
            # Avoid noisy SSL warnings when connecting to SAP test systems
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def fetch_feed(
        self,
        resource_path: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Fetch an OData feed and return a list of dictionaries.

        Args:
            resource_path: Relative or absolute resource path. Absolute URLs
                are used as-is, otherwise appended to the configured base URL.
            params: Optional query parameters.
        """
        response = self._request("GET", resource_path, params=params)
        return self._parse_atom_feed(response.content)

    def fetch_feed_all(
        self,
        resource_path: str,
        params: Optional[Dict[str, Any]] = None,
        *,
        max_pages: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Fetch an entire OData feed by following pagination links.

        Args:
            resource_path: Relative or absolute resource path.
            params: Optional query parameters for the first request.
            max_pages: Optional safety cap on the number of pages to fetch.
        """
        aggregated_entries: List[Dict[str, Any]] = []
        next_resource: Optional[str] = resource_path
        next_params = params
        seen_links: Set[str] = set()
        page_index = 0

        while next_resource:
            page_index += 1
            current_url = self._build_url(next_resource)
            response = self._request("GET", next_resource, params=next_params)
            page_entries, next_link = self._parse_atom_feed_with_next(response.content)
            aggregated_entries.extend(page_entries)

            if not next_link:
                break

            if max_pages is not None and page_index >= max_pages:
                break

            absolute_next = urljoin(current_url, next_link)

            if absolute_next in seen_links:
                break
            seen_links.add(absolute_next)

            next_resource = absolute_next
            next_params = None

        return aggregated_entries

    def fetch_feed_dataframe(
        self,
        resource_path: str,
        params: Optional[Dict[str, Any]] = None,
    ):
        """
        Fetch an OData feed and return a pandas DataFrame.

        Pandas is imported lazily to avoid module import overhead when
        DataFrame output is not required.
        """
        entries = self.fetch_feed(resource_path, params=params)
        try:
            import pandas as pd  # pylint: disable=import-outside-toplevel
        except ImportError as exc:
            raise SAPODataClientError(
                "pandas is required for DataFrame output but is not installed."
            ) from exc

        return pd.DataFrame(entries)

    def fetch_feed_csv(
        self,
        resource_path: str,
        params: Optional[Dict[str, Any]] = None,
        *,
        include_header: bool = True,
    ) -> bytes:
        """
        Fetch an OData feed and return CSV bytes.

        Useful for the ingestion pipeline where we expect CSV content.
        """
        df = self.fetch_feed_dataframe(resource_path, params=params)
        if df.empty:
            return b""
        return df.to_csv(index=False, header=include_header).encode("utf-8")

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    def _request(
        self,
        method: str,
        resource_path: str,
        params: Optional[Dict[str, Any]] = None,
        **kwargs: Any,
    ) -> requests.Response:
        """Execute an HTTP request with consistent error handling."""
        url = self._build_url(resource_path)
        response = self._session.request(method, url, params=params, **kwargs)
        if response.status_code >= 400:
            snippet = response.text[:200]
            raise SAPODataClientError(
                f"SAP OData request to {url} failed "
                f"({response.status_code}): {snippet}"
            )
        return response

    def _build_url(self, resource_path: str) -> str:
        """Build a fully qualified URL from a resource path."""
        if resource_path.startswith(("http://", "https://")):
            return resource_path
        return urljoin(self.base_url, resource_path.lstrip("/"))

    def _parse_atom_feed_with_next(
        self, payload: bytes
    ) -> Tuple[List[Dict[str, Any]], Optional[str]]:
        """Parse an Atom feed payload and return entries plus the next link, if any."""
        try:
            root = ET.fromstring(payload)
        except ET.ParseError:
            # Attempt a cleaned parse before giving up so minor feed glitches
            # (common in SAP sandbox tenants) do not break the workflow.
            try:
                cleaned = _sanitize_atom_payload(payload)
                root = ET.fromstring(cleaned)
            except ET.ParseError as exc:
                snippet_bytes = cleaned if 'cleaned' in locals() else payload
                snippet = snippet_bytes[:400].decode("utf-8", errors="ignore")
                raise SAPODataClientError(
                    f"Failed to parse Atom feed: {exc}. Snippet: {snippet}"
                ) from exc

        entries: List[Dict[str, Any]] = []
        for entry in root.findall(f"{ATOM_NS}entry"):
            content = entry.find(f"{ATOM_NS}content")
            if content is None:
                continue
            properties = content.find(f"{METADATA_NS}properties")
            if properties is None:
                continue

            row: Dict[str, Any] = {}
            for element in properties:
                key = _strip_namespace(element.tag)
                row[key] = _coerce_value(element)
            entries.append(row)

        next_link: Optional[str] = None
        for link in root.findall(f"{ATOM_NS}link"):
            if link.attrib.get("rel") == "next":
                next_link = link.attrib.get("href")
                break

        return entries, next_link

    def _parse_atom_feed(self, payload: bytes) -> List[Dict[str, Any]]:
        """Parse an Atom feed payload into a list of dictionaries."""
        entries, _ = self._parse_atom_feed_with_next(payload)
        return entries


def build_default_client() -> SAPODataClient:
    """Convenience helper to get a configured SAP OData client from env vars."""
    config = SAPODataConfig.from_env()
    return SAPODataClient(config)


def entries_to_documents(entries: Iterable[Dict[str, Any]]) -> List[str]:
    """
    Convert feed entries into plain-text strings for ingestion.

    Each row is converted into a simple key/value text block which can be
    passed into the existing LLM ingestion pipeline.
    """
    documents: List[str] = []
    for item in entries:
        lines = [f"{key}: {value}" for key, value in item.items()]
        documents.append("\n".join(lines))
    return documents
