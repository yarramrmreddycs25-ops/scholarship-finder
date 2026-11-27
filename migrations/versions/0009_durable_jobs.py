"""Durable, owner-scoped background jobs; no scholarship/profile changes."""
from alembic import op
import sqlalchemy as sa

revision = '0009_jobs'
down_revision = '0008_documents'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('background_jobs',
        sa.Column('id', sa.String(32), primary_key=True),
        sa.Column('kind', sa.String(30), nullable=False),
        sa.Column('owner_id', sa.String(32), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('payload', sa.JSON(), nullable=False),
        sa.Column('result', sa.JSON(), nullable=True),
        sa.Column('error_code', sa.String(80), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('started_at', sa.DateTime(), nullable=True),
        sa.Column('finished_at', sa.DateTime(), nullable=True),
        sa.Column('lease_token', sa.String(32), nullable=True))
    op.create_index('ix_jobs_status_created', 'background_jobs', ['status', 'created_at'])


def downgrade():
    if op.get_bind().execute(sa.text('SELECT COUNT(*) FROM background_jobs')).scalar():
        raise RuntimeError('Refusing to discard durable job history; preserve a verified backup and use a reviewed retention/archive procedure first')
    op.drop_index('ix_jobs_status_created', table_name='background_jobs')
    op.drop_table('background_jobs')
