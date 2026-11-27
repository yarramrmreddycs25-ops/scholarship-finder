"""Fail-closed source registry; legacy run and source values remain intact."""
from alembic import op
import sqlalchemy as sa

revision = '0005_sources'
down_revision = '0004_catalogue'
branch_labels = None
depends_on = None


def upgrade():
    for name, kind, default in [
        ('approved_domains', sa.JSON(), '[]'),
        ('policy_status', sa.String(30), 'unknown'),
        ('automation_method', sa.String(30), 'manual_import'),
        ('adapter_name', sa.String(80), 'generic_html_v1'),
        ('health_status', sa.String(40), 'blocked_policy'),
        ('last_error', sa.Text(), ''),
    ]:
        op.add_column('sources', sa.Column(name, kind, nullable=False, server_default=default))
    op.add_column('sources', sa.Column('policy_evidence', sa.JSON(), nullable=True))
    op.add_column('sources', sa.Column('last_run_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('sources', sa.Column('next_fetch_at', sa.DateTime(timezone=True), nullable=True))
    op.create_table('source_policy_audit',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('source_id', sa.Integer(), nullable=False),
        sa.Column('actor', sa.String(128), nullable=False),
        sa.Column('action', sa.String(40), nullable=False),
        sa.Column('before_state', sa.JSON(), nullable=True),
        sa.Column('after_state', sa.JSON(), nullable=True),
        sa.Column('backup_path', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False))


def downgrade():
    bind = op.get_bind()
    if bind.execute(sa.text('SELECT COUNT(*) FROM source_policy_audit')).scalar() or bind.execute(sa.text('SELECT COUNT(*) FROM sources WHERE policy_evidence IS NOT NULL')).scalar():
        raise RuntimeError('Refusing to discard source policy evidence or audit history; preserve a verified backup')
    op.drop_table('source_policy_audit')
    with op.batch_alter_table('sources') as batch:
        for name in ['approved_domains','policy_status','automation_method','adapter_name','health_status','last_error','policy_evidence','last_run_at','next_fetch_at']:
            batch.drop_column(name)
