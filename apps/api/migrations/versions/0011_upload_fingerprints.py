"""Remember fingerprints for owner-scoped duplicate upload warnings."""

import sqlalchemy as sa
from alembic import op

revision = "0011_upload_fingerprints"
down_revision = "0010_account_llm"
branch_labels = None
depends_on = None


def upgrade():
    for table in ("meetings", "documents"):
        op.add_column(table, sa.Column("content_fingerprint", sa.String(64), nullable=True))


def downgrade():
    for table in ("documents", "meetings"):
        op.drop_column(table, "content_fingerprint")
