"""Generated-HTML validation — Technical PRD §3.6.

Generated documents are AI-authored from partly customer-supplied input, so this
is a trust boundary. It runs at the API edge, not inside the agent: an agent that
has been talked into producing something else cannot also talk its way past this.

The CSP and the opaque-origin sandbox (§3.3) are the primary controls. This is the
second layer — it stops a document being *stored* if it could never render safely.
"""

import re

from app.config import get_settings

SDK_MARKER = "<!-- workshop-sdk -->"
MAX_BYTES = 1_000_000

_EXTERNAL_SCRIPT = re.compile(r"<script[^>]*\bsrc\s*=", re.IGNORECASE)
_FORBIDDEN_TAGS = re.compile(r"<\s*(iframe|object|embed|base|meta[^>]*http-equiv)", re.IGNORECASE)
_ABSOLUTE_URL = re.compile(r"""(?:href|src|action)\s*=\s*["']?((?:https?:)?//[^"'\s>]+)""", re.I)


class HtmlValidationError(ValueError):
    """Raised when generated HTML could not be rendered safely."""


def check_untrusted_html(html: str) -> str:
    """Reject anything that cannot be served safely. Does not require the SDK marker.

    Used for documents the platform will inject the SDK into.
    """
    if len(html.encode("utf-8")) > MAX_BYTES:
        raise HtmlValidationError(
            f"Document exceeds the {MAX_BYTES // 1000}KB size limit"
        )

    if _EXTERNAL_SCRIPT.search(html):
        raise HtmlValidationError(
            "Document loads an external script. Generated documents must be self-contained."
        )

    forbidden = _FORBIDDEN_TAGS.search(html)
    if forbidden:
        raise HtmlValidationError(
            f"Document contains a forbidden <{forbidden.group(1).split()[0]}> element."
        )

    allowed_prefix = get_settings().asset_url_prefix
    for match in _ABSOLUTE_URL.finditer(html):
        url = match.group(1)
        if not url.startswith(allowed_prefix):
            raise HtmlValidationError(
                f"Document references an external URL outside the asset bucket: {url}"
            )

    return html


def validate_generated_html(html: str) -> str:
    """Strict validation for agent output, which is told to include the SDK marker."""
    check_untrusted_html(html)
    if SDK_MARKER not in html:
        raise HtmlValidationError("Document is missing the host SDK marker.")
    return html
