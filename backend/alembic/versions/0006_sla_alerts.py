"""SLA policy and alert history

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-05 16:00:00
"""
import json

from alembic import op
import sqlalchemy as sa

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None
POLICY = {"review_hours": 24, "assign_hours": {"emergency": 1, "high": 8, "normal": 24, "low": 72},
          "start_hours": {"emergency": 2, "high": 24, "normal": 72, "low": 168},
          "stalled_hours": {"emergency": 4, "high": 24, "normal": 72, "low": 168}, "verify_hours": 48, "warn_percent": 75}


def upgrade() -> None:
    with op.batch_alter_table('organization_settings', schema=None) as b:
        b.add_column(sa.Column('sla_policy', sa.JSON(), nullable=False, server_default=json.dumps(POLICY)))
    op.create_table('sla_alerts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('org_id', sa.Integer(), nullable=False),
    sa.Column('property_id', sa.Integer(), nullable=False),
    sa.Column('request_id', sa.Integer(), nullable=False),
    sa.Column('work_order_id', sa.Integer(), nullable=True),
    sa.Column('vendor_id', sa.Integer(), nullable=True),
    sa.Column('kind', sa.String(length=24), nullable=False),
    sa.Column('severity', sa.String(length=10), nullable=False),
    sa.Column('peak_severity', sa.String(length=10), nullable=False),
    sa.Column('first_seen_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('acknowledged_by_id', sa.Integer(), nullable=True),
    sa.Column('acknowledged_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('ack_note', sa.Text(), nullable=False, server_default=''),
    sa.Column('evidence', sa.JSON(), nullable=False),
    sa.Column('recommendation', sa.Text(), nullable=False, server_default=''),
    sa.CheckConstraint("severity IN ('notice','warning','critical')", name=op.f('ck_sla_alerts_severity_valid')),
    sa.ForeignKeyConstraint(['acknowledged_by_id'], ['users.id'], name=op.f('fk_sla_alerts_acknowledged_by_id_users')),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], name=op.f('fk_sla_alerts_org_id_organizations')),
    sa.ForeignKeyConstraint(['property_id'], ['properties.id'], name=op.f('fk_sla_alerts_property_id_properties')),
    sa.ForeignKeyConstraint(['request_id'], ['maintenance_requests.id'], name=op.f('fk_sla_alerts_request_id_maintenance_requests')),
    sa.ForeignKeyConstraint(['vendor_id'], ['vendors.id'], name=op.f('fk_sla_alerts_vendor_id_vendors')),
    sa.ForeignKeyConstraint(['work_order_id'], ['work_orders.id'], name=op.f('fk_sla_alerts_work_order_id_work_orders')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sla_alerts'))
    )
    op.create_index('ix_sla_alerts_org_open', 'sla_alerts', ['org_id', 'resolved_at'])
    op.create_index('ix_sla_alerts_lookup', 'sla_alerts', ['org_id', 'kind', 'request_id'])
    op.create_index(op.f('ix_sla_alerts_property_id'), 'sla_alerts', ['property_id'])
    op.create_index(op.f('ix_sla_alerts_request_id'), 'sla_alerts', ['request_id'])


def downgrade() -> None:
    op.drop_table('sla_alerts')
    with op.batch_alter_table('organization_settings', schema=None) as b:
        b.drop_column('sla_policy')
