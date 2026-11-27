"""Field evidence and explicit, owner-scoped document confirmation metadata."""
from alembic import op
import sqlalchemy as sa
revision='0008_documents'
down_revision='0007_links'
branch_labels=None
depends_on=None


def upgrade():
    op.add_column('document_results',sa.Column('analysis',sa.JSON(),nullable=True))
    op.add_column('document_results',sa.Column('profile_snapshot_hash',sa.String(64),nullable=True))
    op.add_column('document_results',sa.Column('confirmation',sa.JSON(),nullable=True))


def downgrade():
    bind=op.get_bind()
    if bind.execute(sa.text('SELECT COUNT(*) FROM document_results WHERE analysis IS NOT NULL OR confirmation IS NOT NULL')).scalar():
        raise RuntimeError('Refusing to discard retained document evidence/confirmation; wait for retention or preserve a verified backup')
    with op.batch_alter_table('document_results') as batch:
        for name in ('analysis','profile_snapshot_hash','confirmation'):batch.drop_column(name)
