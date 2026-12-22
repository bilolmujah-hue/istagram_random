"""har_xil_odam"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = 'c4d27a91e6b0'
down_revision = 'b63ed3e8c3f5'
branch_labels = None
depends_on = None

JSON = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.add_column('comments', sa.Column('owner_id', sa.String(length=32), nullable=True))
    op.add_column('draws', sa.Column('people', sa.Integer(), nullable=True))
    for table in ('runs', 'draws'):
        op.add_column(table, sa.Column('method', sa.String(length=16), nullable=True))
        op.add_column(table, sa.Column('days', sa.Integer(), server_default=sa.text('0'), nullable=False))
    op.add_column('runs', sa.Column('target_users', sa.Integer(), server_default=sa.text('0'), nullable=False))
    op.add_column('runs', sa.Column('paid_count', sa.Integer(), server_default=sa.text('0'), nullable=False))
    op.add_column('runs', sa.Column('stop_reason', sa.String(length=16), nullable=True))
    op.add_column('runs', sa.Column('parts', JSON, server_default=sa.text("'[]'"), nullable=False))
    op.add_column('runs', sa.Column('preview', JSON, server_default=sa.text("'[]'"), nullable=False))
    op.add_column('runs', sa.Column('worker', sa.String(length=32), nullable=True))
    op.add_column('runs', sa.Column('heartbeat_at', sa.DateTime(timezone=True), nullable=True))
    # Eski natijalar ham rost yozilsin: eng yangilaridanmi yoki hammasidanmi
    op.execute("UPDATE runs SET method = CASE WHEN is_newest THEN 'newest' ELSE 'all' END WHERE status = 'done'")
    op.execute("UPDATE draws SET method = CASE WHEN is_newest THEN 'newest' ELSE 'all' END")
    # Endi layksizlar ham kommentlab emas, odamlab sanaladi
    op.execute("""
        UPDATE runs SET zero_like_count = (
            SELECT count(DISTINCT c.username) FROM comments c WHERE c.run_id = runs.id AND c.likes = 0)
        WHERE status = 'done' AND comments_deleted_at IS NULL
    """)


def downgrade() -> None:
    for column in ('heartbeat_at', 'worker', 'preview', 'parts', 'stop_reason', 'paid_count', 'target_users'):
        op.drop_column('runs', column)
    for table in ('draws', 'runs'):
        op.drop_column(table, 'days')
        op.drop_column(table, 'method')
    op.drop_column('draws', 'people')
    op.drop_column('comments', 'owner_id')
