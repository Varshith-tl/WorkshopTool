"""clusters and economics

Contributions gain the theme they were grouped into, opportunities gain the
number of distinct people who raised them, and each opportunity gains one row
of economic assumptions. Only the assumptions are stored — every figure a CXO
reads is derived from them at read time, so a number can never disagree with
what it was supposedly calculated from.

Revision ID: a4383af02261
Revises: 30209dd6c10d
Create Date: 2026-08-03 05:51:16.193853

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a4383af02261'
down_revision: Union[str, Sequence[str], None] = '30209dd6c10d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('economics_models',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('workspace_id', sa.Uuid(), nullable=False),
    sa.Column('opportunity_id', sa.Uuid(), nullable=False),
    sa.Column('people_affected', sa.Integer(), nullable=False),
    sa.Column('hours_each_per_week', sa.Float(), nullable=False),
    sa.Column('hourly_cost', sa.Float(), nullable=False),
    sa.Column('automation_potential', sa.Float(), nullable=False),
    sa.Column('build_cost', sa.Float(), nullable=False),
    sa.Column('run_cost_ratio', sa.Float(), nullable=False),
    sa.Column('source', sa.String(length=16), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['opportunity_id'], ['opportunities.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('opportunity_id')
    )
    op.create_index(op.f('ix_economics_models_opportunity_id'), 'economics_models', ['opportunity_id'], unique=False)
    op.create_index(op.f('ix_economics_models_workspace_id'), 'economics_models', ['workspace_id'], unique=False)
    op.add_column('opportunities', sa.Column('voices', sa.Integer(), server_default='1', nullable=False))
    op.add_column('pain_points', sa.Column('opportunity_id', sa.Uuid(), nullable=True))
    op.create_index(op.f('ix_pain_points_opportunity_id'), 'pain_points', ['opportunity_id'], unique=False)
    op.create_foreign_key(
        "fk_pain_points_opportunity_id",
        "pain_points",
        "opportunities",
        ["opportunity_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    # No explicit drop_constraint: dropping the column takes its foreign key
    # with it, and a named constraint that autogenerate wrote as None is a
    # downgrade that fails when someone finally runs it.
    op.drop_index(op.f('ix_pain_points_opportunity_id'), table_name='pain_points')
    op.drop_column('pain_points', 'opportunity_id')
    op.drop_column('opportunities', 'voices')
    op.drop_index(op.f('ix_economics_models_workspace_id'), table_name='economics_models')
    op.drop_index(op.f('ix_economics_models_opportunity_id'), table_name='economics_models')
    op.drop_table('economics_models')
