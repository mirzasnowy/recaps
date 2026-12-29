"""Device notes and independent trial balances."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002_cloud_notes"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def owner():
    return sa.Column("user_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)


def upgrade():
    op.create_table(
        "plan_meters", owner(),
        sa.Column("introductory", sa.Boolean, nullable=False),
        sa.Column("seconds", sa.Numeric, nullable=False),
        sa.Column("requests", sa.Integer, nullable=False),
        sa.Column("daily", sa.Integer, nullable=False),
        sa.Column("day", sa.String(10), nullable=False),
    )
    op.create_table(
        "cloud_notes", owner(),
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("content", sa.JSON().with_variant(JSONB, "postgresql"), nullable=False),
        sa.Column("text_bytes", sa.Integer, nullable=False),
        sa.Column("audio_key", sa.Text),
        sa.Column("audio_type", sa.Text),
        sa.Column("audio_bytes", sa.Integer, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("cloud_notes")
    op.drop_table("plan_meters")
