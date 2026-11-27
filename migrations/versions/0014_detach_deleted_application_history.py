"""Preserve application history when a permanently deleted scholarship is purged."""

from alembic import op
import sqlalchemy as sa

revision = "0014_detach_deleted_application_history"
down_revision = "0013_scholarship_soft_delete"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("applications", recreate="always") as batch:
        batch.alter_column(
            "scholarship_id", existing_type=sa.Integer(), nullable=True
        )
        batch.add_column(sa.Column("deleted_scholarship_id", sa.Integer(), nullable=True))


def downgrade():
    bind = op.get_bind()
    detached = bind.execute(sa.text(
        "SELECT COUNT(*) FROM applications WHERE scholarship_id IS NULL OR deleted_scholarship_id IS NOT NULL"
    )).scalar()
    if detached:
        raise RuntimeError(
            "Refusing to discard application scholarship history; restore the verified pre-purge backup first"
        )
    with op.batch_alter_table("applications", recreate="always") as batch:
        batch.drop_column("deleted_scholarship_id")
        batch.alter_column(
            "scholarship_id", existing_type=sa.Integer(), nullable=False
        )
