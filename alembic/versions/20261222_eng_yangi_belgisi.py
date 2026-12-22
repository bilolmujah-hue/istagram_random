"""eng_yangi_belgisi"""

import sqlalchemy as sa

from alembic import op

revision = 'b63ed3e8c3f5'
down_revision = '91602ec6849e'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('draws', sa.Column('is_newest', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.add_column('runs', sa.Column('is_newest', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    # Eski run'lar ham saqlangan vaqtlar bo'yicha tekshirib belgilanadi
    op.execute("""
        UPDATE runs SET is_newest = true
        WHERE status = 'done' AND comments_deleted_at IS NULL
          AND loaded_count >= max_comments AND comments_count > loaded_count
          AND NOT EXISTS (
            SELECT 1 FROM (
              SELECT run_id, posted_at, lag(posted_at) OVER (PARTITION BY run_id ORDER BY id) AS prev FROM comments
            ) c WHERE c.run_id = runs.id AND (c.posted_at IS NULL OR c.prev < c.posted_at))
    """)
    op.execute("""
        UPDATE draws SET is_newest = true FROM analyses a JOIN runs r ON r.id = a.run_id
        WHERE a.id = draws.analysis_id AND r.is_newest
    """)


def downgrade() -> None:
    op.drop_column('runs', 'is_newest')
    op.drop_column('draws', 'is_newest')
