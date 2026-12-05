"""evidence-based completion and verification

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-05 14:00:00
"""
import json

from alembic import op
import sqlalchemy as sa

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None
POLICY = {"require_photo": False, "require_report": False, "require_cost": False, "require_independent_verifier": False}


def upgrade() -> None:
    with op.batch_alter_table('work_orders', schema=None) as b:
        b.add_column(sa.Column('completion_report', sa.JSON(), nullable=False, server_default='{}'))
        b.add_column(sa.Column('completed_by_id', sa.Integer(), nullable=True))
        b.add_column(sa.Column('info_requested_at', sa.DateTime(timezone=True), nullable=True))
        b.add_column(sa.Column('info_request_note', sa.Text(), nullable=False, server_default=''))
        b.add_column(sa.Column('reopen_count', sa.Integer(), nullable=False, server_default='0'))
        b.add_column(sa.Column('verification_snapshot', sa.JSON(), nullable=False, server_default='{}'))
        b.create_foreign_key(op.f('fk_work_orders_completed_by_id_users'), 'users', ['completed_by_id'], ['id'])
    with op.batch_alter_table('work_order_events', schema=None) as b:
        b.add_column(sa.Column('kind', sa.String(length=24), nullable=False, server_default='status'))
    with op.batch_alter_table('organization_settings', schema=None) as b:
        b.add_column(sa.Column('verification_policy', sa.JSON(), nullable=False, server_default=json.dumps(POLICY)))


def downgrade() -> None:
    with op.batch_alter_table('organization_settings', schema=None) as b:
        b.drop_column('verification_policy')
    with op.batch_alter_table('work_order_events', schema=None) as b:
        b.drop_column('kind')
    with op.batch_alter_table('work_orders', schema=None) as b:
        b.drop_constraint(op.f('fk_work_orders_completed_by_id_users'), type_='foreignkey')
        for c in ('verification_snapshot', 'reopen_count', 'info_request_note', 'info_requested_at', 'completed_by_id',
                  'completion_report'):
            b.drop_column(c)
