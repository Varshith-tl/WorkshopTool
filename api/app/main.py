from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.envelope import ok, register_error_handlers
from app.limits import rate_limit_middleware
from app.routers import (
    editing,
    foundations,
    lab,
    lineage,
    live,
    participants,
    setup,
    streams,
    workspaces,
)


def create_app() -> FastAPI:
    app = FastAPI(
        title="Enterprise AI Workshop API",
        version="0.1.0",
        description=(
            "Every response uses the { success, data, error } envelope. "
            "See docs/TECHNICAL-PRD.md."
        ),
    )

    # Outside CORS so a refused request still carries the headers a browser
    # needs to read the 429 rather than reporting it as a network failure.
    app.middleware("http")(rate_limit_middleware)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_error_handlers(app)
    app.include_router(workspaces.router)
    app.include_router(workspaces.versions)
    app.include_router(participants.router)
    app.include_router(live.facilitator)
    app.include_router(live.participant)
    app.include_router(lab.facilitator)
    app.include_router(lab.participant)
    app.include_router(foundations.router)
    app.include_router(lineage.router)
    app.include_router(editing.workshop_router)
    app.include_router(editing.router)
    app.include_router(streams.facilitator)
    app.include_router(streams.participant)
    app.include_router(setup.router)

    @app.get("/health")
    def health():  # type: ignore[no-untyped-def]
        return ok({"status": "ok"})

    return app


app = create_app()
