"""File-ingestion tool for the Data Research Agent.

`read_source_file` is the single entry point the agent calls for every organiser-provided
file. It accepts a local filesystem path or a `gs://bucket/object` URI, dispatches on the
file extension, and returns extracted text as data. Parsing is resilient by design: an
unreadable or unsupported file returns ``{"status": "error", ...}`` rather than raising, so
the agent can record it under "Data Gaps" exactly as the master prompt requires — a parse
failure must never crash the run or be silently dropped.

Heavy parsers (pypdf, openpyxl, google-cloud-storage) are imported lazily so the module
imports cleanly for structural tests even when an optional parser is absent; a missing parser
surfaces as an ``error`` result naming the dependency.
"""

from __future__ import annotations

import csv
import io
import json
import os

# Cap extracted text so a huge file can't blow the model's context window. The agent is told
# to summarize structure, not ingest every row, so a generous head is enough to work from.
_MAX_CHARS = 200_000
_TABULAR_SAMPLE_ROWS = 50


def read_source_file(path: str) -> dict:
    """Read an organiser-provided source file and return its extracted text content.

    Supports local filesystem paths and Google Cloud Storage URIs (``gs://bucket/object``).
    Dispatches on file extension: PDF, XLSX/XLS, CSV, JSON, and plain-text formats
    (txt, md, log, transcript) are extracted to text. Spreadsheets are summarized as
    headers plus a sample of rows rather than dumped in full.

    Args:
        path: A local file path or a ``gs://bucket/object`` URI pointing at the file.

    Returns:
        A dict with a ``status`` field. On success:
        ``{"status": "ok", "source": <path>, "kind": <detected type>, "content": <text>,
        "truncated": <bool>}``. On failure:
        ``{"status": "error", "source": <path>, "error": <human-readable reason>}`` — the
        caller must record this file under "Data Gaps" and must not guess its contents.
    """
    try:
        data, name = _load_bytes(path)
    except Exception as exc:  # noqa: BLE001 — surface any load failure as data, never raise.
        return {"status": "error", "source": path, "error": f"could not read file: {exc}"}

    ext = os.path.splitext(name)[1].lower()
    try:
        if ext == ".pdf":
            text, kind = _extract_pdf(data), "pdf"
        elif ext in (".xlsx", ".xlsm", ".xls"):
            text, kind = _extract_xlsx(data), "spreadsheet"
        elif ext == ".csv":
            text, kind = _extract_csv(data), "csv"
        elif ext == ".json":
            text, kind = _extract_json(data), "json"
        elif ext in (".txt", ".md", ".markdown", ".log", ".vtt", ".srt", ".text", ""):
            text, kind = _decode(data), "text"
        elif ext in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tiff"):
            return {
                "status": "error",
                "source": path,
                "error": (
                    "image file — this tool does not OCR images. Attach the image directly "
                    "to the conversation so it can be read natively as visual content."
                ),
            }
        else:
            return {
                "status": "error",
                "source": path,
                "error": f"unsupported file type '{ext or 'unknown'}'",
            }
    except Exception as exc:  # noqa: BLE001 — parse failures are data, per the master prompt.
        return {"status": "error", "source": path, "error": f"failed to parse {ext}: {exc}"}

    truncated = len(text) > _MAX_CHARS
    if truncated:
        text = text[:_MAX_CHARS] + "\n\n[...truncated: file exceeds extraction limit...]"
    return {
        "status": "ok",
        "source": path,
        "kind": kind,
        "content": text,
        "truncated": truncated,
    }


def _load_bytes(path: str) -> tuple[bytes, str]:
    """Return (raw bytes, object name) for a local path or gs:// URI."""
    if path.startswith("gs://"):
        from google.cloud import storage  # lazy: only needed for GCS sources

        without_scheme = path[len("gs://"):]
        bucket_name, _, object_name = without_scheme.partition("/")
        if not bucket_name or not object_name:
            raise ValueError(f"malformed GCS URI: {path}")
        blob = storage.Client().bucket(bucket_name).blob(object_name)
        return blob.download_as_bytes(), object_name
    with open(path, "rb") as fh:
        return fh.read(), os.path.basename(path)


def _decode(data: bytes) -> str:
    """Decode bytes to text, tolerating non-UTF-8 input."""
    return data.decode("utf-8", errors="replace")


def _extract_pdf(data: bytes) -> str:
    from pypdf import PdfReader  # lazy import

    reader = PdfReader(io.BytesIO(data))
    parts = []
    for i, page in enumerate(reader.pages, start=1):
        page_text = (page.extract_text() or "").strip()
        if page_text:
            parts.append(f"[page {i}]\n{page_text}")
    if not parts:
        raise ValueError("no extractable text (likely a scanned/image PDF — attach as image)")
    return "\n\n".join(parts)


def _extract_xlsx(data: bytes) -> str:
    from openpyxl import load_workbook  # lazy import

    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    out: list[str] = []
    for ws in wb.worksheets:
        rows = ws.iter_rows(values_only=True)
        header = next(rows, None)
        header_txt = ", ".join("" if c is None else str(c) for c in header) if header else "(empty)"
        sample_lines = []
        total = 0
        for total, row in enumerate(rows, start=1):
            if total <= _TABULAR_SAMPLE_ROWS:
                sample_lines.append(", ".join("" if c is None else str(c) for c in row))
        out.append(
            f"[sheet: {ws.title}] {total} data row(s)\n"
            f"columns: {header_txt}\n"
            f"sample (first {min(total, _TABULAR_SAMPLE_ROWS)} rows):\n"
            + "\n".join(sample_lines)
        )
    wb.close()
    if not out:
        raise ValueError("workbook has no sheets")
    return "\n\n".join(out)


def _extract_csv(data: bytes) -> str:
    text = _decode(data)
    reader = csv.reader(io.StringIO(text))
    rows = list(reader)
    if not rows:
        raise ValueError("empty CSV")
    header = rows[0]
    body = rows[1:]
    sample = body[:_TABULAR_SAMPLE_ROWS]
    lines = [
        f"{len(body)} data row(s)",
        f"columns: {', '.join(header)}",
        f"sample (first {len(sample)} rows):",
    ]
    lines.extend(", ".join(cell for cell in r) for r in sample)
    return "\n".join(lines)


def _extract_json(data: bytes) -> str:
    parsed = json.loads(_decode(data))
    return json.dumps(parsed, indent=2, ensure_ascii=False)
