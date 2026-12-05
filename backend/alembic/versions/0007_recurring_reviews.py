"""recurring issue reviews

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-05 18:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('recurring_reviews',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('org_id', sa.Integer(), nullable=False),
    sa.Column('pattern_key', sa.String(length=80), nullable=False),
    sa.Column('property_id', sa.Integer(), nullable=True),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('note', sa.Text(), nullable=False, server_default=''),
    sa.Column('count_at_review', sa.Integer(), nullable=False),
    sa.Column('reviewed_by_id', sa.Integer(), nullable=False),
    sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("status IN ('reviewed', 'dismissed', 'action_planned')", name=op.f('ck_recurring_reviews_status_valid')),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], name=op.f('fk_recurring_reviews_org_id_organizations')),
    sa.ForeignKeyConstraint(['property_id'], ['properties.id'], name=op.f('fk_recurring_reviews_property_id_properties')),
    sa.ForeignKeyConstraint(['reviewed_by_id'], ['users.id'], name=op.f('fk_recurring_reviews_reviewed_by_id_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_recurring_reviews')),
    sa.UniqueConstraint('org_id', 'pattern_key', name=op.f('uq_recurring_reviews_org_id'))
    )


def downgrade() -> None:
    op.drop_table('recurring_reviews')
