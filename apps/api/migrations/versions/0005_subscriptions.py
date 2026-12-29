"""Track the customer and owner for each subscription, including cancellations."""

import sqlalchemy as sa
from alembic import op

revision = "0005_subscriptions"
down_revision = "0004_upload_reservations"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "stripe_subscriptions",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("customer_id", sa.Text, nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("cancelled", sa.Boolean, nullable=False),
    )
    op.create_index("ix_stripe_subscriptions_user_id", "stripe_subscriptions", ["user_id"])


def downgrade():
    op.drop_table("stripe_subscriptions")
