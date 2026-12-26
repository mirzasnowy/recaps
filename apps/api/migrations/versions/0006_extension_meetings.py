"""Bind extension permissions to the meeting created with that token."""

import sqlalchemy as sa
from alembic import op

revision = "0006_extension_meetings"
down_revision = "0005_subscriptions"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "extension_meetings",
        sa.Column("meeting_id", sa.Uuid(), sa.ForeignKey("meetings.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("token_id", sa.Uuid(), sa.ForeignKey("api_tokens.id", ondelete="CASCADE"),
                  nullable=False),
    )


def downgrade():
    op.drop_table("extension_meetings")
