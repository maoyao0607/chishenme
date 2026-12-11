import json
from hashlib import sha256
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from fastapi import APIRouter, Header
from pydantic import BaseModel, Field, StringConstraints, field_validator
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.exc import IntegrityError

from .access import BusinessError, CurrentUser, Database, now, require_member
from .contracts import PageQuery
from .models import Dish, DishImage, DishVersion, Job, Media, Member

router = APIRouter(prefix="/api/v1/dishes")
CATEGORIES = ("荤菜", "素菜", "汤", "主食", "其他")


class DishInput(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
    category: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=24)]
    description: str = Field(default="", max_length=1000)
    tags: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=16)]] = Field(
        default_factory=list, max_length=10,
    )
    douyin_url: str | None = Field(default=None, max_length=1024)
    media_ids: list[UUID] = Field(default_factory=list, max_length=9)

    @field_validator("category")
    @classmethod
    def known_category(cls, value: str) -> str:
        if value not in CATEGORIES:
            raise ValueError("请选择有效分类")
        return value

    @field_validator("douyin_url")
    @classmethod
    def douyin_only(cls, value: str | None) -> str | None:
        if not value:
            return None
        value = value.strip()
        url = urlsplit(value)
        if (any(ch.isspace() or ord(ch) < 32 for ch in value) or chr(92) in value
                or url.scheme != "https" or url.username is not None
                or url.hostname not in {"douyin.com", "www.douyin.com", "v.douyin.com"}
                or url.port not in (None, 443)):
            raise ValueError("请输入有效的 HTTPS 抖音链接")
        return value

    @field_validator("media_ids")
    @classmethod
    def unique_images(cls, values: list[UUID]) -> list[UUID]:
        if len(values) != len(set(values)):
            raise ValueError("图片重复")
        return values


def visible_version(db: Database, dish: Dish, number: int | None) -> DishVersion | None:
    if number is None:
        return None
    return db.scalar(select(DishVersion).where(DishVersion.dish_id == dish.id,
                                               DishVersion.number == number))


def dish_view(dish: Dish, version: DishVersion, member: Member, images: list[UUID],
              *, missing_media: int = 0) -> dict:
    return {
        "id": dish.id, "name": version.name, "category": version.category,
        "description": version.description, "tags": version.tags, "douyin_url": version.douyin_url,
        "status": version.status, "review_reason": version.review_reason,
        "orderable": dish.published_number == version.number,
        "editable": dish.author_id == member.user_id, "media_ids": images,
        "missing_media": missing_media,
    }


def version_images(db: Database, version_id: UUID) -> tuple[list[UUID], int]:
    """Existing image ids (in position order) and how many referenced rows are gone."""
    rows = list(db.execute(
        select(DishImage.media_id, Media.id, Media.deleted_at)
        .select_from(DishImage).outerjoin(Media, Media.id == DishImage.media_id)
        .where(DishImage.version_id == version_id).order_by(DishImage.position)
    ))
    existing = [media_id for media_id, present, deleted in rows
                if present is not None and deleted is None]
    return existing, len(rows) - len(existing)


def media_ids(db: Database, version_id: UUID) -> list[UUID]:
    return version_images(db, version_id)[0]


def get_dish(db: Database, member: Member, dish_id: UUID, *, edit: bool = False) -> Dish:
    dish = db.get(Dish, dish_id)
    if dish is None or dish.family_id != member.family_id or dish.deleted_at is not None:
        raise BusinessError(404, "DISH_NOT_FOUND", "菜品不可查看")
    if edit and dish.author_id != member.user_id:
        raise BusinessError(403, "DISH_FORBIDDEN", "只有创建者可以修改菜品")
    return dish


@router.get("")
def list_dishes(db: Database, user_id: CurrentUser, pagination: PageQuery,
                category: str | None = None, search: str | None = None):
    member = require_member(db, user_id)
    versions = select(Dish, DishVersion).join(DishVersion, and_(
        DishVersion.dish_id == Dish.id, or_(
            DishVersion.number == Dish.published_number,
            and_(Dish.published_number.is_(None), Dish.author_id == user_id,
                 DishVersion.number == Dish.latest_number),
        ),
    )).where(Dish.family_id == member.family_id, Dish.deleted_at.is_(None))
    if category == "其他":
        versions = versions.where(DishVersion.category.notin_(CATEGORIES[:4]))
    elif category:
        versions = versions.where(DishVersion.category == category)
    if search:
        versions = versions.where(DishVersion.name.icontains(search, autoescape=True))
    total = db.scalar(select(func.count()).select_from(versions.subquery()))
    rows = db.execute(versions.order_by(Dish.created_at.desc(), Dish.id)
                      .offset(pagination.offset).limit(pagination.page_size)).all()
    images_by_version: dict[UUID, list[UUID]] = {}
    for version_id, media_id in db.execute(select(DishImage.version_id, DishImage.media_id)
                                          .where(DishImage.version_id.in_([v.id for _, v in rows]))
                                          .order_by(DishImage.position)):
        images_by_version.setdefault(version_id, []).append(media_id)
    return {"items": [dish_view(dish, version, member, images_by_version.get(version.id, []))
                      for dish, version in rows], "page": pagination.page,
            "page_size": pagination.page_size, "total": total}


@router.get("/{dish_id}")
def detail(dish_id: UUID, db: Database, user_id: CurrentUser, draft: bool = False):
    member = require_member(db, user_id)
    dish = get_dish(db, member, dish_id, edit=draft)
    number = dish.published_number
    if dish.author_id == user_id and (draft or number is None):
        number = dish.latest_number
    version = visible_version(db, dish, number)
    if not version:
        raise BusinessError(404, "DISH_NOT_FOUND", "菜品不可查看")
    existing, missing = version_images(db, version.id)
    return dish_view(dish, version, member, existing, missing_media=missing)


def add_version(db: Database, member: Member, dish: Dish, body: DishInput) -> dict:
    accepted = set()
    if body.media_ids:
        from_dish = select(DishImage.media_id).join(DishVersion).where(DishVersion.dish_id == dish.id)
        accepted = set(db.scalars(select(Media.id).where(
            Media.id.in_(body.media_ids), Media.family_id == dish.family_id,
            Media.deleted_at.is_(None), or_(Media.uploader_id == member.id, Media.id.in_(from_dish)),
        )))
    if accepted != set(body.media_ids):
        raise BusinessError(404, "MEDIA_NOT_FOUND", "选中的图片已不可用")
    if accepted:
        db.execute(update(Media).where(Media.id.in_(accepted)).values(orphaned_at=None))
    # Give any still-pending older submission a terminal state: the new one
    # replaces it, so it must never be publishable and its review job must stop.
    superseded = list(db.scalars(select(DishVersion.id).where(
        DishVersion.dish_id == dish.id, DishVersion.status == "pending")))
    if superseded:
        db.execute(update(DishVersion).where(DishVersion.id.in_(superseded)).values(
            status="superseded", review_reason="已被新的提交替代"))
        db.execute(update(Job).where(
            Job.kind == "dish_review", Job.target_id.in_(superseded),
            Job.state.in_(("pending", "running")),
        ).values(state="skipped", error_code="superseded"))
    version = DishVersion(id=uuid4(), dish_id=dish.id, number=dish.latest_number,
                          status="pending", **body.model_dump(exclude={"media_ids"}))
    db.add(version)
    db.flush()
    for position, media_id in enumerate(body.media_ids):
        db.add(DishImage(version_id=version.id, media_id=media_id, position=position, status="pending"))
    db.add(Job(kind="dish_review", target_id=version.id))
    db.commit()
    return dish_view(dish, version, member, body.media_ids)


def current_dish_view(db: Database, member: Member, dish: Dish, digest: str) -> dict:
    if dish.request_digest != digest:
        raise BusinessError(409, "IDEMPOTENCY_CONFLICT", "这次提交与原菜品内容不同")
    version = visible_version(db, dish, dish.latest_number)
    if version is None:
        raise BusinessError(409, "DISH_UNAVAILABLE", "菜品暂不可查看")
    existing, missing = version_images(db, version.id)
    return dish_view(dish, version, member, existing, missing_media=missing)


@router.post("", status_code=201)
def create_dish(body: DishInput, db: Database, user_id: CurrentUser,
                idempotency_key: Annotated[str | None, Header(max_length=100)] = None):
    member = require_member(db, user_id, lock=True)
    digest = sha256(json.dumps(body.model_dump(mode="json"), sort_keys=True).encode()).hexdigest()
    if idempotency_key:
        previous = db.scalar(select(Dish).where(
            Dish.author_id == user_id, Dish.create_key == idempotency_key,
            Dish.deleted_at.is_(None)))
        if previous:
            return current_dish_view(db, member, previous, digest)
    dish = Dish(id=uuid4(), family_id=member.family_id, author_id=user_id, latest_number=1,
                create_key=idempotency_key, request_digest=digest if idempotency_key else None)
    try:
        db.add(dish)
        db.flush()
        return add_version(db, member, dish, body)
    except IntegrityError:
        # Two identical submissions raced; the loser returns the winner's dish.
        db.rollback()
        if idempotency_key:
            previous = db.scalar(select(Dish).where(
                Dish.author_id == user_id, Dish.create_key == idempotency_key,
                Dish.deleted_at.is_(None)))
            if previous:
                return current_dish_view(db, member, previous, digest)
        raise


@router.put("/{dish_id}")
@router.patch("/{dish_id}", include_in_schema=False)
def update_dish(dish_id: UUID, body: DishInput, db: Database, user_id: CurrentUser):
    member = require_member(db, user_id, lock=True)
    dish = get_dish(db, member, dish_id, edit=True)
    dish.latest_number += 1
    return add_version(db, member, dish, body)


@router.delete("/{dish_id}")
def delete_dish(dish_id: UUID, db: Database, user_id: CurrentUser):
    member = require_member(db, user_id, lock=True)
    dish = get_dish(db, member, dish_id, edit=True)
    dish.deleted_at = now()
    db.commit()
    return {"deleted": True}
