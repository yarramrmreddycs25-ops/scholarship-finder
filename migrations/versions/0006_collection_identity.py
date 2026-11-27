"""Stable per-source candidate identities; no automatic legacy reclassification."""
from alembic import op
import sqlalchemy as sa

revision='0006_extraction'
down_revision='0005_sources'
branch_labels=None
depends_on=None


def upgrade():
    op.create_table('collection_identities',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('source_key',sa.String(2000),nullable=False),
        sa.Column('source_identifier',sa.String(300),nullable=False),
        sa.Column('canonical_url',sa.String(2000),nullable=False),
        sa.Column('scholarship_id',sa.Integer(),sa.ForeignKey('scholarships.id'),nullable=False),
        sa.UniqueConstraint('source_key','source_identifier',name='uq_collection_source_identifier'),
        sa.UniqueConstraint('source_key','canonical_url',name='uq_collection_source_url'))


def downgrade():
    if op.get_bind().execute(sa.text('SELECT COUNT(*) FROM collection_identities')).scalar():
        raise RuntimeError('Refusing to discard populated collection identity history; preserve a verified backup')
    op.drop_table('collection_identities')
