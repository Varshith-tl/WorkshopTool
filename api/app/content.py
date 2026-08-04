"""The content host — a separate service that serves generated documents.

Technical PRD §3.2. This is its own FastAPI app, deployed to its own host, and
it does exactly one thing: hand back a workshop document with the CSP that makes
it safe to render. It has no session auth, no cookies, and no other routes,
because every one of those would be a way in.

The document's safety rests on three things, and this file owns two of them:

1. The parent renders it in an iframe with `sandbox="allow-scripts"` and no
   `allow-same-origin` — an opaque origin. (Owned by the frontend.)
2. `connect-src 'none'`, so AI-authored JavaScript cannot make any request.
3. The host SDK is injected *here*, so a document never has to remember to
   include it, and cannot get credentials by omitting it.

Run it in development with:

    uv run uvicorn app.content:app --port 8001
"""

import uuid
from typing import Annotated

from fastapi import Depends, FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import WorkshopVersion
from app.services.content_tokens import InvalidContentToken, verify_content_token

CSP = "; ".join(
    [
        "default-src 'none'",
        "script-src 'unsafe-inline'",
        "style-src 'unsafe-inline'",
        "img-src data: https://storage.googleapis.com",
        "font-src 'self'",
        # The load-bearing directive.
        "connect-src 'none'",
        "frame-src 'none'",
        "form-action 'none'",
        "base-uri 'none'",
    ]
)

# The only route out of the sandbox: it postMessages, and the parent decides.
HOST_SDK = """
<script>
(function () {
  function send(type, payload) {
    parent.postMessage({ source: "workshop-sdk", type: type, payload: payload }, "*");
  }
  window.workshop = {
    submitPainPoint: function (text, category) {
      send("SUBMIT_PAIN_POINT", { text: text, category: category });
    },
    vote: function (pollId, optionId) { send("VOTE", { pollId: pollId, optionId: optionId }); },
    askQuestion: function (text) { send("ASK_QUESTION", { text: text }); },
    ready: function () {
      send("READY", { sections: document.querySelectorAll("[data-section]").length });
    }
  };
  window.addEventListener("message", function (event) {
    var msg = event.data;
    if (!msg || msg.source !== "workshop-host") return;
    // The host owns the theme; the document renders in whichever one it is told.
    if (msg.type === "SET_THEME") {
      document.documentElement.setAttribute("data-theme", msg.payload.theme);
    }
    if (msg.type === "GOTO_SECTION") {
      var target = document.querySelectorAll("[data-section]")[msg.payload.index];
      if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  });
  window.addEventListener("load", function () { window.workshop.ready(); });
})();
</script>"""


def _with_sdk(html: str) -> str:
    if "</body>" in html:
        return html.replace("</body>", f"{HOST_SDK}</body>")
    return html + HOST_SDK


def _refused(message: str) -> JSONResponse:
    # Deliberately identical for forged, expired and mismatched tokens: telling
    # the caller which one it was helps nobody but an attacker.
    return JSONResponse(
        status_code=403,
        content={
            "success": False,
            "data": None,
            "error": {"code": "invalid_content_token", "message": message},
        },
    )


def create_content_app() -> FastAPI:
    app = FastAPI(
        title="Enterprise AI Workshop — content host",
        description="Serves generated workshop documents. Nothing else.",
    )

    @app.get("/health")
    def health():  # type: ignore[no-untyped-def]
        return {"status": "ok"}

    @app.get("/v/{version_id}")
    def serve_version(  # type: ignore[no-untyped-def]
        version_id: uuid.UUID,
        session: Annotated[Session, Depends(get_session)],
        token: Annotated[str | None, Query()] = None,
    ):
        try:
            verify_content_token(str(version_id), token)
        except InvalidContentToken:
            return _refused("This document link is not valid or has expired.")

        version = session.get(WorkshopVersion, version_id)
        if version is None:
            return JSONResponse(
                status_code=404,
                content={
                    "success": False,
                    "data": None,
                    "error": {"code": "not_found", "message": "Document not found"},
                },
            )

        return HTMLResponse(
            content=_with_sdk(version.html),
            headers={
                "Content-Security-Policy": CSP,
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                # Documents are immutable, but the token is not — never shared caches.
                "Cache-Control": "private, max-age=300",
            },
        )

    return app


app = create_content_app()
