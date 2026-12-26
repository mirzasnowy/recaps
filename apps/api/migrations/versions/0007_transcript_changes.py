"""Owner-scoped glossary and segment revision history."""
import sqlalchemy as sa
from alembic import op

revision = "0007_transcript_changes"
down_revision = "0006_extension_meetings"
branch_labels = None
depends_on = None


def fk(name, parent, datatype):
    return sa.Column(name, datatype, sa.ForeignKey(parent + ".id", ondelete="CASCADE"), nullable=False, index=True)


def upgrade():
    op.create_table(
        "glossary_terms",
        sa.Column("id", sa.Uuid(), primary_key=True),
        fk("user_id", "users", sa.Uuid()),
        sa.Column("heard", sa.String(80), nullable=False),
        sa.Column("preferred", sa.String(80), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.UniqueConstraint("user_id", "heard", name="uq_glossary_owner_heard"),
    )
    pk = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
    op.create_table(
        "transcript_changes",
        sa.Column("id", pk, primary_key=True, autoincrement=True),
        fk("user_id", "users", sa.Uuid()),
        fk("meeting_id", "meetings", sa.Uuid()),
        fk("segment_id", "transcript_segments", pk),
        sa.Column("previous_summary", sa.JSON()),
        sa.Column("before", sa.Text(), nullable=False),
        sa.Column("proposed", sa.Text(), nullable=False),
        sa.Column("confirmed", sa.Text()),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("reason", sa.String(160), nullable=False),
        sa.Column("confidence", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
    )


def downgrade():
    op.drop_table("transcript_changes")
    op.drop_table("glossary_terms")
