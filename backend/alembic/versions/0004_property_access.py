"""property-level access restrictions

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-05 12:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('membership_properties',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('membership_id', sa.Integer(), nullable=False),
    sa.Column('property_id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['membership_id'], ['memberships.id'], name=op.f('fk_membership_properties_membership_id_memberships'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['property_id'], ['properties.id'], name=op.f('fk_membership_properties_property_id_properties')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_membership_properties')),
    sa.UniqueConstraint('membership_id', 'property_id', name=op.f('uq_membership_properties_membership_id'))
    )
    op.create_index(op.f('ix_membership_properties_membership_id'), 'membership_properties', ['membership_id'])
    op.create_index(op.f('ix_membership_properties_property_id'), 'membership_properties', ['property_id'])


    with op.batch_alter_table('invitations', schema=None) as batch_op:
        batch_op.add_column(sa.Column('property_ids', sa.JSON(), nullable=False, server_default='[]'))


def downgrade() -> None:
    with op.batch_alter_table('invitations', schema=None) as batch_op:
        batch_op.drop_column('property_ids')
    op.drop_index(op.f('ix_membership_properties_property_id'), table_name='membership_properties')
    op.drop_index(op.f('ix_membership_properties_membership_id'), table_name='membership_properties')
    op.drop_table('membership_properties')
