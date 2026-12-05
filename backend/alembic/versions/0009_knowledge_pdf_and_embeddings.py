"""knowledge pdf and embeddings

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-05 11:06:39.649321
"""
from alembic import op
import sqlalchemy as sa


revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade() -> None:

    with op.batch_alter_table('knowledge_chunks', schema=None) as batch_op:
        batch_op.add_column(sa.Column('page', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('embedding', sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column('embedding_model', sa.String(length=80), nullable=True))

    with op.batch_alter_table('knowledge_documents', schema=None) as batch_op:
        batch_op.add_column(sa.Column('page_count', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('extraction_note', sa.Text(), nullable=False, server_default=''))
        batch_op.add_column(sa.Column('resident_visible', sa.Boolean(), nullable=False, server_default=sa.false()))




def downgrade() -> None:

    with op.batch_alter_table('knowledge_documents', schema=None) as batch_op:
        batch_op.drop_column('resident_visible')
        batch_op.drop_column('extraction_note')
        batch_op.drop_column('page_count')

    with op.batch_alter_table('knowledge_chunks', schema=None) as batch_op:
        batch_op.drop_column('embedding_model')
        batch_op.drop_column('embedding')
        batch_op.drop_column('page')


