"""Widen dish version names and add an editable order title."""

from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "dish_versions", "name",
        existing_type=sa.String(60), type_=sa.String(64), existing_nullable=False,
    )
    op.add_column("orders", sa.Column(
        "title", sa.String(40), nullable=False, server_default="今晚吃什么",
    ))


def downgrade() -> None:
    op.drop_column("orders", "title")
    op.alter_column(
        "dish_versions", "name",
        existing_type=sa.String(64), type_=sa.String(60), existing_nullable=False,
    )
