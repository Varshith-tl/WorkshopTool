"""connected workshops and workshop-scoped research

Revision ID: f0594d376efe
Revises: 5bed86d0cca1
Create Date: 2026-08-01 15:36:51.216514

Rewritten 2026-08-05. As generated, this migration re-created all 21 tables the
initial schema had already created, and its downgrade dropped every one of them.
Autogenerate had been pointed at an empty PostgreSQL database while the initial
schema was authored against SQLite — the two engines spell the timestamp default
differently (`(CURRENT_TIMESTAMP)` against `now()`), which is the fingerprint
left across all 18 shared tables. Seeing no tables, autogenerate emitted the
whole schema as new work.

The consequence: `alembic upgrade head` failed on every fresh database with
`DuplicateTable: relation "users" already exists`. It went unseen because local
development and the test suite both build their schema with
`Base.metadata.create_all`, so nothing exercised this chain until a deployment
ran it against a real Postgres.

This is an edit to an existing migration rather than a new one on top, against
the usual rule. The rule protects databases that already hold a revision, and no
database can hold this one — it has never once run to completion. A corrective
migration stacked on top would be unreachable, because the broken step runs
first and aborts the transaction every time.

What follows is the delta this revision was always meant to carry: connected
workshops, and research scoped to a workshop.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f0594d376efe'
down_revision: Union[str, Sequence[str], None] = '5bed86d0cca1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Postgres would name this itself, but downgrade has to be able to say it out
# loud, so it is named here exactly as Postgres would have.
RESEARCH_RUNS_WORKSHOP_FK = 'research_runs_workshop_id_fkey'


def upgrade() -> None:
    """Upgrade schema."""
    # One workshop drawing on another: the join table, scoped to a workspace.
    op.create_table(
        'workshop_sources',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('workspace_id', sa.Uuid(), nullable=False),
        sa.Column('workshop_id', sa.Uuid(), nullable=False),
        sa.Column('source_workshop_id', sa.Uuid(), nullable=False),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(['source_workshop_id'], ['workshops.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workshop_id'], ['workshops.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('workshop_id', 'source_workshop_id'),
    )
    op.create_index(
        op.f('ix_workshop_sources_source_workshop_id'),
        'workshop_sources',
        ['source_workshop_id'],
        unique=False,
    )
    op.create_index(
        op.f('ix_workshop_sources_workshop_id'), 'workshop_sources', ['workshop_id'], unique=False
    )
    op.create_index(
        op.f('ix_workshop_sources_workspace_id'), 'workshop_sources', ['workspace_id'], unique=False
    )

    # Research belongs to a workshop. Nullable, because a run started before the
    # workshop existed is still a run.
    op.add_column('research_runs', sa.Column('workshop_id', sa.Uuid(), nullable=True))
    op.create_foreign_key(
        RESEARCH_RUNS_WORKSHOP_FK,
        'research_runs',
        'workshops',
        ['workshop_id'],
        ['id'],
        ondelete='CASCADE',
    )
    op.create_index(
        op.f('ix_research_runs_workshop_id'), 'research_runs', ['workshop_id'], unique=False
    )

    # Where a workshop came from. NOT NULL, so existing rows need a value: the
    # server default fills them, then it goes, because the model carries the
    # default in Python and a lingering server default would outlive it.
    op.add_column(
        'workshops',
        sa.Column('origin', sa.String(length=16), nullable=False, server_default='new'),
    )
    op.alter_column('workshops', 'origin', server_default=None)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('workshops', 'origin')

    op.drop_index(op.f('ix_research_runs_workshop_id'), table_name='research_runs')
    op.drop_constraint(RESEARCH_RUNS_WORKSHOP_FK, 'research_runs', type_='foreignkey')
    op.drop_column('research_runs', 'workshop_id')

    op.drop_index(op.f('ix_workshop_sources_workspace_id'), table_name='workshop_sources')
    op.drop_index(op.f('ix_workshop_sources_workshop_id'), table_name='workshop_sources')
    op.drop_index(op.f('ix_workshop_sources_source_workshop_id'), table_name='workshop_sources')
    op.drop_table('workshop_sources')
