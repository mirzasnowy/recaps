"""Skema awal Recaps (Bagian 6 + email_tokens + stripe_events).

Postgres: extension vector, embedding vector(384), kolom tsv tsvector
generated, indeks HNSW + GIN, server default gen_random_uuid().
SQLite (tes): embedding JSON, tsv/indeks vektor dilewati.

Revision ID: 0001_initial
Revises:
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

JSONB_OR_JSON = sa.JSON().with_variant(JSONB, "postgresql")
BIGINT_PK = sa.BigInteger().with_variant(sa.Integer, "sqlite")


def _embedding_type():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        from pgvector.sqlalchemy import Vector

        return Vector(384)
    return sa.JSON()


def _uuid_pk():
    return sa.Column("id", sa.Uuid, primary_key=True)


def _created():
    return sa.Column("created_at", sa.DateTime(timezone=True), nullable=False)


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    if is_pg:
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "users",
        _uuid_pk(),
        sa.Column("email", sa.Text, nullable=False, unique=True),
        sa.Column("password_hash", sa.Text),
        sa.Column("google_id", sa.Text, unique=True),
        sa.Column("stripe_customer_id", sa.Text, unique=True),
        sa.Column("email_verified_at", sa.DateTime(timezone=True)),
        sa.Column("plan", sa.Text, nullable=False, server_default="free"),
        sa.Column("default_mode", sa.Text, nullable=False, server_default="cloud"),
        sa.Column("profile_text", sa.Text, nullable=False, server_default=""),
        sa.Column("audio_retention_days", sa.Integer, nullable=False, server_default="0"),
        sa.Column("transcript_retention_days", sa.Integer),
        _created(),
        sa.CheckConstraint("plan IN ('free','plus')", name="users_plan_check"),
        sa.CheckConstraint(
            "default_mode IN ('cloud','private')", name="users_mode_check"
        ),
    )
    op.create_table(
        "sessions",
        _uuid_pk(),
        sa.Column(
            "user_id", sa.Uuid,
            sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("token_hash", sa.LargeBinary, nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        _created(),
    )
    op.create_index("ix_sessions_user_id", "sessions", ["user_id"])
    op.create_table(
        "api_tokens",
        _uuid_pk(),
        sa.Column(
            "user_id", sa.Uuid,
            sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("token_hash", sa.LargeBinary, nullable=False, unique=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True)),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        _created(),
    )
    op.create_index("ix_api_tokens_user_id", "api_tokens", ["user_id"])
    op.create_table(
        "email_tokens",
        _uuid_pk(),
        sa.Column(
            "user_id", sa.Uuid,
            sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("token_hash", sa.LargeBinary, nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        _created(),
        sa.CheckConstraint("kind IN ('verify','reset')", name="email_tokens_kind_check"),
    )
    op.create_index("ix_email_tokens_user_id", "email_tokens", ["user_id"])

    op.create_table(
        "meetings",
        _uuid_pk(),
        sa.Column(
            "user_id", sa.Uuid,
            sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("title", sa.Text, nullable=False, server_default="Rapat tanpa judul"),
        sa.Column("source", sa.Text, nullable=False),
        sa.Column("mode", sa.Text, nullable=False, server_default="cloud"),
        sa.Column("language", sa.Text, nullable=False, server_default="auto"),
        sa.Column("status", sa.Text, nullable=False, server_default="created"),
        sa.Column("error_code", sa.Text),
        sa.Column("audio_key", sa.Text),
        sa.Column("audio_bytes", sa.BigInteger),
        sa.Column("duration_sec", sa.Integer),
        sa.Column("use_kb", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("processing_started_at", sa.DateTime(timezone=True)),
        _created(),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("source IN ('upload','live')", name="meetings_source_check"),
        sa.CheckConstraint(
            "language IN ('auto','id','en','mixed')", name="meetings_language_check"
        ),
        sa.CheckConstraint(
            "status IN ('created','uploading','queued','processing','done','failed')",
            name="meetings_status_check",
        ),
        sa.CheckConstraint("mode IN ('cloud','private')", name="meetings_mode_check"),
    )
    op.create_index("meetings_user_created", "meetings", ["user_id", "created_at"])

    op.create_table(
        "transcript_segments",
        sa.Column("id", BIGINT_PK, primary_key=True, autoincrement=True),
        sa.Column(
            "meeting_id", sa.Uuid,
            sa.ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column(
            "user_id", sa.Uuid,
            sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("idx", sa.Integer, nullable=False),
        sa.Column("start_ms", sa.Integer, nullable=False),
        sa.Column("end_ms", sa.Integer, nullable=False),
        sa.Column("speaker", sa.Text),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("edited", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("meeting_id", "idx", name="uq_segment_meeting_idx"),
    )
    op.create_index(
        "ix_transcript_segments_meeting_id", "transcript_segments", ["meeting_id"]
    )
    op.create_index(
        "ix_transcript_segments_user_id", "transcript_segments", ["user_id"]
    )

    op.create_table(
        "transcript_chunks",
        sa.Column("id", BIGINT_PK, primary_key=True, autoincrement=True),
        sa.Column(
            "meeting_id", sa.Uuid,
            sa.ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column(
            "user_id", sa.Uuid,
            sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("start_ms", sa.Integer, nullable=False),
        sa.Column("end_ms", sa.Integer, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("embedding", _embedding_type(), nullable=False),
    )
    op.create_index("tchunks_meeting", "transcript_chunks", ["user_id", "meeting_id"])

    op.create_table(
        "summaries",
        sa.Column(
            "meeting_id", sa.Uuid,
            sa.ForeignKey("meetings.id", ondelete="CASCADE"), primary_key=True,
        ),
        sa.Column(
            "user_id", sa.Uuid,
            sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("summary_md", sa.Text, nullable=False),
        sa.Column("action_items", JSONB_OR_JSON, nullable=False, server_default="[]"),
        sa.Column("model", sa.Text, nullable=False),
        sa.Column("prompt_version", sa.Text, nullable=False),
        _created(),
    )
    op.create_index("ix_summaries_user_id", "summaries", ["user_id"])

    op.create_table(
        "documents",
        _uuid_pk(),
        sa.Column(
            "user_id", sa.Uuid,
            sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("filename", sa.Text, nullable=False),
        sa.Column("status", sa.Text, nullable=False, server_default="queued"),
        sa.Column("file_key", sa.Text),
        sa.Column("bytes", sa.BigInteger),
        sa.Column("error_code", sa.Text),
        _created(),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('queued','indexed','failed')", name="documents_status_check"
        ),
    )
    op.create_index("documents_user_created", "documents", ["user_id", "created_at"])

    op.create_table(
        "doc_chunks",
        sa.Column("id", BIGINT_PK, primary_key=True, autoincrement=True),
        sa.Column(
            "document_id", sa.Uuid,
            sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column(
            "user_id", sa.Uuid,
            sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("chunk_index", sa.Integer, nullable=False),
        sa.Column("page", sa.Integer),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("embedding", _embedding_type(), nullable=False),
    )
    op.create_index("dchunks_user", "doc_chunks", ["user_id"])
    op.create_index("ix_doc_chunks_document_id", "doc_chunks", ["document_id"])

    op.create_table(
        "usage_events",
        sa.Column("id", BIGINT_PK, primary_key=True, autoincrement=True),
        sa.Column(
            "user_id", sa.Uuid,
            sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column(
            "meeting_id", sa.Uuid,
            sa.ForeignKey("meetings.id", ondelete="SET NULL"),
        ),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("amount", sa.Numeric, nullable=False),
        sa.Column("cost_usd", sa.Numeric(12, 6), nullable=False, server_default="0"),
        _created(),
        sa.CheckConstraint(
            "kind IN ('asr_seconds','llm_in_tokens','llm_out_tokens',"
            "'embed_tokens','storage_bytes')",
            name="usage_kind_check",
        ),
    )
    op.create_index("usage_user_time", "usage_events", ["user_id", "created_at"])

    op.create_table(
        "qa_logs",
        sa.Column("id", BIGINT_PK, primary_key=True, autoincrement=True),
        sa.Column(
            "user_id", sa.Uuid,
            sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column(
            "meeting_id", sa.Uuid,
            sa.ForeignKey("meetings.id", ondelete="CASCADE"),
        ),
        sa.Column("question", sa.Text, nullable=False),
        sa.Column("answer", sa.Text),
        sa.Column("citations", JSONB_OR_JSON, nullable=False, server_default="[]"),
        sa.Column("timings_ms", JSONB_OR_JSON, nullable=False, server_default="{}"),
        sa.Column("model", sa.Text),
        sa.Column("feedback", sa.Integer),
        _created(),
        sa.CheckConstraint("feedback IN (-1, 1)", name="qa_feedback_check"),
    )
    op.create_index("qa_user_created", "qa_logs", ["user_id", "created_at"])

    op.create_table(
        "consents",
        sa.Column("id", BIGINT_PK, primary_key=True, autoincrement=True),
        sa.Column(
            "user_id", sa.Uuid,
            sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("version", sa.Text, nullable=False),
        sa.Column(
            "meeting_id", sa.Uuid,
            sa.ForeignKey("meetings.id", ondelete="SET NULL"),
        ),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_consents_user_id", "consents", ["user_id"])

    op.create_table(
        "stripe_events",
        sa.Column("id", sa.String, primary_key=True),
        sa.Column("type", sa.Text, nullable=False, server_default=""),
        _created(),
    )

    if is_pg:
        for table in ("users", "sessions", "api_tokens", "email_tokens",
                      "meetings", "documents"):
            op.execute(
                f"ALTER TABLE {table} ALTER COLUMN id SET DEFAULT gen_random_uuid()"
            )
        for table in ("transcript_chunks", "doc_chunks"):
            op.execute(
                f"ALTER TABLE {table} ADD COLUMN tsv tsvector "
                "GENERATED ALWAYS AS (to_tsvector('simple', text)) STORED"
            )
        op.execute(
            "CREATE INDEX tchunks_emb ON transcript_chunks "
            "USING hnsw (embedding vector_cosine_ops)"
        )
        op.execute("CREATE INDEX tchunks_tsv ON transcript_chunks USING gin (tsv)")
        op.execute(
            "CREATE INDEX dchunks_emb ON doc_chunks "
            "USING hnsw (embedding vector_cosine_ops)"
        )
        op.execute("CREATE INDEX dchunks_tsv ON doc_chunks USING gin (tsv)")


def downgrade() -> None:
    bind = op.get_bind()
    for table in (
        "stripe_events", "consents", "qa_logs", "usage_events", "doc_chunks",
        "documents", "summaries", "transcript_chunks", "transcript_segments",
        "meetings", "email_tokens", "api_tokens", "sessions", "users",
    ):
        op.drop_table(table)
    if bind.dialect.name == "postgresql":
        op.execute("DROP EXTENSION IF EXISTS vector")
