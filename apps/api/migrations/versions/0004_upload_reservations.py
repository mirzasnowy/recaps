"""Bound and clean up writable upload objects."""

import sqlalchemy as sa
from alembic import op

revision = "0004_upload_reservations"
down_revision = "0003_ai_spend"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "upload_reservations",
        sa.Column("key", sa.String(200), primary_key=True),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed", sa.Boolean(), nullable=False),
    )
    op.create_index("uploads_expiry", "upload_reservations", ["expires_at"])
    op.create_index("uploads_owner", "upload_reservations", ["user_id"])


def downgrade():
    op.drop_table("upload_reservations")
