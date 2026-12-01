
"""add hybrid search support

Revision ID: 73f4ebd8696e
Revises: 0cefae9a078a
"""

from alembic import op


revision = "73f4ebd8696e"
down_revision = "0cefae9a078a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Add a generated PostgreSQL full-text search column.
    op.execute("""
        ALTER TABLE document_chunks
        ADD COLUMN search_vector tsvector
        GENERATED ALWAYS AS (
            to_tsvector('english', coalesce(content, ''))
        ) STORED
    """)

    # 2. Add a GIN index for keyword search.
    op.execute("""
        CREATE INDEX ix_chunks_search_vector
        ON document_chunks
        USING GIN (search_vector)
    """)

    # 3. Add an HNSW index for cosine similarity search.
    op.execute("""
        CREATE INDEX ix_chunks_embedding_hnsw
        ON document_chunks
        USING hnsw (embedding vector_cosine_ops)
        WHERE embedding IS NOT NULL
    """)


def downgrade() -> None:
    op.execute("""
        DROP INDEX IF EXISTS ix_chunks_embedding_hnsw
    """)

    op.execute("""
        DROP INDEX IF EXISTS ix_chunks_search_vector
    """)

    op.execute("""
        ALTER TABLE document_chunks
        DROP COLUMN IF EXISTS search_vector
    """)
