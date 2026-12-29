"""Persist the language selected by ASR for each transcript segment."""

import sqlalchemy as sa
from alembic import op

revision = "0012_segment_language"
down_revision = "0011_upload_fingerprints"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("transcript_segments", sa.Column("language", sa.String(2), nullable=True))


def downgrade():
    op.drop_column("transcript_segments", "language")
