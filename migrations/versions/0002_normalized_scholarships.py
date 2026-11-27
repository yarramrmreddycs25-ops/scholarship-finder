"""Add typed scholarship fields while retaining every legacy column and JSON byte."""

from datetime import date
import hashlib
import json

from alembic import op
import sqlalchemy as sa
from scholarship_finder.normalization_v1 import normalize, serialize_projection

revision = "0002_normalized"
down_revision = "0001_legacy"
branch_labels = None
depends_on = None

# Frozen schema: never import mutable application metadata into this revision.
COLUMNS = [
    ("award_amount", sa.Text()),
    ("award_amount_value", sa.Float()),
    ("award_currency", sa.String(20)),
    *[
        (key, sa.JSON())
        for key in (
            "education_levels",
            "eligible_courses",
            "eligible_years",
            "eligible_states",
            "eligible_categories",
            "required_documents",
        )
    ],
    *[
        (key, sa.Float())
        for key in (
            "minimum_percentage",
            "minimum_cgpa",
            "cgpa_scale",
            "maximum_income",
        )
    ],
    ("opening_date", sa.Date()),
    ("deadline", sa.Date()),
    ("details_url", sa.String(2000)),
    ("application_url", sa.String(2000)),
    ("field_evidence", sa.JSON()),
    ("missing_information", sa.JSON()),
    ("status_changed_at", sa.DateTime(timezone=True)),
]
LEGACY_COLUMNS = (
    "id",
    "name",
    "provider",
    "description",
    "data",
    "source_url",
    "source_type",
    "retrieved_at",
    "last_verified",
    "fingerprint",
)


def fingerprint(row):
    return hashlib.sha256(
        json.dumps(
            {key: row[key] for key in LEGACY_COLUMNS}, sort_keys=True, default=str
        ).encode()
    ).hexdigest()


def upgrade():
    bind = op.get_bind()
    legacy = list(bind.execute(sa.text("SELECT * FROM scholarships")).mappings())
    with op.batch_alter_table("scholarships") as batch:
        for key, kind in COLUMNS:
            batch.add_column(sa.Column(key, kind, nullable=True))
        batch.add_column(
            sa.Column(
                "record_status",
                sa.String(20),
                nullable=False,
                server_default="needs_review",
            )
        )
        batch.create_check_constraint(
            "ck_scholarships_record_status",
            "record_status IN ('demo','candidate','needs_review','verified','rejected','archived')",
        )
    table = sa.Table("scholarships", sa.MetaData(), autoload_with=bind)
    archive = {}
    if "scholarship_v2_rollback" in sa.inspect(bind).get_table_names():
        archive = {
            r["scholarship_id"]: r
            for r in bind.execute(
                sa.text("SELECT * FROM scholarship_v2_rollback")
            ).mappings()
        }
    for row in legacy:
        values = normalize(dict(row))
        saved = archive.get(row["id"])
        if saved and saved["legacy_fingerprint"] == fingerprint(row):
            values = json.loads(saved["payload"])
            for key in ("opening_date", "deadline"):
                if values.get(key):
                    values[key] = date.fromisoformat(values[key])
            if values.get("status_changed_at"):
                from datetime import datetime

                values["status_changed_at"] = datetime.fromisoformat(
                    values["status_changed_at"]
                )
        bind.execute(table.update().where(table.c.id == row["id"]).values(**values))


def downgrade():
    bind = op.get_bind()
    # Save additive fields separately, so explicit lifecycle/evidence edits also
    # survive a downgrade/upgrade without rewriting legacy JSON.
    archive = sa.Table(
        "scholarship_v2_rollback",
        sa.MetaData(),
        sa.Column("scholarship_id", sa.Integer(), primary_key=True),
        sa.Column("legacy_fingerprint", sa.String(64), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
    )
    archive.create(bind, checkfirst=True)
    keys = [key for key, _ in COLUMNS] + ["record_status"]
    for row in bind.execute(sa.text("SELECT * FROM scholarships")).mappings():
        payload = {key: row[key] for key in keys}
        for key, kind in COLUMNS:
            if isinstance(kind, sa.JSON) and isinstance(payload[key], str):
                payload[key] = json.loads(payload[key])
        bind.execute(
            sa.text(
                "INSERT OR REPLACE INTO scholarship_v2_rollback (scholarship_id, legacy_fingerprint, payload) VALUES (:id, :fingerprint, :payload)"
            ),
            {
                "id": row["id"],
                "fingerprint": fingerprint(row),
                "payload": json.dumps(serialize_projection(payload)),
            },
        )
    with op.batch_alter_table("scholarships") as batch:
        batch.drop_constraint("ck_scholarships_record_status", type_="check")
        batch.drop_column("record_status")
        for key, _ in reversed(COLUMNS):
            batch.drop_column(key)
