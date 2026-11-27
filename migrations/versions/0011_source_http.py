"""Persist source-specific HTTP pacing and conditional response cache."""
from alembic import op
import sqlalchemy as sa

revision = '0011_source_http'
down_revision = '0010_discovery'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('sources', sa.Column('request_interval_seconds', sa.Integer(), nullable=False, server_default='5'))
    with op.batch_alter_table('sources') as batch:
        batch.create_check_constraint('ck_source_request_interval', 'request_interval_seconds BETWEEN 5 AND 86400')
    op.create_table(
        'source_http_cache',
        sa.Column('source_id', sa.Integer(), sa.ForeignKey('sources.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('url', sa.String(2000), primary_key=True),
        sa.Column('scope_hash', sa.String(64), nullable=False),
        sa.Column('etag', sa.String(1000)),
        sa.Column('last_modified', sa.String(200)),
        sa.Column('content_type', sa.String(200), nullable=False),
        sa.Column('body', sa.LargeBinary(), nullable=False),
        sa.Column('body_sha256', sa.String(64), nullable=False),
        sa.Column('checked_at', sa.DateTime(), nullable=False),
    )
    op.create_table(
        'source_host_rate',
        sa.Column('hostname', sa.String(253), primary_key=True),
        sa.Column('next_allowed_at', sa.Float(), nullable=False),
        sa.Column('minimum_interval_seconds', sa.Integer(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )


def downgrade():
    bind = op.get_bind()
    cached = bind.execute(sa.text('SELECT count(*) FROM source_http_cache')).scalar()
    rates = bind.execute(sa.text('SELECT count(*) FROM source_host_rate')).scalar()
    custom = bind.execute(sa.text('SELECT count(*) FROM sources WHERE request_interval_seconds != 5')).scalar()
    if cached or rates or custom:
        raise RuntimeError('Refusing to discard source HTTP cache/rate state; export a backup and use the reviewed cache-retention procedure first')
    op.drop_table('source_host_rate')
    op.drop_table('source_http_cache')
    with op.batch_alter_table('sources') as batch:
        batch.drop_constraint('ck_source_request_interval', type_='check')
        batch.drop_column('request_interval_seconds')
