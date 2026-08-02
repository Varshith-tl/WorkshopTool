"""Test fixtures.

Tests run against SQLite in-memory by default so the suite is runnable without a
local Postgres. Set TEST_DATABASE_URL to a Postgres URL to run the same suite
against the real engine — do that in CI, because SQLite does not enforce
everything Postgres does.
"""

import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_session
from app.jobs import InlineSessionDispatcher, set_dispatcher
from app.limits import get_limiter
from app.main import create_app
from app.models import Membership, User, Workspace


@pytest.fixture(name="engine")
def engine_fixture():  # type: ignore[no-untyped-def]
    url = os.environ.get("TEST_DATABASE_URL")
    # This fixture drops every table on teardown. Pointing it at the development
    # database destroys your data silently, which is exactly what happened once.
    if url and url == os.environ.get("DATABASE_URL"):
        raise RuntimeError(
            "TEST_DATABASE_URL must not equal DATABASE_URL — the suite drops all "
            "tables. Use the workshop_test database printed by scripts/local_postgres.py."
        )
    if url:
        engine = create_engine(url)
    else:
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture(name="session")
def session_fixture(engine) -> Iterator[Session]:  # type: ignore[no-untyped-def]
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        yield session


@pytest.fixture(autouse=True)
def _fresh_rate_limits():
    """Every test gets a clean allowance.

    The limiter is process-global, which is right for a server and wrong for a
    suite: without this, tests spend each other's budget and whichever ones run
    late fail for reasons that have nothing to do with them.
    """
    get_limiter().reset()
    yield
    get_limiter().reset()


@pytest.fixture(name="client")
def client_fixture(session: Session) -> Iterator[TestClient]:
    app = create_app()

    def override_get_session() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_session] = override_get_session
    # Jobs must run against the test's session: the default dispatcher opens its
    # own, which for an in-memory SQLite engine would be an empty database.
    set_dispatcher(InlineSessionDispatcher(session))
    with TestClient(app, base_url="https://testserver") as client:
        yield client
    set_dispatcher(None)
    app.dependency_overrides.clear()


@pytest.fixture(name="make_workspace")
def make_workspace_fixture(session: Session):  # type: ignore[no-untyped-def]
    """Create a workspace with a facilitator, returning (workspace, user)."""

    def _make(name: str, email: str) -> tuple[Workspace, User]:
        workspace = Workspace(name=name, slug=name.lower().replace(" ", "-"))
        user = User(email=email, name=email.split("@")[0])
        session.add_all([workspace, user])
        session.flush()
        session.add(
            Membership(workspace_id=workspace.id, user_id=user.id, role="facilitator")
        )
        session.commit()
        return workspace, user

    return _make
