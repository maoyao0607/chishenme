import logging
from datetime import timedelta
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from .access import now
from .config import Settings
from .media import MediaStore
from .models import Dish, DishImage, DishVersion, Family, Job, Media, Member, Order, ReviewReceipt, User
from .wechat import WeChat, WeChatError

logger = logging.getLogger(__name__)
LEASE = timedelta(minutes=10)
MAX_ATTEMPTS = 3
REVIEW_TIMEOUT = timedelta(hours=24)
RECEIPT_RETENTION = timedelta(days=7)


def expire_version(db: Session, version_id: UUID, reason: str) -> None:
    """Give a pending version a terminal state so it cannot wait forever."""
    version = db.get(DishVersion, version_id)
    if version is None or version.status != "pending":
        return
    version.status = "expired"
    version.review_reason = reason
    db.execute(update(DishImage).where(
        DishImage.version_id == version.id, DishImage.status == "pending",
    ).values(status="rejected"))
    db.execute(update(Job).where(
        Job.kind == "dish_review", Job.target_id == version.id,
        Job.state.in_(("pending", "running")),
    ).values(state="expired", error_code="review_timeout"))


def expire_stale_reviews(db: Session, *, timeout: timedelta = REVIEW_TIMEOUT) -> int:
    """Expire review versions that have waited longer than the allowed window."""
    cutoff = now() - timeout
    version_ids = list(db.scalars(select(DishVersion.id).join(
        Dish, Dish.id == DishVersion.dish_id).where(
        DishVersion.status == "pending", DishVersion.number == Dish.latest_number,
        Dish.deleted_at.is_(None), DishVersion.created_at < cutoff,
    )))
    for version_id in version_ids:
        expire_version(db, version_id, "review_timeout")
    db.commit()
    return len(version_ids)


def purge_stale_receipts(db: Session, *, retention: timedelta = RECEIPT_RETENTION) -> int:
    """Drop image receipts that never matched a submission before they expire."""
    known_trace = select(DishImage.trace_id).where(
        DishImage.trace_id == ReviewReceipt.trace_id).exists()
    result = db.execute(delete(ReviewReceipt).where(
        ReviewReceipt.received_at < now() - retention, ~known_trace,
    ))
    db.commit()
    return result.rowcount or 0


def claim(db: Session) -> UUID | None:
    timestamp = now()
    db.execute(update(Job).where(Job.state == "running", Job.claimed_at < timestamp - LEASE)
               .values(state="unknown", error_code="worker_interrupted"))
    # A worker that dies mid-review leaves the job running; once its lease is
    # gone the version must get a terminal state too, otherwise it stays
    # "pending" forever and its images are never released.
    db.execute(update(DishVersion).where(
        DishVersion.status == "pending",
        DishVersion.id.in_(select(Job.target_id).where(
            Job.kind == "dish_review", Job.error_code == "worker_interrupted")),
    ).values(status="expired", review_reason="review_interrupted"))
    db.execute(update(DishImage).where(
        DishImage.status == "pending",
        DishImage.version_id.in_(select(DishVersion.id).where(
            DishVersion.status == "expired",
            DishVersion.review_reason == "review_interrupted")),
    ).values(status="rejected"))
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
    if version is None or dish is None:
        job.state = "skipped"
        job.error_code = "version_missing"
        return
    family = db.get(Family, dish.family_id)
    if family is None or family.dissolved_at:
        job.state = "skipped"
        return
    if version.status != "pending" or dish.deleted_at is not None or dish.latest_number != version.number:
        job.state = "skipped"
        job.error_code = "superseded"
        return
    author = db.get(User, dish.author_id)
    images = list(db.scalars(select(DishImage).where(DishImage.version_id == version.id)
                             .order_by(DishImage.position)))
    image_states = [(image.media_id, image.status, image.trace_id) for image in images]
    media_usable = {}
    for media_id, _, _ in image_states:
        media = db.get(Media, media_id)
        media_usable[media_id] = media is not None and media.deleted_at is None
    content = [version.name, version.category, version.description, version.douyin_url, *version.tags]
    fields = [field for field in content if field]
    version_id, dish_id = version.id, dish.id
    author_openid = author.openid
    # Finish the read transaction before the (potentially slow) WeChat calls so
    # no database lock is held across the network and other family activity can
    # proceed while a review is in flight.
    db.commit()

    text_rejected = any(wechat.check_text(author_openid, field) != "pass" for field in fields)
    image_results: list[tuple[UUID, str, str | None]] = []
    if not text_rejected:
        for media_id, status, trace_id in image_states:
            if status != "pending" or trace_id:
                continue
            if not media_usable.get(media_id):
                image_results.append((media_id, "reject", None))
                continue
            if settings.app_env == "local":
                trace = wechat.submit_image(author_openid, "https://example.test/local.jpg")
                image_results.append((media_id, "pass", trace))
            else:
                trace = wechat.submit_image(author_openid, store.signed_url(media_id, "", 3600))
                image_results.append((media_id, "submit", trace))

    # Re-read under fresh state: a concurrent edit may have superseded us while
    # the review was running. Only the still-latest pending version may change.
    version = db.get(DishVersion, version_id, populate_existing=True)
    dish = db.get(Dish, dish_id, populate_existing=True)
    if (version is None or dish is None or version.status != "pending"
            or dish.deleted_at is not None or dish.latest_number != version.number):
        job.state = "skipped"
        job.error_code = "superseded"
        return
    if text_rejected:
        version.status = "rejected"
        version.review_reason = "文字内容未通过审核"
        db.execute(update(DishImage).where(
            DishImage.version_id == version.id, DishImage.status == "pending",
        ).values(status="rejected"))
        job.state = "done"
        return
    for media_id, action, trace in image_results:
        image = db.get(DishImage, (version.id, media_id), populate_existing=True)
        if image is None or image.status != "pending":
            continue
        if action == "reject":
            image.status = "rejected"
        elif action == "pass":
            image.trace_id = trace
            image.status = "passed"
        else:
            image.trace_id = trace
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
    # A late callback may only act on a version that is still pending and still
    # the latest submission; an expired, rejected or superseded version ignores it.
    if image.status != "pending" or version.status != "pending" or dish.latest_number != version.number:
        return
    image.status = "passed" if passed else "rejected"
    if not passed:
        version.review_reason = "图片未通过审核"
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
    order = db.scalar(select(Order).where(Order.id == job.target_id).with_for_update())
    if order is None:
        job.state = "skipped"
        return
    family = db.get(Family, order.family_id)
    sender = db.get(Member, order.sender_id)
    receiver = db.get(Member, order.receiver_id)
    template = settings.wechat_subscription_template_id
    names_field = settings.wechat_subscription_dishes_field
    sender_field = settings.wechat_subscription_sender_field
    if (family is None or family.dissolved_at or order.state != "sent"
            or sender is None or receiver is None or sender.left_at or receiver.left_at):
        job.state = "skipped"
        job.error_code = "order_no_longer_pending"
        return
    if not template or not names_field or not sender_field:
        job.state = "skipped"
        job.error_code = "template_unconfigured"
        return
    initiator = db.get(User, sender.user_id)
    recipient = db.get(User, receiver.user_id)
    if initiator is None or recipient is None:
        job.state = "skipped"
        job.error_code = "participant_missing"
        return
    dishes = "、".join(item["name"] for item in order.items)
    data = {names_field: {"value": dishes[:20]},
            sender_field: {"value": (initiator.nickname or "家庭成员")[:20]}}
    page = f"pages/index/index?order={order.id}"
    recipient_openid = recipient.openid
    # Release the order lock before calling WeChat. Once this transaction is
    # committed the job is "in flight": if the process dies here the job stays
    # running, a later claim() marks it unknown and it is never retried, so an
    # unknown send result cannot double-send.
    db.commit()
    wechat.send_subscription(recipient_openid, template, data, page=page)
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
                if version is not None and version.status == "pending":
                    version.status = "rejected"
                    version.review_reason = "审核服务暂时不可用"
    db.commit()
    logger.info("Worker job=%s kind=%s state=%s error=%s",
                job.id, job.kind, job.state, job.error_code)
    return True
