"""Store encrypted Groq credentials per account."""
import sqlalchemy as sa
from alembic import op

revision = "0009_groq_credentials"
down_revision = "0008_internal_accounts"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "groq_credentials",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("last_four", sa.String(4), nullable=False),
        sa.Column("verified", sa.Boolean(), nullable=False),
    )


def downgrade():
    op.drop_table("groq_credentials")
