"""Add review outcomes and one-shot dish creation keys."""

from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("dish_versions", sa.Column("review_reason", sa.String(200), nullable=True))
    op.add_column("dishes", sa.Column(
        "create_key", sa.String(100, collation="utf8mb4_0900_bin"), nullable=True,
    ))
    op.add_column("dishes", sa.Column("request_digest", sa.String(64), nullable=True))
    op.create_index(
        "uq_dish_author_create_key", "dishes", ["author_id", "create_key"], unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_dish_author_create_key", table_name="dishes")
    op.drop_column("dishes", "request_digest")
    op.drop_column("dishes", "create_key")
    op.drop_column("dish_versions", "review_reason")
