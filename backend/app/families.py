import base64
from datetime import timedelta
from secrets import randbelow, token_hex, token_urlsafe
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Request
from pydantic import BaseModel, StringConstraints
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.exc import IntegrityError

from .access import (
    BusinessError, CurrentUser, Database, active_member, lock_family, now,
    require_member, token_digest,
)
from .db import is_duplicate_key
from .models import Family, Invite, InviteRate, Member, SessionToken, User
from .orders import cancel_member_orders

router = APIRouter(prefix="/api/v1")
FAMILY_CAPACITY = 5


class LoginInput(BaseModel):
    code: Annotated[str, StringConstraints(min_length=1, max_length=256)]


class FamilyInput(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]


class InviteInput(BaseModel):
    invite: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^(\d{6}|[a-f0-9]{24})$")]


def member_name(user: User) -> str:
    return user.nickname or f"家庭成员 {user.id.hex[:6]}"


def family_summary(family: Family, member: Member) -> dict:
    return {"id": family.id, "name": family.name, "member_id": member.id}


def member_count(db: Database, family: Family) -> int:
    return db.scalar(select(func.count()).select_from(Member).where(
        Member.family_id == family.id, Member.left_at.is_(None),
    ))


def commit_membership(db: Database) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if is_duplicate_key(exc) and "uq_member_active_user" in str(exc.orig.args[1]):
            raise BusinessError(409, "ALREADY_IN_FAMILY", "请先退出当前家庭") from None
        raise


def limit_invite_attempts(db: Database, user_id) -> None:
    db.execute(insert(InviteRate).values(
        user_id=user_id, window_started_at=now(), attempts=0,
    ).on_duplicate_key_update(user_id=InviteRate.user_id))
    rate = db.get(InviteRate, user_id, with_for_update=True)
    timestamp = now()
    if rate.window_started_at <= timestamp - timedelta(minutes=1):
        rate.window_started_at = timestamp
        rate.attempts = 0
    if rate.attempts >= 12:
        db.rollback()
        raise BusinessError(429, "INVITE_RATE_LIMIT", "操作太频繁，请稍后再试")
    rate.attempts += 1
    db.commit()


def find_invite(db: Database, value: str) -> Invite:
    invite = db.scalar(select(Invite).where(or_(Invite.token == value, Invite.code == value))
                       .execution_options(populate_existing=True))
    if not invite:
        raise BusinessError(404, "INVITE_INVALID", "邀请无效，请家人重新发邀请")
    return invite


def check_invite(db: Database, invite: Invite) -> None:
    creator = db.get(Member, invite.creator_id, populate_existing=True)
    if (invite.revoked_at is not None or invite.expires_at <= now()
            or invite.used_count >= invite.max_uses or creator is None or creator.left_at is not None):
        raise BusinessError(409, "INVITE_UNAVAILABLE", "邀请已失效，请家人重新发邀请")


@router.post("/auth/login")
def login(body: LoginInput, request: Request, db: Database):
    identity = request.app.state.wechat.exchange_code(body.code)
    db.execute(insert(User).values(
        id=uuid4(), openid=identity.openid, unionid=identity.unionid,
        nickname={"mock-alice": "测试成员 A", "mock-bob": "测试成员 B"}.get(body.code)
        if request.app.state.settings.app_env == "local" else None,
    ).on_duplicate_key_update(id=User.id))
    user_id = db.scalar(select(User.id).where(User.openid == identity.openid))
    token = token_urlsafe(32)
    db.add(SessionToken(digest=token_digest(token), user_id=user_id, expires_at=now() + timedelta(days=7)))
    db.commit()
    return {"token": token}


@router.get("/me")
def me(db: Database, user_id: CurrentUser):
    user = db.get(User, user_id)
    member = active_member(db, user_id)
    family = db.get(Family, member.family_id) if member else None
    return {"id": user_id, "nickname": member_name(user),
            "family": family_summary(family, member) if family else None}


@router.post("/families", status_code=201)
def create_family(body: FamilyInput, db: Database, user_id: CurrentUser):
    if active_member(db, user_id):
        raise BusinessError(409, "ALREADY_IN_FAMILY", "请先退出当前家庭")
    family = Family(id=uuid4(), name=body.name)
    db.add(family)
    db.flush()
    member = Member(id=uuid4(), family_id=family.id, user_id=user_id)
    db.add(member)
    commit_membership(db)
    return family_summary(family, member)


@router.get("/families/current/members")
def members(db: Database, user_id: CurrentUser):
    member = require_member(db, user_id)
    rows = db.execute(select(Member, User).join(User, User.id == Member.user_id).where(
        Member.family_id == member.family_id, Member.left_at.is_(None),
    ).order_by(Member.joined_at, Member.id))
    return {"items": [
        {"id": row.id, "nickname": member_name(user), "self": row.id == member.id}
        for row, user in rows
    ]}


@router.post("/families/current/invites", status_code=201)
def create_invite(db: Database, user_id: CurrentUser):
    member = require_member(db, user_id, lock=True)
    family = db.get(Family, member.family_id)
    remaining = FAMILY_CAPACITY - member_count(db, family)
    if remaining <= 0:
        raise BusinessError(409, "FAMILY_FULL", "家庭已满，腾出席位后可邀请")
    expires_at = now() + timedelta(days=7)
    for _ in range(12):
        token, code = token_hex(12), f"{randbelow(1000000):06d}"
        try:
            with db.begin_nested():
                db.execute(insert(Invite).values(
                    token=token, code=code, family_id=family.id, creator_id=member.id,
                    expires_at=expires_at, max_uses=remaining, used_count=0,
                ))
        except IntegrityError as exc:
            if not is_duplicate_key(exc):
                raise
            continue
        db.commit()
        return {"invite": token, "code": code, "expires_at": expires_at,
                "max_uses": remaining}
    raise BusinessError(503, "INVITE_UNAVAILABLE", "暂时无法创建邀请")


@router.get("/families/current/invites/{token}/code")
def invite_code(token: str, request: Request, db: Database, user_id: CurrentUser):
    member = require_member(db, user_id)
    invite = db.get(Invite, token)
    if not invite or invite.creator_id != member.id:
        raise BusinessError(404, "INVITE_INVALID", "邀请无效")
    check_invite(db, invite)
    code = request.app.state.wechat.get_unlimited_code(
        f"invite_{invite.token}", page="pages/index/index",
    )
    return {"content": base64.b64encode(code.content).decode(), "media_type": code.media_type}


def preview_view(db: Database, family: Family, invite: Invite, status: str) -> dict:
    creator = db.get(Member, invite.creator_id)
    creator_user = db.get(User, creator.user_id) if creator else None
    count = member_count(db, family)
    remaining_uses = max(0, min(FAMILY_CAPACITY - count, invite.max_uses - invite.used_count))
    return {
        "name": family.name, "status": status,
        "inviter_name": member_name(creator_user) if creator_user else "",
        "member_count": count, "capacity": FAMILY_CAPACITY,
        "remaining_slots": max(0, FAMILY_CAPACITY - count),
        "remaining_uses": remaining_uses,
        "expires_in_seconds": max(0, int((invite.expires_at - now()).total_seconds())),
    }


@router.post("/invites/preview")
def preview(body: InviteInput, db: Database, user_id: CurrentUser):
    limit_invite_attempts(db, user_id)
    invite = find_invite(db, body.invite)
    family = db.get(Family, invite.family_id)
    member = active_member(db, user_id)
    if member and member.family_id == family.id:
        return preview_view(db, family, invite, "joined")
    if family.dissolved_at is not None:
        raise BusinessError(404, "FAMILY_UNAVAILABLE", "家庭已不可访问")
    check_invite(db, invite)
    status = "full" if member_count(db, family) >= FAMILY_CAPACITY else "available"
    return preview_view(db, family, invite, status)


@router.post("/families/join")
def join(body: InviteInput, db: Database, user_id: CurrentUser):
    limit_invite_attempts(db, user_id)
    invite = find_invite(db, body.invite)
    family = lock_family(db, invite.family_id)
    member = active_member(db, user_id)
    if member:
        if member.family_id == family.id:
            return family_summary(family, member)
        raise BusinessError(409, "ALREADY_IN_FAMILY", "请先退出当前家庭")
    invite = find_invite(db, invite.token)
    check_invite(db, invite)
    if member_count(db, family) >= FAMILY_CAPACITY:
        raise BusinessError(409, "FAMILY_FULL", "家庭已满，腾出席位后可重试仍有效的邀请")
    member = Member(id=uuid4(), family_id=family.id, user_id=user_id)
    db.add(member)
    invite.used_count += 1
    commit_membership(db)
    return family_summary(family, member)


@router.post("/families/current/leave")
def leave(db: Database, user_id: CurrentUser):
    member = require_member(db, user_id, lock=True)
    family = db.get(Family, member.family_id)
    timestamp = now()
    cancel_member_orders(db, member)
    member.left_at = timestamp
    last = member_count(db, family) == 0
    if last:
        family.dissolved_at = timestamp
    scope = Invite.family_id == family.id if last else Invite.creator_id == member.id
    db.execute(update(Invite).where(and_(scope, Invite.revoked_at.is_(None)))
               .values(revoked_at=timestamp))
    db.commit()
    return {"dissolved": last}
