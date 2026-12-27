"""Distinguish internal accounts from public beta reservations."""
import sqlalchemy as sa
from alembic import op

revision = "0008_internal_accounts"
down_revision = "0007_transcript_changes"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("is_internal", sa.Boolean(), nullable=False,
                                    server_default=sa.false()))


def downgrade():
    op.drop_column("users", "is_internal")
