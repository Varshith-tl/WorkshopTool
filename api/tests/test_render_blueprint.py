"""The deployment blueprint, checked for the things the app tests cannot see.

`app.main` and `app.content` are two processes in production and one process in
every other test in this suite — `conftest` mounts both against a single
`Settings`. That is why a whole class of bug is invisible here: any value the
two services must *agree* on is trivially equal in-process and can still be
different in the blueprint.

That is not hypothetical. `SESSION_SECRET` was generated independently on each
service, so the API signed content tokens with one key and the content host
verified them with another. Every document link was refused with
`invalid_content_token`, and the content host was left verifying against the
public default in `config.py` — forgeable by anyone who has read this repo.

These tests read `render.yaml` and assert the agreement directly.
"""

from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

BLUEPRINT = Path(__file__).resolve().parents[2] / "render.yaml"

# Config both services read, where a disagreement is a production-only failure.
MUST_AGREE = ("SESSION_SECRET", "DATABASE_URL")

# config.py ships working defaults so `uvicorn app.main:app` runs with no setup.
# Every one of them is public, so a deployed service that falls back to one is
# running on a key or an origin that anybody can look up.
DEV_DEFAULTS = {
    "SESSION_SECRET": "dev-only-change-me",
    "WORKER_SECRET": "dev-only-worker-secret",
    "CONTENT_ORIGIN": "http://localhost:3001",
    "CORS_ORIGINS": "http://localhost:3000",
}


@pytest.fixture(scope="module")
def services() -> dict[str, dict[str, dict]]:
    """{service name: {env key: its envVars entry}}."""
    blueprint = yaml.safe_load(BLUEPRINT.read_text(encoding="utf-8"))
    return {s["name"]: {e["key"]: e for e in s["envVars"]} for s in blueprint["services"]}


def test_the_blueprint_defines_both_services(services) -> None:
    assert set(services) == {"workshop-api", "workshop-content"}


@pytest.mark.parametrize("key", MUST_AGREE)
def test_shared_config_is_declared_on_both_services(services, key: str) -> None:
    missing = [name for name, env in services.items() if key not in env]
    assert not missing, (
        f"{key} is missing from {missing}. Both services read it, so an absent "
        f"entry means that service silently falls back to the default in config.py."
    )


@pytest.mark.parametrize("key", MUST_AGREE)
def test_shared_config_is_not_generated_per_service(services, key: str) -> None:
    """A per-service `generateValue` produces two different values by design."""
    generated = [name for name, env in services.items() if env.get(key, {}).get("generateValue")]
    assert len(generated) < 2, (
        f"{key} is generated independently on {generated}, which guarantees they "
        f"differ. Generate it on one service and copy it to the other with "
        f"`fromService`, or the two will never agree."
    )


def test_the_content_host_takes_its_signing_key_from_the_api(services) -> None:
    """The specific wiring that makes content tokens verify.

    Named on its own because the failure is silent: tokens are refused with a
    message that names no cause, and the logs on both services look healthy.
    """
    entry = services["workshop-content"].get("SESSION_SECRET", {})

    assert entry.get("fromService") == {
        "name": "workshop-api",
        "type": "web",
        "envVarKey": "SESSION_SECRET",
    }, "the content host must copy SESSION_SECRET from workshop-api"


@pytest.mark.parametrize("key,default", sorted(DEV_DEFAULTS.items()))
def test_no_service_ships_a_public_development_default(services, key: str, default: str) -> None:
    offenders = [name for name, env in services.items() if env.get(key, {}).get("value") == default]
    assert not offenders, f"{offenders} deploy the public default for {key}: {default!r}"
