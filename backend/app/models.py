from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, Computed, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .db import UTCTimestamp


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    openid: Mapped[str] = mapped_column(String(128, collation="utf8mb4_0900_bin"), unique=True)
    unionid: Mapped[str | None] = mapped_column(String(128))
    nickname: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        UTCTimestamp(), server_default=text("CURRENT_TIMESTAMP(6)")
    )


class SessionToken(Base):
    __tablename__ = "session_tokens"

    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    expires_at: Mapped[datetime] = mapped_column(UTCTimestamp(), index=True)


class Family(Base):
    __tablename__ = "families"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(
        UTCTimestamp(), server_default=text("CURRENT_TIMESTAMP(6)")
    )
    dissolved_at: Mapped[datetime | None] = mapped_column(UTCTimestamp())


class Member(Base):
    __tablename__ = "family_members"
    __table_args__ = (
        Index("uq_member_active_user", "active_user_id", unique=True),
        Index("ix_member_family_left", "family_id", "left_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    family_id: Mapped[UUID] = mapped_column(ForeignKey("families.id"))
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    joined_at: Mapped[datetime] = mapped_column(
        UTCTimestamp(), server_default=text("CURRENT_TIMESTAMP(6)")
    )
    left_at: Mapped[datetime | None] = mapped_column(UTCTimestamp())
    active_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(), Computed("CASE WHEN left_at IS NULL THEN user_id ELSE NULL END", persisted=True),
    )


class Invite(Base):
    __tablename__ = "invites"

    token: Mapped[str] = mapped_column(String(25), primary_key=True)
    code: Mapped[str] = mapped_column(String(6), unique=True)
    family_id: Mapped[UUID] = mapped_column(ForeignKey("families.id"), index=True)
    creator_id: Mapped[UUID] = mapped_column(ForeignKey("family_members.id"), index=True)
    expires_at: Mapped[datetime] = mapped_column(UTCTimestamp())
    max_uses: Mapped[int] = mapped_column(Integer)
    used_count: Mapped[int] = mapped_column(Integer, default=0)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCTimestamp())


class InviteRate(Base):
    __tablename__ = "invite_rates"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    window_started_at: Mapped[datetime] = mapped_column(UTCTimestamp())
    attempts: Mapped[int] = mapped_column(Integer)


class Media(Base):
    __tablename__ = "media"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    family_id: Mapped[UUID] = mapped_column(ForeignKey("families.id"), index=True)
    uploader_id: Mapped[UUID] = mapped_column(ForeignKey("family_members.id"))
    content_type: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(UTCTimestamp(), server_default=text("CURRENT_TIMESTAMP(6)"))
    deleted_at: Mapped[datetime | None] = mapped_column(UTCTimestamp())
    orphaned_at: Mapped[datetime | None] = mapped_column(UTCTimestamp())
    purged_at: Mapped[datetime | None] = mapped_column(UTCTimestamp())


class Dish(Base):
    __tablename__ = "dishes"
    __table_args__ = (UniqueConstraint("author_id", "create_key"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    family_id: Mapped[UUID] = mapped_column(ForeignKey("families.id"), index=True)
    author_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    published_number: Mapped[int | None]
    latest_number: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(UTCTimestamp(), server_default=text("CURRENT_TIMESTAMP(6)"))
    deleted_at: Mapped[datetime | None] = mapped_column(UTCTimestamp())
    create_key: Mapped[str | None] = mapped_column(String(100, collation="utf8mb4_0900_bin"))
    request_digest: Mapped[str | None] = mapped_column(String(64))


class DishVersion(Base):
    __tablename__ = "dish_versions"
    __table_args__ = (UniqueConstraint("dish_id", "number"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    dish_id: Mapped[UUID] = mapped_column(ForeignKey("dishes.id"))
    number: Mapped[int]
    name: Mapped[str] = mapped_column(String(64))
    category: Mapped[str] = mapped_column(String(24))
    description: Mapped[str] = mapped_column(Text)
    tags: Mapped[list[str]] = mapped_column(JSON, server_default=text("(JSON_ARRAY())"))
    douyin_url: Mapped[str | None] = mapped_column(String(1024))
    status: Mapped[str] = mapped_column(String(16), default="pending")
    review_reason: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(UTCTimestamp(), server_default=text("CURRENT_TIMESTAMP(6)"))


class DishImage(Base):
    __tablename__ = "dish_images"

    version_id: Mapped[UUID] = mapped_column(ForeignKey("dish_versions.id"), primary_key=True)
    media_id: Mapped[UUID] = mapped_column(ForeignKey("media.id"), primary_key=True, index=True)
    position: Mapped[int]
    status: Mapped[str] = mapped_column(String(16), default="pending")
    trace_id: Mapped[str | None] = mapped_column(String(128, collation="utf8mb4_0900_bin"), unique=True)


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("kind", "target_id"),
        Index("ix_jobs_poll", "state", "available_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    kind: Mapped[str] = mapped_column(String(24))
    target_id: Mapped[UUID]
    state: Mapped[str] = mapped_column(String(16), default="pending")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    available_at: Mapped[datetime] = mapped_column(UTCTimestamp(), server_default=text("CURRENT_TIMESTAMP(6)"))
    claimed_at: Mapped[datetime | None] = mapped_column(UTCTimestamp())
    error_code: Mapped[str | None] = mapped_column(String(64))


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("sender_id", "idempotency_key"),
        Index("ix_orders_receiver_state", "receiver_id", "state"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    family_id: Mapped[UUID] = mapped_column(ForeignKey("families.id"), index=True)
    sender_id: Mapped[UUID] = mapped_column(ForeignKey("family_members.id"))
    receiver_id: Mapped[UUID] = mapped_column(ForeignKey("family_members.id"))
    idempotency_key: Mapped[str] = mapped_column(String(100, collation="utf8mb4_0900_bin"))
    request_digest: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(16), default="sent")
    title: Mapped[str] = mapped_column(String(40), default="今晚吃什么", server_default=text("'今晚吃什么'"))
    note: Mapped[str] = mapped_column(Text)
    items: Mapped[list[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCTimestamp(), server_default=text("CURRENT_TIMESTAMP(6)"))
    viewed_at: Mapped[datetime | None] = mapped_column(UTCTimestamp())


class OrderEvent(Base):
    __tablename__ = "order_events"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(ForeignKey("orders.id"), index=True)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("family_members.id"))
    kind: Mapped[str] = mapped_column(String(16))
    note: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCTimestamp(), server_default=text("CURRENT_TIMESTAMP(6)"))


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_member_read", "member_id", "read_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    member_id: Mapped[UUID] = mapped_column(ForeignKey("family_members.id"))
    order_id: Mapped[UUID] = mapped_column(ForeignKey("orders.id"))
    kind: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(UTCTimestamp(), server_default=text("CURRENT_TIMESTAMP(6)"))
    read_at: Mapped[datetime | None] = mapped_column(UTCTimestamp())


class OrderImage(Base):
    __tablename__ = "order_images"

    order_id: Mapped[UUID] = mapped_column(ForeignKey("orders.id"), primary_key=True)
    media_id: Mapped[UUID] = mapped_column(ForeignKey("media.id"), primary_key=True, index=True)


class ReviewReceipt(Base):
    __tablename__ = "review_receipts"

    trace_id: Mapped[str] = mapped_column(String(128, collation="utf8mb4_0900_bin"), primary_key=True)
    passed: Mapped[bool]
    received_at: Mapped[datetime] = mapped_column(UTCTimestamp(), server_default=text("CURRENT_TIMESTAMP(6)"))
