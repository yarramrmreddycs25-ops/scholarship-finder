"""Add explicit active state for database-managed scholarship records.

Legacy rows start inactive. Existing review state and all identifiers remain.
"""

from alembic import op
import sqlalchemy as sa

revision = "0012_active_catalogue"
down_revision = "0011_source_http"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "scholarships",
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "catalogue_management_audit",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("scholarship_id", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.String(length=32), nullable=False),
        sa.Column("operation", sa.String(length=24), nullable=False),
        sa.Column("before_state", sa.JSON(), nullable=True),
        sa.Column("after_state", sa.JSON(), nullable=True),
        sa.Column("backup_path", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_catalogue_management_audit_scholarship_id",
        "catalogue_management_audit",
        ["scholarship_id"],
    )


def downgrade():
    bind = op.get_bind()
    audit_rows = bind.execute(sa.text("SELECT COUNT(*) FROM catalogue_management_audit")).scalar()
    if audit_rows:
        raise RuntimeError("Refusing to discard catalogue management history; preserve a verified backup")
    active = bind.execute(sa.text("SELECT COUNT(*) FROM scholarships WHERE active=1")).scalar()
    if active:
        raise RuntimeError("Refusing to discard active catalogue flags; deactivate records or restore a verified backup")
    op.drop_column("scholarships", "active")
    op.drop_index("ix_catalogue_management_audit_scholarship_id", table_name="catalogue_management_audit")
    op.drop_table("catalogue_management_audit")
