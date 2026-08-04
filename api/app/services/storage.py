"""File storage and text extraction.

Storage is behind a protocol so the GCS implementation can replace the local one
without touching a route. Extraction is deliberately AI-free: PDFs and DOCX are
parsed with ordinary libraries, and what the agent later receives is text, not
a file it has to interpret.
"""

from __future__ import annotations

import io
import uuid
import zipfile
from pathlib import Path
from typing import Protocol
from xml.etree import ElementTree

from app.config import get_settings

# Only formats a customer plausibly hands over, and that we can actually read.
SUPPORTED_TYPES = {
    "text/plain": "txt",
    "text/markdown": "md",
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
}

MAX_UPLOAD_BYTES = 25 * 1024 * 1024


class UnsupportedDocument(ValueError):
    """Raised for a file we cannot read, rather than storing something opaque."""


class Storage(Protocol):
    def put(self, key: str, data: bytes) -> str: ...
    def get(self, key: str) -> bytes: ...


class LocalStorage:
    """Development storage. Writes under a directory; no external dependency."""

    def __init__(self, root: str | Path | None = None) -> None:
        self.root = Path(root or get_settings().local_storage_dir)
        self.root.mkdir(parents=True, exist_ok=True)

    def put(self, key: str, data: bytes) -> str:
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return str(path)

    def get(self, key: str) -> bytes:
        return (self.root / key).read_bytes()


class GcsStorage:  # pragma: no cover - requires GCS credentials
    """Production storage. Imported lazily so google-cloud-storage stays optional."""

    def __init__(self, bucket: str) -> None:
        from google.cloud import storage as gcs  # type: ignore[import-not-found]

        self._bucket = gcs.Client().bucket(bucket)

    def put(self, key: str, data: bytes) -> str:
        self._bucket.blob(key).upload_from_string(data)
        return f"gs://{self._bucket.name}/{key}"

    def get(self, key: str) -> bytes:
        return self._bucket.blob(key).download_as_bytes()


_storage: Storage | None = None


def get_storage() -> Storage:
    global _storage
    if _storage is None:
        bucket = get_settings().gcs_bucket
        _storage = GcsStorage(bucket) if bucket else LocalStorage()
    return _storage


def storage_key(workspace_id: uuid.UUID, filename: str) -> str:
    """Tenant-prefixed so a listing can never span workspaces by accident."""
    return f"{workspace_id}/{uuid.uuid4()}/{filename}"


def extract_text(content_type: str, data: bytes) -> str:
    """Plain-text extraction. No AI, no network."""
    kind = SUPPORTED_TYPES.get(content_type)
    if kind is None:
        raise UnsupportedDocument(
            f"{content_type} is not a supported document type. "
            f"Supported: {', '.join(sorted(SUPPORTED_TYPES))}"
        )
    if kind in {"txt", "md"}:
        return data.decode("utf-8", errors="replace")
    if kind == "pdf":
        return _extract_pdf(data)
    return _extract_docx(data)


def _extract_pdf(data: bytes) -> str:
    try:
        import pypdf
    except ImportError as exc:  # pragma: no cover - dependency is declared
        raise UnsupportedDocument("PDF support is not installed") from exc

    reader = pypdf.PdfReader(io.BytesIO(data))
    return "\n\n".join((page.extract_text() or "") for page in reader.pages).strip()


_DOCX_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _extract_docx(data: bytes) -> str:
    """Read word/document.xml directly — a zip and some XML, no dependency needed."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            xml = archive.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError) as exc:
        raise UnsupportedDocument("That file is not a readable .docx") from exc

    root = ElementTree.fromstring(xml)
    paragraphs = []
    for paragraph in root.iter(f"{_DOCX_NS}p"):
        text = "".join(node.text or "" for node in paragraph.iter(f"{_DOCX_NS}t"))
        if text.strip():
            paragraphs.append(text)
    return "\n\n".join(paragraphs)
