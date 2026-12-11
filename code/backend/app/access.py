from datetime import UTC, datetime
from hashlib import sha256
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Family, Member, SessionToken


class BusinessError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def database(request: Request):
    with Session(request.app.state.engine, expire_on_commit=False) as session:
        yield session


Database = Annotated[Session, Depends(database)]


def now() -> datetime:
    return datetime.now(UTC)


def token_digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def authenticated_user(
    db: Database, authorization: Annotated[str, Header()] = ""
) -> UUID:
    token = authorization.removeprefix("Bearer ")
    if authorization.startswith("Bearer ") and 32 <= len(token) <= 128:
        session = db.get(SessionToken, token_digest(token))
        if session and session.expires_at > now():
            return session.user_id
    raise BusinessError(401, "SESSION_EXPIRED", "请重新登录")


CurrentUser = Annotated[UUID, Depends(authenticated_user)]


def active_member(db: Session, user_id: UUID) -> Member | None:
    return db.scalar(select(Member).where(Member.active_user_id == user_id))


def lock_family(db: Session, family_id: UUID) -> Family:
    family = db.get(Family, family_id, with_for_update=True, populate_existing=True)
    if not family or family.dissolved_at is not None:
        raise BusinessError(404, "FAMILY_UNAVAILABLE", "家庭已不可访问")
    return family


def require_member(db: Session, user_id: UUID, *, lock: bool = False) -> Member:
    member = active_member(db, user_id)
    if member and lock:
        family_id, member_id = member.family_id, member.id
        lock_family(db, family_id)
        member = active_member(db, user_id)
        if member and member.id != member_id:
            member = None
    if not member:
        raise BusinessError(403, "FAMILY_REQUIRED", "请先加入家庭")
    return member
