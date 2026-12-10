"""Track when unreferenced media entered the retention window."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.mysql import DATETIME

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("media", sa.Column("orphaned_at", DATETIME(fsp=6)))
    op.add_column("media", sa.Column("purged_at", DATETIME(fsp=6)))


def downgrade() -> None:
    op.drop_column("media", "purged_at")
    op.drop_column("media", "orphaned_at")
