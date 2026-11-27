"""Accounts, revocable sessions, owned profiles and private extraction results.

Existing profile ownership is intentionally NULL; no legacy identity is inferred.
"""

from alembic import op
import sqlalchemy as sa

revision = "0003_auth"
down_revision = "0002_normalized"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("email", sa.String(254), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(512), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('student','admin')", name="ck_users_role"),
    )
    with op.batch_alter_table("profiles") as batch:
        batch.add_column(sa.Column("user_id", sa.String(32), nullable=True))
        batch.create_foreign_key(
            "fk_profiles_user_id_users", "users", ["user_id"], ["id"]
        )
        batch.create_unique_constraint("uq_profiles_user_id", ["user_id"])
    op.create_table(
        "auth_sessions",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "auth_attempts",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("failures", sa.Integer(), nullable=False),
        sa.Column("reset_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "document_results",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("extracted_fields", sa.JSON(), nullable=False),
        sa.Column("method", sa.String(40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    bind = op.get_bind()
    for table in ("users", "auth_sessions", "document_results"):
        if bind.execute(sa.text(f"SELECT COUNT(*) FROM {table}")).scalar():
            raise RuntimeError(
                "Refusing to drop account/session/document data. Restore a verified backup for full rollback."
            )
    op.drop_table("document_results")
    op.drop_table("auth_attempts")
    op.drop_table("auth_sessions")
    with op.batch_alter_table("profiles") as batch:
        batch.drop_constraint("uq_profiles_user_id", type_="unique")
        batch.drop_constraint("fk_profiles_user_id_users", type_="foreignkey")
        batch.drop_column("user_id")
    op.drop_table("users")
