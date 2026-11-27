"""Explicit source-review evidence and append-only reversible catalogue decisions."""

from alembic import op
import sqlalchemy as sa

revision = "0004_catalogue"
down_revision = "0003_auth"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "scholarships", sa.Column("verification_evidence", sa.JSON(), nullable=True)
    )
    op.create_table(
        "catalogue_audit_runs",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("operation", sa.String(20), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("policy_version", sa.String(40), nullable=False),
        sa.Column("backup_path", sa.Text(), nullable=False),
        sa.Column("reverts_run_id", sa.String(32), nullable=True),
    )
    op.create_table(
        "catalogue_audit_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "run_id",
            sa.String(32),
            sa.ForeignKey("catalogue_audit_runs.id"),
            nullable=False,
        ),
        sa.Column(
            "scholarship_id",
            sa.Integer(),
            sa.ForeignKey("scholarships.id"),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("before_state", sa.JSON(), nullable=False),
        sa.Column("after_state", sa.JSON(), nullable=False),
        sa.Column("before_hash", sa.String(64), nullable=False),
        sa.Column("after_hash", sa.String(64), nullable=False),
    )


def downgrade():
    bind = op.get_bind()
    if (
        bind.execute(sa.text("SELECT COUNT(*) FROM catalogue_audit_runs")).scalar()
        or bind.execute(
            sa.text(
                "SELECT COUNT(*) FROM scholarships WHERE verification_evidence IS NOT NULL"
            )
        ).scalar()
    ):
        raise RuntimeError(
            "Refusing to discard catalogue audit history or verification evidence; preserve/restore a verified backup"
        )
    op.drop_table("catalogue_audit_entries")
    op.drop_table("catalogue_audit_runs")
    with op.batch_alter_table("scholarships") as batch:
        batch.drop_column("verification_evidence")
