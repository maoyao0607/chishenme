import argparse
import json
import logging
from datetime import timedelta
from uuid import UUID

from sqlalchemy import and_, delete, exists, or_, select, update
from sqlalchemy.orm import Session

from .access import now
from .config import Settings
from .db import make_engine
from .media import MediaStore
from .models import (
    Dish, DishImage, DishVersion, Family, Invite, Media, Member, Notification, Order,
    OrderEvent, OrderImage,
)

logger = logging.getLogger(__name__)
DISSOLVED_DAYS = 30
ORPHAN_DAYS = 7


def media_protected():
    protected_order = exists(select(OrderImage.media_id).join(Order).where(
        OrderImage.media_id == Media.id,
    ))
    protected_dish = exists(select(DishImage.media_id).join(DishVersion).join(Dish).where(
        DishImage.media_id == Media.id, Dish.deleted_at.is_(None),
        or_(
            DishVersion.number == Dish.published_number,
            and_(DishVersion.number == Dish.latest_number, DishVersion.status == "pending"),
        ),
    ))
    return or_(protected_order, protected_dish)


def media_candidates(db: Session, *, orphan_days: int = ORPHAN_DAYS,
                     dissolved_days: int = DISSOLVED_DAYS, family_id: UUID | None = None):
    timestamp = now()
    rows = select(Media.id, Media.family_id).join(Family).where(
        Media.deleted_at.is_(None),
        or_(Family.dissolved_at <= timestamp - timedelta(days=dissolved_days),
            and_(Media.orphaned_at <= timestamp - timedelta(days=orphan_days), ~media_protected())),
    ).order_by(Media.created_at, Media.id)
    if family_id is not None:
        rows = rows.where(Media.family_id == family_id)
    return db.execute(rows)


def remove_history(db: Session, family_id: UUID) -> None:
    orders = select(Order.id).where(Order.family_id == family_id)
    dishes = select(Dish.id).where(Dish.family_id == family_id)
    versions = select(DishVersion.id).where(DishVersion.dish_id.in_(dishes))
    for model, scope in (
        (Notification, Notification.order_id.in_(orders)),
        (OrderEvent, OrderEvent.order_id.in_(orders)),
        (OrderImage, OrderImage.order_id.in_(orders)),
        (Order, Order.family_id == family_id),
        (DishImage, DishImage.version_id.in_(versions)),
        (DishVersion, DishVersion.dish_id.in_(dishes)),
        (Dish, Dish.family_id == family_id),
        (Media, Media.family_id == family_id),
        (Invite, Invite.family_id == family_id),
        (Member, Member.family_id == family_id),
        (Family, Family.id == family_id),
    ):
        db.execute(delete(model).where(scope))


def retention_cycle(db: Session, store: MediaStore, *, delete_enabled: bool) -> None:
    timestamp = now()
    families = list(db.scalars(select(Family.id).where(or_(
        Family.dissolved_at <= timestamp - timedelta(days=DISSOLVED_DAYS),
        Family.id.in_(select(Media.family_id).where(Media.purged_at.is_(None))),
    ))))
    db.rollback()
    for family_id in families:
        family = db.scalar(select(Family).where(Family.id == family_id)
                           .with_for_update(skip_locked=True))
        if family is None:
            db.rollback()
            continue
        scope = (Media.family_id == family_id, Media.deleted_at.is_(None))
        db.execute(update(Media).where(*scope, Media.orphaned_at.is_not(None), media_protected())
                   .values(orphaned_at=None))
        db.execute(update(Media).where(*scope, Media.orphaned_at.is_(None), ~media_protected())
                   .values(orphaned_at=timestamp))
        if delete_enabled:
            for resource_id, _ in media_candidates(db, family_id=family_id).all():
                db.get(Media, resource_id).deleted_at = timestamp
        db.commit()
        if delete_enabled:
            purge_family_media(db, store, family_id, timestamp)


def purge_family_media(db: Session, store: MediaStore, family_id: UUID, timestamp) -> None:
    family = db.scalar(select(Family).where(Family.id == family_id)
                       .with_for_update(skip_locked=True))
    if family is None:
        db.rollback()
        return
    pending = db.scalars(select(Media).where(
        Media.family_id == family_id, Media.deleted_at.is_not(None), Media.purged_at.is_(None),
    )).all()
    try:
        for media in pending:
            store.delete(media.id)
            media.purged_at = timestamp
    except Exception as exc:
        logger.warning("Retention paused for family=%s type=%s", family_id, type(exc).__name__)
        db.commit()
        return
    if family.dissolved_at and family.dissolved_at <= timestamp - timedelta(days=DISSOLVED_DAYS):
        remove_history(db, family_id)
        logger.info("Expired family history removed family=%s", family_id)
    db.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description="输出图片回收候选清单")
    parser.add_argument("--orphan-days", type=int, default=ORPHAN_DAYS)
    parser.add_argument("--dissolved-days", type=int, default=DISSOLVED_DAYS)
    args = parser.parse_args()
    if args.orphan_days < 1 or args.dissolved_days < 1:
        parser.error("保留期限须为正整数天")
    engine = make_engine(Settings())
    try:
        with Session(engine) as db:
            for resource_id, family_id in media_candidates(
                db, orphan_days=args.orphan_days, dissolved_days=args.dissolved_days,
            ):
                print(json.dumps({"resource_id": str(resource_id), "family_id": str(family_id)}))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
