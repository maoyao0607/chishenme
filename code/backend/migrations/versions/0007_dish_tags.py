"""Add tags to recipe versions."""

from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("dish_versions", sa.Column(
        "tags", sa.JSON(), server_default=sa.text("(JSON_ARRAY())"), nullable=False,
    ))


def downgrade() -> None:
    op.drop_column("dish_versions", "tags")
