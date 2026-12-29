"""Allow one configurable text connection per account."""

import sqlalchemy as sa
from alembic import op

revision = "0010_account_llm"
down_revision = "0009_groq_credentials"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("groq_credentials", sa.Column("provider", sa.String(24),
                                              nullable=False, server_default="groq"))
    op.add_column("groq_credentials", sa.Column("model", sa.String(128),
                                              nullable=False,
                                              server_default="openai/gpt-oss-20b"))
    op.add_column("groq_credentials", sa.Column("storage", sa.String(12),
                                              nullable=False, server_default="server"))
    op.execute(sa.text("UPDATE groq_credentials SET verified = false"))


def downgrade():
    op.execute(sa.text("DELETE FROM groq_credentials WHERE storage != 'server' OR provider != 'groq'"))
    for column in ("storage", "model", "provider"):
        op.drop_column("groq_credentials", column)
