"""Retained source archive, discovery evidence and durable schedule configuration."""
from alembic import op
import sqlalchemy as sa

revision = '0010_discovery'
down_revision = '0009_jobs'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('sources', sa.Column('archived_at', sa.DateTime(), nullable=True))
    op.add_column('sources', sa.Column('discovery_evidence', sa.JSON(), nullable=True))
    op.add_column('sources', sa.Column('collection_schedule', sa.JSON(), nullable=True))


def downgrade():
    count = op.get_bind().execute(sa.text("SELECT count(*) FROM sources WHERE archived_at IS NOT NULL OR (discovery_evidence IS NOT NULL AND discovery_evidence!='null') OR (collection_schedule IS NOT NULL AND collection_schedule!='null')")).scalar()
    if count:
        raise RuntimeError('Refusing to discard source discovery/archive/schedule evidence; export and review a backup first')
    for column in ('collection_schedule', 'discovery_evidence', 'archived_at'):
        op.drop_column('sources', column)
