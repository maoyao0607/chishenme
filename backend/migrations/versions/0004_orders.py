"""Add orders, historical images, events and inbox."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.mysql import DATETIME

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "orders",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("family_id", sa.Uuid(), sa.ForeignKey("families.id"), nullable=False),
        sa.Column("sender_id", sa.Uuid(), sa.ForeignKey("family_members.id"), nullable=False),
        sa.Column("receiver_id", sa.Uuid(), sa.ForeignKey("family_members.id"), nullable=False),
        sa.Column("idempotency_key", sa.String(100, collation="utf8mb4_0900_bin"), nullable=False),
        sa.Column("request_digest", sa.String(64), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("items", sa.JSON(), nullable=False),
        sa.Column("created_at", DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.Column("viewed_at", DATETIME(fsp=6)),
        sa.UniqueConstraint("sender_id", "idempotency_key"),
        mysql_engine="InnoDB", mysql_charset="utf8mb4",
    )
    op.create_index("ix_orders_family_id", "orders", ["family_id"])
    op.create_index("ix_orders_receiver_state", "orders", ["receiver_id", "state"])
    op.create_table(
        "order_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("order_id", sa.Uuid(), sa.ForeignKey("orders.id"), nullable=False),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("family_members.id"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("created_at", DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        mysql_engine="InnoDB", mysql_charset="utf8mb4",
    )
    op.create_index("ix_order_events_order_id", "order_events", ["order_id"])
    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("member_id", sa.Uuid(), sa.ForeignKey("family_members.id"), nullable=False),
        sa.Column("order_id", sa.Uuid(), sa.ForeignKey("orders.id"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("created_at", DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.Column("read_at", DATETIME(fsp=6)),
        mysql_engine="InnoDB", mysql_charset="utf8mb4",
    )
    op.create_index("ix_notifications_member_read", "notifications", ["member_id", "read_at"])
    op.create_table(
        "order_images",
        sa.Column("order_id", sa.Uuid(), sa.ForeignKey("orders.id"), primary_key=True),
        sa.Column("media_id", sa.Uuid(), sa.ForeignKey("media.id"), primary_key=True),
        mysql_engine="InnoDB", mysql_charset="utf8mb4",
    )
    op.create_index("ix_order_images_media_id", "order_images", ["media_id"])


def downgrade() -> None:
    for table in ("order_images", "notifications", "order_events", "orders"):
        op.drop_table(table)
