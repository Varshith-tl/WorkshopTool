"""name admission as the spec names it

Revision ID: 3829d0b7dede
Revises: 24db93d63f00
Create Date: 2026-08-03 07:35:30.879556

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3829d0b7dede'
down_revision: Union[str, Sequence[str], None] = '24db93d63f00'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Rename the two override values to the ones the spec uses.

    Same behaviour, same column; only the vocabulary moves. Done now rather
    than later because every place that reads it — copy, tests, the frontend
    switch — sets the word a little harder each release.
    """
    op.execute("UPDATE workshops SET admission = 'enabled' WHERE admission = 'open'")
    op.execute("UPDATE workshops SET admission = 'disabled' WHERE admission = 'closed'")


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("UPDATE workshops SET admission = 'open' WHERE admission = 'enabled'")
    op.execute("UPDATE workshops SET admission = 'closed' WHERE admission = 'disabled'")
