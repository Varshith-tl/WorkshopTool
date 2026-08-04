"""workshop admission override

Who decides whether attendees can get in: the schedule, or the organizer.
Existing workshops adopt "scheduled", which for a workshop with no slot set
means unchanged behaviour — open once launched.

Revision ID: 30209dd6c10d
Revises: 7385f2312872
Create Date: 2026-08-02 08:09:13.826089

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '30209dd6c10d'
down_revision: Union[str, Sequence[str], None] = '7385f2312872'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "workshops",
        sa.Column(
            "admission",
            sa.String(length=16),
            server_default="scheduled",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("workshops", "admission")
