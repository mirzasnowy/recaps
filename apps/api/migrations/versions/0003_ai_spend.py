"""Aggregate provider budget independent of personal data."""
import sqlalchemy as sa
from alembic import op

revision = "0003_ai_spend"
down_revision = "0002_cloud_notes"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ai_spend",
        sa.Column("month", sa.String(7), primary_key=True),
        sa.Column("committed", sa.BigInteger, nullable=False),
        sa.Column("reported", sa.BigInteger, nullable=False),
        sa.Column("attempts", sa.BigInteger, nullable=False),
    )


def downgrade():
    op.drop_table("ai_spend")
