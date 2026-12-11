"""Add sessions, families, membership and invitations."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.mysql import DATETIME

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "session_tokens",
        sa.Column("digest", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("expires_at", DATETIME(fsp=6), nullable=False),
        mysql_engine="InnoDB", mysql_charset="utf8mb4",
    )
    op.create_index("ix_session_tokens_user_id", "session_tokens", ["user_id"])
    op.create_index("ix_session_tokens_expires_at", "session_tokens", ["expires_at"])
    op.create_table(
        "families",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column("created_at", DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.Column("dissolved_at", DATETIME(fsp=6)),
        mysql_engine="InnoDB", mysql_charset="utf8mb4",
    )
    op.create_table(
        "family_members",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("family_id", sa.Uuid(), sa.ForeignKey("families.id"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("joined_at", DATETIME(fsp=6), server_default=sa.text("CURRENT_TIMESTAMP(6)"), nullable=False),
        sa.Column("left_at", DATETIME(fsp=6)),
        sa.Column("active_user_id", sa.Uuid(), sa.Computed(
            "CASE WHEN left_at IS NULL THEN user_id ELSE NULL END", persisted=True,
        )),
        mysql_engine="InnoDB", mysql_charset="utf8mb4",
    )
    op.create_index("uq_member_active_user", "family_members", ["active_user_id"], unique=True)
    op.create_index("ix_member_family_left", "family_members", ["family_id", "left_at"])
    op.create_table(
        "invites",
        sa.Column("token", sa.String(25), primary_key=True),
        sa.Column("code", sa.String(6), nullable=False, unique=True),
        sa.Column("family_id", sa.Uuid(), sa.ForeignKey("families.id"), nullable=False),
        sa.Column("creator_id", sa.Uuid(), sa.ForeignKey("family_members.id"), nullable=False),
        sa.Column("expires_at", DATETIME(fsp=6), nullable=False),
        sa.Column("max_uses", sa.Integer(), nullable=False),
        sa.Column("used_count", sa.Integer(), nullable=False),
        sa.Column("revoked_at", DATETIME(fsp=6)),
        mysql_engine="InnoDB", mysql_charset="utf8mb4",
    )
    op.create_index("ix_invites_family_id", "invites", ["family_id"])
    op.create_index("ix_invites_creator_id", "invites", ["creator_id"])
    op.create_table(
        "invite_rates",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("window_started_at", DATETIME(fsp=6), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        mysql_engine="InnoDB", mysql_charset="utf8mb4",
    )


def downgrade() -> None:
    for table in ("invite_rates", "invites", "family_members", "families", "session_tokens"):
        op.drop_table(table)
