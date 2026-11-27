"""Separate, independently reviewed destination proofs and retained audit history."""
from alembic import op
import sqlalchemy as sa
revision='0007_links'
down_revision='0006_extraction'
branch_labels=None
depends_on=None


def upgrade():
    op.create_table('official_links',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('scholarship_id',sa.Integer(),sa.ForeignKey('scholarships.id'),nullable=False),
        sa.Column('field',sa.String(30),nullable=False),
        sa.Column('published_url',sa.Text(),nullable=True),
        sa.Column('final_url',sa.Text(),nullable=True),
        sa.Column('destination_kind',sa.String(30),nullable=False),
        sa.Column('status',sa.String(30),nullable=False),
        sa.Column('reason',sa.Text(),nullable=False),
        sa.Column('evidence',sa.JSON(),nullable=True),
        sa.UniqueConstraint('scholarship_id','field',name='uq_official_link_field'))
    op.create_table('official_link_audit',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('scholarship_id',sa.Integer(),sa.ForeignKey('scholarships.id'),nullable=False),
        sa.Column('actor',sa.String(128),nullable=False),
        sa.Column('operation',sa.String(30),nullable=False),
        sa.Column('before_state',sa.JSON(),nullable=True),
        sa.Column('after_state',sa.JSON(),nullable=True),
        sa.Column('backup_path',sa.Text(),nullable=False),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False))


def downgrade():
    bind=op.get_bind()
    if bind.execute(sa.text('SELECT COUNT(*) FROM official_links')).scalar() or bind.execute(sa.text('SELECT COUNT(*) FROM official_link_audit')).scalar():
        raise RuntimeError('Refusing to discard official-link reviews/audit history; preserve a verified backup')
    op.drop_table('official_link_audit');op.drop_table('official_links')
