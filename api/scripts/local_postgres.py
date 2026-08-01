"""Start a local PostgreSQL for development, without root.

    uv run python scripts/local_postgres.py          # start, print the URL
    uv run python scripts/local_postgres.py --stop   # stop it

Why this exists: LISTEN/NOTIFY and the migrations must be exercised against the
real engine, not SQLite. Production is Cloud SQL — nothing here ships.

Two WSL-specific details, both learned the hard way:

1. The data directory lives under $HOME, NOT in the repo. The project sits on a
   `/mnt/c` drvfs mount and `initdb` fails there, because Windows filesystems
   cannot provide the ownership and fsync guarantees PostgreSQL requires.

2. We drive the bundled binaries directly with argument lists rather than using
   `pgserver`'s own helpers. Those build a *shell* command string, and this
   repo's path contains a space ("Workshop tool"), so the shell splits it and
   every call dies with exit 127.
"""

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pgserver  # noqa: E402

BIN = Path(pgserver.__file__).parent / "pginstall" / "bin"
DATA_DIR = Path.home() / ".local" / "share" / "enterprise-ai-workshop" / "pgdata"
LOG_FILE = DATA_DIR.parent / "postgres.log"
DATABASE = "workshop"
TEST_DATABASE = "workshop_test"


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(a) for a in args], capture_output=True, text=True)


def is_running() -> bool:
    return _run(BIN / "pg_ctl", "-D", DATA_DIR, "status").returncode == 0


def start() -> str:
    if not (DATA_DIR / "PG_VERSION").exists():
        DATA_DIR.parent.mkdir(parents=True, exist_ok=True)
        result = _run(
            BIN / "initdb", "-D", DATA_DIR, "--auth=trust", "--encoding=utf8", "-U", "postgres"
        )
        if result.returncode != 0:
            sys.exit(f"initdb failed:\n{result.stderr}")
        print(f"initialised {DATA_DIR}")

    if not is_running():
        # Socket-only: no TCP port to collide with the Windows PostgreSQL 17.
        result = _run(
            BIN / "pg_ctl",
            "-D", DATA_DIR,
            "-l", LOG_FILE,
            "-o", f"-k {DATA_DIR} -h ''",
            "-w", "start",
        )
        if result.returncode != 0:
            sys.exit(f"pg_ctl start failed:\n{result.stdout}\n{result.stderr}")
        print("started")

    for name in (DATABASE, TEST_DATABASE):
        exists = _run(
            BIN / "psql", "-h", DATA_DIR, "-U", "postgres", "-d", "postgres", "-tAc",
            f"SELECT 1 FROM pg_database WHERE datname='{name}'",
        )
        if exists.stdout.strip() != "1":
            created = _run(BIN / "createdb", "-h", DATA_DIR, "-U", "postgres", name)
            if created.returncode != 0:
                sys.exit(f"createdb failed:\n{created.stderr}")
            print(f"created database {name}")

    return f"postgresql+psycopg://postgres@/{DATABASE}?host={DATA_DIR}"


def test_url() -> str:
    return f"postgresql+psycopg://postgres@/{TEST_DATABASE}?host={DATA_DIR}"


def stop() -> None:
    result = _run(BIN / "pg_ctl", "-D", DATA_DIR, "-m", "fast", "stop")
    print(result.stdout.strip() or result.stderr.strip() or "stopped")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stop", action="store_true", help="stop the server")
    args = parser.parse_args()

    if args.stop:
        stop()
    else:
        url = start()
        print("\nPostgres is running. Put this in api/.env:\n")
        print(f"DATABASE_URL={url}\n")
        print("For the Postgres-only tests (a SEPARATE database — the suite drops tables):\n")
        print(f"TEST_DATABASE_URL={test_url()}\n")
