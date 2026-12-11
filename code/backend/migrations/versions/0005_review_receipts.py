"""Persist WeChat image receipts until their trace IDs are linked."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.mysql import DATETIME

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "review_receipts",
        sa.Column("trace_id", sa.String(128, collation="utf8mb4_0900_bin"), primary_key=True),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("received_at", DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        mysql_engine="InnoDB", mysql_charset="utf8mb4",
    )


def downgrade() -> None:
    op.drop_table("review_receipts")
