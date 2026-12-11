import json
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Header
from pydantic import BaseModel, Field
from sqlalchemy import case, func, or_, select, update

from .access import BusinessError, CurrentUser, Database, now, require_member
from .contracts import PageQuery
from .models import Dish, Job, Member, Notification, Order, OrderEvent, OrderImage, User
from .recipes import get_dish, media_ids, visible_version

router = APIRouter(prefix="/api/v1")
OrderState = Literal["sent", "accepted", "rejected", "cancelled"]


class ItemInput(BaseModel):
    dish_id: UUID
    quantity: int = Field(strict=True, gt=0)
    note: str = Field(default="", max_length=200)


class OrderInput(BaseModel):
    receiver_id: UUID
    title: str = Field(default="", max_length=40)
    items: list[ItemInput] = Field(min_length=1, max_length=100)
    note: str = Field(default="", max_length=500)


class RespondInput(BaseModel):
    action: Literal["accept", "reject"]
    note: str = Field(default="", max_length=500)


def order_view(order: Order, member: Member) -> dict:
    return {"id": order.id, "sender_id": order.sender_id, "receiver_id": order.receiver_id,
            "title": order.title,
            "state": order.state, "note": order.note, "items": order.items,
            "created_at": order.created_at, "viewed_at": order.viewed_at,
            "role": "initiated" if order.sender_id == member.id else "received"}


def record_event(db: Database, order: Order, actor: Member, kind: str, note: str = ""):
    recipient = order.receiver_id if order.sender_id == actor.id else order.sender_id
    db.add(OrderEvent(order_id=order.id, actor_id=actor.id, kind=kind, note=note))
    db.add(Notification(order_id=order.id, member_id=recipient, kind=kind))


def cancel_member_orders(db: Database, member: Member):
    pending = db.scalars(select(Order).where(
        Order.family_id == member.family_id, Order.state == "sent",
        or_(Order.sender_id == member.id, Order.receiver_id == member.id),
    ))
    for order in pending:
        order.state = "cancelled"
        record_event(db, order, member, "cancelled", "成员已退出家庭")


def participant_order(db: Database, member: Member, order_id: UUID) -> Order:
    order = db.get(Order, order_id, populate_existing=True)
    if not order or order.family_id != member.family_id or member.id not in (order.sender_id, order.receiver_id):
        raise BusinessError(404, "ORDER_NOT_FOUND", "点单不可查看")
    return order


def page_result(pagination, total, items):
    return {"items": items, "page": pagination.page, "page_size": pagination.page_size,
            "total": total}


def member_names(db: Database, member_ids) -> dict:
    ids = list({member_id for member_id in member_ids if member_id})
    if not ids:
        return {}
    return {member_row.id: user.nickname or f"家庭成员 {user.id.hex[:6]}"
            for member_row, user in db.execute(select(Member, User).join(User).where(
                Member.id.in_(ids),
            ))}


@router.post("/orders", status_code=201)
def send_order(
    body: OrderInput, db: Database, user_id: CurrentUser,
    idempotency_key: Annotated[str, Header(min_length=1, max_length=100)],
):
    member = require_member(db, user_id, lock=True)
    digest = sha256(json.dumps(body.model_dump(mode="json"), sort_keys=True).encode()).hexdigest()
    previous = db.scalar(select(Order).where(
        Order.sender_id == member.id, Order.idempotency_key == idempotency_key,
    ))
    if previous:
        if previous.request_digest != digest:
            raise BusinessError(409, "IDEMPOTENCY_CONFLICT", "这次提交与原点单内容不同")
        return order_view(previous, member)
    receiver = db.get(Member, body.receiver_id)
    if (not receiver or receiver.family_id != member.family_id or receiver.left_at is not None
            or receiver.id == member.id):
        raise BusinessError(409, "RECEIVER_UNAVAILABLE", "接收人已不可用，请重新选择")
    if len({item.dish_id for item in body.items}) != len(body.items):
        raise BusinessError(422, "DUPLICATE_DISH", "每道菜只能选择一次")
    snapshots = []
    images = set()
    for item in body.items:
        try:
            dish = get_dish(db, member, item.dish_id)
        except BusinessError:
            raise BusinessError(409, "DISH_UNAVAILABLE", "有菜品已下架，请调整点单") from None
        version = visible_version(db, dish, dish.published_number)
        if not version:
            raise BusinessError(409, "DISH_UNAVAILABLE", "有菜品未发布，请调整点单")
        refs = media_ids(db, version.id)
        images.update(refs)
        snapshots.append({**item.model_dump(mode="json"), "name": version.name,
                          "category": version.category, "media_ids": [str(ref) for ref in refs]})
    order = Order(id=uuid4(), family_id=member.family_id, sender_id=member.id,
                  receiver_id=receiver.id, idempotency_key=idempotency_key,
                  request_digest=digest, state="sent", items=snapshots, note=body.note,
                  title=body.title.strip() or "今晚吃什么")
    db.add(order)
    db.flush()
    for image in images:
        db.add(OrderImage(order_id=order.id, media_id=image))
    record_event(db, order, member, "sent")
    db.add(Job(kind="order_subscription", target_id=order.id))
    db.commit()
    return order_view(order, member)


@router.get("/orders")
def list_orders(db: Database, user_id: CurrentUser, pagination: PageQuery,
                role: Literal["initiated", "received"] = "received", state: OrderState | None = None):
    member = require_member(db, user_id)
    column = Order.sender_id if role == "initiated" else Order.receiver_id
    scoped = select(Order).where(Order.family_id == member.family_id, column == member.id)
    if state:
        scoped = scoped.where(Order.state == state)
    total = db.scalar(select(func.count()).select_from(scoped.subquery()))
    ordering = [Order.created_at.desc(), Order.id]
    if role == "received":
        # 待处理置顶，且必须发生在分页之前，避免“我收到的”里待处理单被压到第二页。
        ordering.insert(0, case((Order.state == "sent", 0), else_=1))
    orders = list(db.scalars(scoped.order_by(*ordering)
                             .offset(pagination.offset).limit(pagination.page_size)))
    names = member_names(db, [member_id for order in orders
                              for member_id in (order.sender_id, order.receiver_id)])
    items = [{**order_view(order, member), "sender_name": names.get(order.sender_id),
              "receiver_name": names.get(order.receiver_id)} for order in orders]
    return page_result(pagination, total, items)


@router.get("/orders/{order_id}")
def order_detail(order_id: UUID, db: Database, user_id: CurrentUser):
    member = require_member(db, user_id, lock=True)
    order = participant_order(db, member, order_id)
    # Lock the order row for the whole read so state, timeline and the buttons
    # derived from them come from one snapshot. A concurrent respond/cancel
    # blocks here until we commit instead of interleaving half a change.
    order = db.scalar(select(Order).where(Order.id == order.id).with_for_update()
                      .execution_options(populate_existing=True))
    if member.id == order.receiver_id and order.viewed_at is None:
        order.viewed_at = now()
    events = db.scalars(select(OrderEvent).where(OrderEvent.order_id == order.id)
                        .order_by(OrderEvent.created_at, OrderEvent.id))
    names = member_names(db, [order.sender_id, order.receiver_id])
    detail = {**order_view(order, member), "sender_name": names.get(order.sender_id),
              "receiver_name": names.get(order.receiver_id),
              "events": [{"kind": event.kind, "note": event.note,
                          "created_at": event.created_at,
                          "actor_name": names.get(event.actor_id)} for event in events]}
    db.commit()
    return detail


@router.post("/orders/{order_id}/respond")
def respond(order_id: UUID, body: RespondInput, db: Database, user_id: CurrentUser):
    member = require_member(db, user_id, lock=True)
    order = participant_order(db, member, order_id)
    if member.id != order.receiver_id:
        raise BusinessError(403, "ORDER_FORBIDDEN", "只有接收人可以回应")
    return transition(db, member, order, "accepted" if body.action == "accept" else "rejected", body.note)


@router.post("/orders/{order_id}/cancel")
def cancel(order_id: UUID, db: Database, user_id: CurrentUser):
    member = require_member(db, user_id, lock=True)
    order = participant_order(db, member, order_id)
    if member.id != order.sender_id:
        raise BusinessError(403, "ORDER_FORBIDDEN", "只有发起人可以取消")
    return transition(db, member, order, "cancelled")


def transition(db: Database, member: Member, order: Order, state: OrderState, note: str = ""):
    order = db.scalar(select(Order).where(Order.id == order.id).with_for_update()
                      .execution_options(populate_existing=True))
    if order is None or order.state != "sent":
        db.rollback()
        raise BusinessError(409, "ORDER_ALREADY_HANDLED", "点单状态已更新，请刷新")
    order.state = state
    record_event(db, order, member, state, note)
    db.commit()
    return order_view(order, member)


@router.get("/notifications")
def notifications(db: Database, user_id: CurrentUser, pagination: PageQuery):
    member = require_member(db, user_id)
    scoped = select(Notification).where(Notification.member_id == member.id)
    total = db.scalar(select(func.count()).select_from(scoped.subquery()))
    unread = db.scalar(select(func.count()).select_from(
        scoped.where(Notification.read_at.is_(None)).subquery(),
    ))
    pending = db.scalar(select(func.count()).select_from(Order).where(
        Order.receiver_id == member.id, Order.state == "sent",
    ))
    rows = list(db.scalars(scoped.order_by(Notification.created_at.desc(), Notification.id)
                           .offset(pagination.offset).limit(pagination.page_size)))
    orders = {}
    if rows:
        orders = {order.id: order for order in db.scalars(
            select(Order).where(Order.id.in_({row.order_id for row in rows})))}
    names = member_names(db, [member_id for order in orders.values()
                              for member_id in (order.sender_id, order.receiver_id)])
    items = []
    for row in rows:
        order = orders.get(row.order_id)
        summary = None
        if order is not None:
            order_items = order.items or []
            first = order_items[0] if order_items else {}
            other_id = order.sender_id if order.receiver_id == member.id else order.receiver_id
            summary = {"title": order.title or first.get("name", ""), "count": len(order_items),
                       "state": order.state, "other_name": names.get(other_id, ""),
                       "created_at": order.created_at}
        items.append({"id": row.id, "order_id": row.order_id, "kind": row.kind,
                      "read_at": row.read_at, "created_at": row.created_at, "order": summary})
    return {**page_result(pagination, total, items), "unread": unread, "pending": pending}


@router.post("/notifications/read-all")
def read_all(db: Database, user_id: CurrentUser):
    member = require_member(db, user_id, lock=True)
    db.execute(update(Notification).where(Notification.member_id == member.id,
                                           Notification.read_at.is_(None)).values(read_at=now()))
    db.commit()
    return {"success": True}


@router.post("/notifications/{notification_id}/read")
def read_one(notification_id: UUID, db: Database, user_id: CurrentUser):
    member = require_member(db, user_id, lock=True)
    notification = db.get(Notification, notification_id)
    if not notification or notification.member_id != member.id:
        raise BusinessError(404, "NOTIFICATION_NOT_FOUND", "消息不可查看")
    if notification.read_at is None:
        notification.read_at = now()
        db.commit()
    return {"success": True}
