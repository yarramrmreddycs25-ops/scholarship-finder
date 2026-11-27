"""Add a tombstone for audited scholarship deletion.

Deleted records and their relationships remain in SQLite for audit/recovery, but
they are excluded from normal catalogue reads and cannot be revived by imports.
"""

from alembic import op
import sqlalchemy as sa

revision = "0013_scholarship_soft_delete"
down_revision = "0012_active_catalogue"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "scholarships",
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade():
    bind = op.get_bind()
    deleted = bind.execute(sa.text("SELECT COUNT(*) FROM scholarships WHERE deleted_at IS NOT NULL")).scalar()
    if deleted:
        raise RuntimeError(
            "Refusing to erase scholarship deletion tombstones; restore or export them before downgrade"
        )
    op.drop_column("scholarships", "deleted_at")
