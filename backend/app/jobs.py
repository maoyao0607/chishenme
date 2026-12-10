import logging
from datetime import timedelta
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .access import now
from .config import Settings
from .media import MediaStore
from .models import Dish, DishImage, DishVersion, Family, Job, Media, Member, Order, ReviewReceipt, User
from .wechat import WeChat, WeChatError

logger = logging.getLogger(__name__)
LEASE = timedelta(minutes=10)
MAX_ATTEMPTS = 3


def claim(db: Session) -> UUID | None:
    timestamp = now()
    db.execute(update(Job).where(Job.state == "running", Job.claimed_at < timestamp - LEASE)
               .values(state="unknown", error_code="worker_interrupted"))
    job = db.scalar(select(Job).where(Job.state == "pending", Job.available_at <= timestamp)
                    .order_by(Job.available_at, Job.id).limit(1).with_for_update(skip_locked=True))
    if job:
        job.state = "running"
        job.attempts += 1
        job.claimed_at = timestamp
    job_id = job.id if job else None
    db.commit()
    return job_id


def finish_review(db: Session, dish: Dish, version: DishVersion) -> None:
    if version.status != "pending" or dish.deleted_at is not None or dish.latest_number != version.number:
        return
    states = set(db.scalars(select(DishImage.status).where(DishImage.version_id == version.id)))
    if "rejected" in states:
        version.status = "rejected"
    elif "pending" not in states:
        version.status = "published"
        dish.published_number = version.number


def review(db: Session, job: Job, settings: Settings, wechat: WeChat, store: MediaStore):
    version = db.get(DishVersion, job.target_id)
    dish = db.get(Dish, version.dish_id) if version else None
    family = db.get(Family, dish.family_id, with_for_update=True) if dish else None
    if family is None or family.dissolved_at:
        job.state = "skipped"
        return
    db.refresh(dish)
    if dish.deleted_at or dish.latest_number != version.number:
        job.state = "skipped"
        return
    author = db.get(User, dish.author_id)
    images = list(db.scalars(select(DishImage).where(DishImage.version_id == version.id)))
    content = [version.name, version.category, version.description, version.douyin_url, *version.tags]
    if any(wechat.check_text(author.openid, field) != "pass" for field in content if field):
        version.status = "rejected"
        job.state = "done"
        return
    for image in images:
        if image.status != "pending" or image.trace_id:
            continue
        media = db.get(Media, image.media_id)
        if not media or media.deleted_at:
            image.status = "rejected"
            continue
        if settings.app_env == "local":
            image.trace_id = wechat.submit_image(author.openid, "https://example.test/local.jpg")
            image.status = "passed"
        else:
            image.trace_id = wechat.submit_image(author.openid, store.signed_url(media.id, "", 3600))
    finish_review(db, dish, version)
    job.state = "done"


def receive_review(db: Session, trace_id: str, passed: bool) -> None:
    refs = db.execute(select(DishImage, DishVersion, Dish).select_from(DishImage)
                      .join(DishVersion, DishVersion.id == DishImage.version_id)
                      .join(Dish, Dish.id == DishVersion.dish_id)
                      .where(DishImage.trace_id == trace_id)).one_or_none()
    if not refs:
        return
    image, version, dish = refs
    family = db.get(Family, dish.family_id, with_for_update=True)
    if family is None or family.dissolved_at:
        return
    db.refresh(image)
    db.refresh(version)
    db.refresh(dish)
    if image.status != "pending" or version.status != "pending":
        return
    image.status = "passed" if passed else "rejected"
    finish_review(db, dish, version)


def process_receipt(db: Session) -> bool:
    known_trace = select(DishImage.trace_id).where(DishImage.trace_id == ReviewReceipt.trace_id).exists()
    receipt = db.scalar(select(ReviewReceipt).where(known_trace)
                        .order_by(ReviewReceipt.received_at).limit(1)
                        .with_for_update(skip_locked=True))
    if receipt is None:
        return False
    receive_review(db, receipt.trace_id, receipt.passed)
    db.delete(receipt)
    db.commit()
    return True


def send_subscription(db: Session, job: Job, settings: Settings, wechat: WeChat):
    order = db.get(Order, job.target_id)
    if not order:
        job.state = "skipped"
        return
    family = db.get(Family, order.family_id, with_for_update=True)
    if family is None or family.dissolved_at:
        job.state = "skipped"
        return
    db.refresh(order)
    sender = db.get(Member, order.sender_id)
    receiver = db.get(Member, order.receiver_id)
    template = settings.wechat_subscription_template_id
    names_field = settings.wechat_subscription_dishes_field
    sender_field = settings.wechat_subscription_sender_field
    if order.state != "sent" or sender.left_at or receiver.left_at:
        job.state = "skipped"
        job.error_code = "order_no_longer_pending"
        return
    if not template or not names_field or not sender_field:
        job.state = "skipped"
        job.error_code = "template_unconfigured"
        return
    initiator = db.get(User, sender.user_id)
    recipient = db.get(User, receiver.user_id)
    dishes = "、".join(item["name"] for item in order.items)
    data = {names_field: {"value": dishes[:20]},
            sender_field: {"value": (initiator.nickname or "家庭成员")[:20]}}
    wechat.send_subscription(recipient.openid, template, data,
                             page=f"pages/index/index?order={order.id}")
    job.state = "accepted"


def process_one(db: Session, settings: Settings, wechat: WeChat, store: MediaStore) -> bool:
    if process_receipt(db):
        return True
    job_id = claim(db)
    if job_id is None:
        return False
    job = db.get(Job, job_id, with_for_update=True)
    if job.state != "running":
        return True
    try:
        if job.kind == "dish_review":
            review(db, job, settings, wechat, store)
        elif job.kind == "order_subscription":
            send_subscription(db, job, settings, wechat)
        else:
            job.state = "failed"
            job.error_code = "unsupported_kind"
    except WeChatError as exc:
        code = exc.upstream_code
        job.error_code = str(code) if code is not None else "unknown_result"
        if code == -1 and job.attempts < MAX_ATTEMPTS:
            job.state = "pending"
            job.available_at = now() + timedelta(seconds=30 * job.attempts)
        else:
            job.state = "unknown" if code is None else "failed"
            if job.kind == "dish_review":
                version = db.get(DishVersion, job.target_id)
                version.status = "rejected"
    db.commit()
    logger.info("Worker job=%s kind=%s state=%s error=%s",
                job.id, job.kind, job.state, job.error_code)
    return True
