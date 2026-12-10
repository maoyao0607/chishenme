"""Add versioned recipes and media records."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.mysql import DATETIME

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "media",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("family_id", sa.Uuid(), sa.ForeignKey("families.id"), nullable=False),
        sa.Column("uploader_id", sa.Uuid(), sa.ForeignKey("family_members.id"), nullable=False),
        sa.Column("content_type", sa.String(40), nullable=False),
        sa.Column("created_at", DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.Column("deleted_at", DATETIME(fsp=6)),
        mysql_engine="InnoDB", mysql_charset="utf8mb4",
    )
    op.create_index("ix_media_family_id", "media", ["family_id"])
    op.create_table(
        "dishes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("family_id", sa.Uuid(), sa.ForeignKey("families.id"), nullable=False),
        sa.Column("author_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("published_number", sa.Integer()),
        sa.Column("latest_number", sa.Integer(), nullable=False),
        sa.Column("created_at", DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.Column("deleted_at", DATETIME(fsp=6)),
        mysql_engine="InnoDB", mysql_charset="utf8mb4",
    )
    op.create_index("ix_dishes_family_id", "dishes", ["family_id"])
    op.create_table(
        "dish_versions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("dish_id", sa.Uuid(), sa.ForeignKey("dishes.id"), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column("category", sa.String(24), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("douyin_url", sa.String(1024)),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.UniqueConstraint("dish_id", "number"),
        mysql_engine="InnoDB", mysql_charset="utf8mb4",
    )
    op.create_table(
        "dish_images",
        sa.Column("version_id", sa.Uuid(), sa.ForeignKey("dish_versions.id"), primary_key=True),
        sa.Column("media_id", sa.Uuid(), sa.ForeignKey("media.id"), primary_key=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("trace_id", sa.String(128, collation="utf8mb4_0900_bin"), unique=True),
        mysql_engine="InnoDB", mysql_charset="utf8mb4",
    )
    op.create_index("ix_dish_images_media_id", "dish_images", ["media_id"])
    op.create_table(
        "jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("available_at", DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.Column("claimed_at", DATETIME(fsp=6)),
        sa.Column("error_code", sa.String(64)),
        sa.UniqueConstraint("kind", "target_id"),
        mysql_engine="InnoDB", mysql_charset="utf8mb4",
    )
    op.create_index("ix_jobs_poll", "jobs", ["state", "available_at"])


def downgrade() -> None:
    for table in ("jobs", "dish_images", "dish_versions", "dishes", "media"):
        op.drop_table(table)
