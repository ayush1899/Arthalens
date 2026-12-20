"""Mode- and user-scoped filing index with PostgreSQL vector search."""
from alembic import op
import sqlalchemy as sa

revision = "20261220_evidence"
down_revision = "c51d2e7a9b43"
branch_labels = None
depends_on = None


def upgrade():
    pg = op.get_context().dialect.name == "postgresql"
    if pg:
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    vector = "vector(1024)" if pg else "TEXT"
    op.execute(sa.text(f"""CREATE TABLE IF NOT EXISTS private_evidence(
        owner_id TEXT NOT NULL, mode TEXT NOT NULL, symbol TEXT NOT NULL, source TEXT NOT NULL,
        published_at TEXT NOT NULL, received_at TEXT NOT NULL, digest TEXT NOT NULL,
        page INTEGER NOT NULL, offset_char INTEGER NOT NULL, quote TEXT NOT NULL,
        embedding {vector}, PRIMARY KEY(owner_id,mode,symbol,source,published_at,digest,page,offset_char))"""))
    if pg:
        op.execute("CREATE INDEX IF NOT EXISTS evidence_words ON private_evidence USING GIN(to_tsvector('simple',quote))")
        op.execute("CREATE INDEX IF NOT EXISTS evidence_similarity ON private_evidence USING hnsw(embedding vector_cosine_ops)")


def downgrade():
    # Preserve any privately indexed material on application rollback.
    if op.get_context().dialect.name == "postgresql":
        op.execute("DROP INDEX IF EXISTS evidence_similarity")
