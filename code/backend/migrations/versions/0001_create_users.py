"""Create the user identity table."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.mysql import DATETIME

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("openid", sa.String(128, collation="utf8mb4_0900_bin"), nullable=False),
        sa.Column("unionid", sa.String(128)),
        sa.Column("nickname", sa.String(64)),
        sa.Column(
            "created_at", DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.UniqueConstraint("openid"),
        mysql_engine="InnoDB", mysql_charset="utf8mb4",
    )


def downgrade() -> None:
    op.drop_table("users")
