"""per-organization AI feature switches

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-05 10:00:00
"""
import json

from alembic import op
import sqlalchemy as sa

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None
DEFAULT = {"classification": True, "drafts": True, "history_summary": True, "copilot_ai_routing": True}


def upgrade() -> None:
    with op.batch_alter_table('organization_settings', schema=None) as batch_op:
        batch_op.add_column(sa.Column('ai_features', sa.JSON(), nullable=False, server_default=json.dumps(DEFAULT)))
    op.create_table('ai_live_checks',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('org_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('ok', sa.Boolean(), nullable=False),
    sa.Column('provider', sa.String(length=20), nullable=False),
    sa.Column('model', sa.String(length=80), nullable=False),
    sa.Column('error_code', sa.String(length=40), nullable=False),
    sa.Column('detail', sa.String(length=300), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], name=op.f('fk_ai_live_checks_org_id_organizations')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_ai_live_checks_user_id_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ai_live_checks'))
    )
    with op.batch_alter_table('ai_live_checks', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_ai_live_checks_org_id'), ['org_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_ai_live_checks_created_at'), ['created_at'], unique=False)


def downgrade() -> None:
    op.drop_table('ai_live_checks')
    with op.batch_alter_table('organization_settings', schema=None) as batch_op:
        batch_op.drop_column('ai_features')
