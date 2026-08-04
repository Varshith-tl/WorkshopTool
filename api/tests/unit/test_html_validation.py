"""Adversarial cases for generated-HTML validation (Technical PRD §3.6, §14).

Generated documents are AI-authored from partly customer-supplied input, so this
validator is a trust boundary, not a lint pass.
"""

import pytest

from app.services.html_validation import HtmlValidationError, validate_generated_html

SDK_MARKER = "<!-- workshop-sdk -->"


def test_accepts_a_self_contained_document() -> None:
    html = (
        f"<!doctype html><html><body>{SDK_MARKER}"
        "<h1>Acme</h1><style>h1{color:red}</style></body></html>"
    )
    assert validate_generated_html(html) == html


def test_rejects_external_script() -> None:
    with pytest.raises(HtmlValidationError, match="external script"):
        validate_generated_html(f'{SDK_MARKER}<script src="https://evil.example/x.js"></script>')


def test_rejects_protocol_relative_script() -> None:
    with pytest.raises(HtmlValidationError, match="external script"):
        validate_generated_html(f'{SDK_MARKER}<script src="//evil.example/x.js"></script>')


def test_allows_inline_script() -> None:
    """Inline script is the whole point — it is contained by the opaque origin and CSP."""
    html = f"{SDK_MARKER}<script>document.title='Acme'</script>"
    assert validate_generated_html(html) == html


def test_rejects_nested_iframe() -> None:
    with pytest.raises(HtmlValidationError, match="iframe"):
        validate_generated_html(f'{SDK_MARKER}<iframe src="https://example.com"></iframe>')


def test_rejects_object_and_embed() -> None:
    for tag in ("object", "embed"):
        with pytest.raises(HtmlValidationError):
            validate_generated_html(f'{SDK_MARKER}<{tag} data="x"></{tag}>')


def test_rejects_external_url_outside_the_permitted_bucket() -> None:
    with pytest.raises(HtmlValidationError, match="external URL"):
        validate_generated_html(f'{SDK_MARKER}<img src="https://cdn.evil.example/a.png">')


def test_allows_data_uri_images() -> None:
    html = f'{SDK_MARKER}<img src="data:image/png;base64,iVBORw0KGgo=">'
    assert validate_generated_html(html) == html


def test_rejects_oversized_documents() -> None:
    with pytest.raises(HtmlValidationError, match="size"):
        validate_generated_html(SDK_MARKER + "<p>x</p>" * 200_000)


def test_rejects_a_document_missing_the_sdk_marker() -> None:
    with pytest.raises(HtmlValidationError, match="SDK marker"):
        validate_generated_html("<h1>No marker here</h1>")
