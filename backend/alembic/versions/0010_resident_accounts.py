"""resident accounts

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-05 11:10:03.075434
"""
from alembic import op
import sqlalchemy as sa


revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade() -> None:

    op.create_table('resident_accounts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('org_id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('email', sa.String(length=254), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('token_version', sa.Integer(), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], name=op.f('fk_resident_accounts_org_id_organizations')),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], name=op.f('fk_resident_accounts_tenant_id_tenants')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_resident_accounts')),
    sa.UniqueConstraint('email', name=op.f('uq_resident_accounts_email')),
    sa.UniqueConstraint('tenant_id', name=op.f('uq_resident_accounts_tenant_id'))
    )
    with op.batch_alter_table('resident_accounts', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_resident_accounts_org_id'), ['org_id'], unique=False)

    op.create_table('resident_invites',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('org_id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('email', sa.String(length=254), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('invited_by_id', sa.Integer(), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('accepted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['invited_by_id'], ['users.id'], name=op.f('fk_resident_invites_invited_by_id_users')),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], name=op.f('fk_resident_invites_org_id_organizations')),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], name=op.f('fk_resident_invites_tenant_id_tenants')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_resident_invites')),
    sa.UniqueConstraint('token_hash', name=op.f('uq_resident_invites_token_hash'))
    )
    with op.batch_alter_table('resident_invites', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_resident_invites_org_id'), ['org_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_resident_invites_tenant_id'), ['tenant_id'], unique=False)

    op.create_table('resident_reports',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('org_id', sa.Integer(), nullable=False),
    sa.Column('resident_id', sa.Integer(), nullable=False),
    sa.Column('tenant_id', sa.Integer(), nullable=False),
    sa.Column('unit_id', sa.Integer(), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('entry_permission', sa.Boolean(), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('request_id', sa.Integer(), nullable=True),
    sa.Column('reply_to_resident', sa.Text(), nullable=False),
    sa.Column('decided_by_id', sa.Integer(), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("status IN ('submitted', 'accepted', 'declined')", name=op.f('ck_resident_reports_status_valid')),
    sa.ForeignKeyConstraint(['decided_by_id'], ['users.id'], name=op.f('fk_resident_reports_decided_by_id_users')),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], name=op.f('fk_resident_reports_org_id_organizations')),
    sa.ForeignKeyConstraint(['request_id'], ['maintenance_requests.id'], name=op.f('fk_resident_reports_request_id_maintenance_requests')),
    sa.ForeignKeyConstraint(['resident_id'], ['resident_accounts.id'], name=op.f('fk_resident_reports_resident_id_resident_accounts')),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], name=op.f('fk_resident_reports_tenant_id_tenants')),
    sa.ForeignKeyConstraint(['unit_id'], ['units.id'], name=op.f('fk_resident_reports_unit_id_units')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_resident_reports'))
    )
    with op.batch_alter_table('resident_reports', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_resident_reports_created_at'), ['created_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_resident_reports_org_id'), ['org_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_resident_reports_resident_id'), ['resident_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_resident_reports_unit_id'), ['unit_id'], unique=False)




def downgrade() -> None:

    with op.batch_alter_table('resident_reports', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_resident_reports_unit_id'))
        batch_op.drop_index(batch_op.f('ix_resident_reports_resident_id'))
        batch_op.drop_index(batch_op.f('ix_resident_reports_org_id'))
        batch_op.drop_index(batch_op.f('ix_resident_reports_created_at'))

    op.drop_table('resident_reports')
    with op.batch_alter_table('resident_invites', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_resident_invites_tenant_id'))
        batch_op.drop_index(batch_op.f('ix_resident_invites_org_id'))

    op.drop_table('resident_invites')
    with op.batch_alter_table('resident_accounts', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_resident_accounts_org_id'))

    op.drop_table('resident_accounts')

