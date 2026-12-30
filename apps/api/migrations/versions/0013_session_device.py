"""Add optional device labels without invalidating existing sessions."""

import sqlalchemy as sa
from alembic import op

revision = "0013_session_device"
down_revision = "0012_segment_language"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("sessions", sa.Column("device_label", sa.String(48), nullable=True))


def downgrade():
    op.drop_column("sessions", "device_label")
