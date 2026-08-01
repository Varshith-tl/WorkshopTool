"""Create the tables and a dev staff user so the app is usable immediately.

    uv run python scripts/seed_dev.py

Reads DATABASE_URL like the app does. Safe to re-run.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import Base, get_engine  # noqa: E402
from app.models import User  # noqa: E402

DEV_EMAIL = "purna@tilicho.in"


def main() -> None:
    engine = get_engine()
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        user = session.scalar(select(User).where(User.email == DEV_EMAIL))
        if user is None:
            session.add(User(email=DEV_EMAIL, name="Purna Chandra Rao"))
            session.commit()
            print(f"created dev user {DEV_EMAIL}")
        else:
            print(f"dev user {DEV_EMAIL} already exists")
    print(f"database: {get_settings().database_url}")


if __name__ == "__main__":
    main()
