import base64
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.access import now
from app.jobs import claim, expire_stale_reviews, process_one, purge_stale_receipts
from app.main import create_app
from app.models import Dish, DishImage, DishVersion, Family, Invite, Job, Media, ReviewReceipt
from app.retention import media_candidates, retention_cycle
from app.wechat import MockWeChat, WeChatIdentity

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aFteAAAAASUVORK5CYII="
)


class TestWeChat(MockWeChat):
    def exchange_code(self, code):
        return WeChatIdentity(f"test:{code}")


@unittest.skipUnless(os.getenv("MEAL_TEST_DATABASE_URL"), "requires a migrated test MySQL database")
class MealFlowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp_dir.cleanup)
        with patch.dict(os.environ, {
            "APP_ENV": "local",
            "DATABASE_URL": os.environ["MEAL_TEST_DATABASE_URL"],
            "MEDIA_DIRECTORY": cls.temp_dir.name,
            "WECHAT_SUBSCRIPTION_TEMPLATE_ID": "mock:unsubscribed",
            "WECHAT_SUBSCRIPTION_DISHES_FIELD": "thing1",
            "WECHAT_SUBSCRIPTION_SENDER_FIELD": "thing2",
        }):
            cls.app = create_app()
        cls.client = TestClient(cls.app)
        cls.client.__enter__()
        cls.addClassCleanup(cls.client.__exit__, None, None, None)
        cls.app.state.wechat = TestWeChat()

    def api(self, method, endpoint, auth=None, expected=200, **kwargs):
        response = self.client.request(method, "/api/v1" + endpoint,
                                       headers={**(auth or {}), **kwargs.pop("headers", {})}, **kwargs)
        self.assertEqual(response.status_code, expected, response.text)
        return response

    def actor(self):
        token = self.api("POST", "/auth/login", json={"code": uuid4().hex}).json()["token"]
        return {"Authorization": "Bearer " + token}

    def family(self, owner):
        return self.api("POST", "/families", owner, 201, json={"name": "测试家庭"}).json()

    def invite(self, owner):
        return self.api("POST", "/families/current/invites", owner, 201).json()

    def join(self, account, invite, expected=200):
        return self.api("POST", "/families/join", account, expected,
                        json={"invite": invite}).json()

    def drain_jobs(self):
        with Session(self.app.state.engine, expire_on_commit=False) as db:
            while process_one(db, self.app.state.settings, self.app.state.wechat, self.app.state.media):
                pass

    def test_mysql_worker_skips_locked_job(self):
        self.drain_jobs()
        engine = self.app.state.engine
        first, second = uuid4(), uuid4()
        with Session(engine) as db:
            db.add_all([
                Job(id=first, kind="test", target_id=first, available_at=now() - timedelta(seconds=2)),
                Job(id=second, kind="test", target_id=second, available_at=now() - timedelta(seconds=1)),
            ])
            db.commit()

        def worker_claim():
            with Session(engine) as db:
                return claim(db)

        with ThreadPoolExecutor(max_workers=1) as pool, Session(engine) as lock:
            lock.get(Job, first, with_for_update=True)
            try:
                self.assertEqual(pool.submit(worker_claim).result(timeout=5), second)
            finally:
                lock.rollback()
        self.assertEqual(worker_claim(), first)
        self.assertIsNone(worker_claim())

    def test_family_capacity_and_single_active_family(self):
        owner = self.actor()
        self.family(owner)
        invitation = self.invite(owner)
        spare = self.invite(owner)
        for _ in range(3):
            self.join(self.actor(), invitation["code"])
        contenders = [self.actor(), self.actor()]

        def try_join(account, code):
            return self.client.post("/api/v1/families/join", headers=account, json={"invite": code})

        with ThreadPoolExecutor() as pool:
            requests = [pool.submit(try_join, account, invitation["code"]) for account in contenders]
            results = [request.result() for request in requests]
        self.assertEqual(sorted(result.status_code for result in results), [200, 409])
        with Session(self.app.state.engine) as db:
            self.assertEqual(db.get(Invite, invitation["invite"]).used_count, 4)
        self.assertEqual(len(self.api("GET", "/families/current/members", owner).json()["items"]), 5)
        winner = next(index for index, response in enumerate(results) if response.status_code == 200)
        full_preview = self.api("POST", "/invites/preview", contenders[1 - winner],
                                json={"invite": spare["invite"]}).json()
        self.assertEqual(full_preview["status"], "full")
        self.assertEqual((full_preview["member_count"], full_preview["capacity"]), (5, 5))
        self.assertEqual(full_preview["remaining_slots"], 0)
        self.assertGreaterEqual(full_preview["expires_in_seconds"], 0)
        self.assertTrue(full_preview["inviter_name"])
        self.api("POST", "/families/current/leave", contenders[winner])
        self.join(contenders[1 - winner], spare["invite"])

        owners = [self.actor(), self.actor()]
        for account in owners:
            self.family(account)
        invites = [self.invite(account) for account in owners]
        newcomer = self.actor()
        with ThreadPoolExecutor() as pool:
            requests = [pool.submit(try_join, newcomer, item["invite"]) for item in invites]
            results = [request.result() for request in requests]
        self.assertEqual(sorted(result.status_code for result in results), [200, 409])
        with Session(self.app.state.engine) as db:
            self.assertEqual(sorted(db.get(Invite, item["invite"]).used_count for item in invites), [0, 1])

    def test_recipe_order_notification_and_leave(self):
        sender, recipient, observer, outsider = (self.actor() for _ in range(4))
        self.family(sender)
        self.family(outsider)
        invitation = self.invite(sender)
        joined = self.join(recipient, invitation["code"])
        self.join(observer, invitation["invite"])
        media = self.api("POST", "/media", sender, 201,
                         files={"file": ("dish.png", PNG, "image/png")}).json()["id"]
        self.api("POST", "/media", sender, 415, content=b"not an image")
        recipe = {"name": "番茄炒蛋", "category": "素菜", "media_ids": [media],
                  "tags": ["晚餐", "清淡"],
                  "douyin_url": "https://v.douyin.com/example/"}
        dish = self.api("POST", "/dishes", sender, 201, json=recipe).json()["id"]
        self.api("POST", "/dishes", sender, 422, json={"name": "无效分类", "category": "家常菜"})
        self.api("GET", f"/dishes/{dish}", recipient, 404)
        self.api("GET", f"/media/{media}", outsider, 404)
        self.drain_jobs()
        self.api("PUT", f"/dishes/{dish}", observer, 403, json=recipe)
        self.api("GET", f"/dishes/{dish}", outsider, 404)
        published = self.api("GET", f"/dishes/{dish}", recipient).json()
        self.assertTrue(published["orderable"])
        self.assertEqual(published["tags"], recipe["tags"])
        signed = self.api("GET", f"/media/{media}", recipient).json()["url"]
        self.assertEqual(self.client.get(signed).content, PNG)
        self.api("PUT", f"/dishes/{dish}", sender, json={**recipe, "name": "mock:reject"})
        self.drain_jobs()
        self.assertEqual(self.api("GET", f"/dishes/{dish}?draft=true", sender).json()["status"], "rejected")
        self.assertEqual(self.api("GET", f"/dishes/{dish}", recipient).json()["name"], recipe["name"])

        body = {"receiver_id": joined["member_id"], "items": [{"dish_id": dish, "quantity": 2}]}
        headers = {"Idempotency-Key": uuid4().hex}
        order = self.api("POST", "/orders", sender, 201, json=body, headers=headers).json()["id"]
        self.assertEqual(self.api("POST", "/orders", sender, 201, json=body, headers=headers).json()["id"], order)
        self.api("POST", "/orders", sender, 409, json={**body, "note": "不同"}, headers=headers)
        self.assertEqual(self.api("GET", "/notifications", recipient).json()["total"], 1)
        self.drain_jobs()
        with Session(self.app.state.engine) as db:
            state = db.scalar(select(Job.state).where(Job.target_id == UUID(order)))
        self.assertEqual(state, "failed")
        inbox = self.api("GET", "/notifications", recipient).json()
        self.assertEqual((inbox["total"], inbox["unread"], inbox["pending"]), (1, 1, 1))
        summary = inbox["items"][0]["order"]
        self.assertEqual((summary["title"], summary["count"], summary["state"]), ("今晚吃什么", 1, "sent"))
        self.assertTrue(summary["other_name"])
        received = self.api("GET", "/orders?role=received", recipient).json()
        self.assertEqual(received["items"][0]["id"], order)
        self.assertEqual(received["items"][0]["title"], "今晚吃什么")
        self.assertTrue(received["items"][0]["sender_name"])
        self.assertTrue(received["items"][0]["receiver_name"])
        self.api("POST", f"/notifications/{inbox['items'][0]['id']}/read", observer, 404)
        self.api("POST", f"/notifications/{inbox['items'][0]['id']}/read", recipient)
        self.api("GET", f"/orders/{order}", observer, 404)
        self.api("GET", f"/orders/{order}", outsider, 404)
        self.api("DELETE", f"/dishes/{dish}", sender)
        self.api("GET", f"/media/{media}", observer, 404)
        self.api("GET", f"/media/{media}", recipient)
        detail = self.api("GET", f"/orders/{order}", recipient).json()
        self.assertTrue(detail["viewed_at"])
        self.assertEqual(detail["items"][0]["name"], recipe["name"])
        self.assertEqual(detail["items"][0]["quantity"], 2)
        with Session(self.app.state.engine) as db:
            db.execute(update(Media).where(Media.id == UUID(media)).values(
                orphaned_at=now() - timedelta(days=8),
            ))
            db.commit()
            self.assertNotIn(UUID(media), {row.id for row in media_candidates(db, orphan_days=1, dissolved_days=1)})

        with ThreadPoolExecutor() as pool:
            cancel = pool.submit(self.client.post, f"/api/v1/orders/{order}/cancel", headers=sender)
            respond = pool.submit(self.client.post, f"/api/v1/orders/{order}/respond",
                                  headers=recipient, json={"action": "accept"})
            self.assertEqual(sorted([cancel.result().status_code, respond.result().status_code]), [200, 409])

        new_dish = self.api("POST", "/dishes", sender, 201,
                            json={"name": "土豆丝", "category": "素菜"}).json()["id"]
        self.drain_jobs()
        body["items"][0]["dish_id"] = new_dish
        pending = self.api("POST", "/orders", sender, 201, json=body,
                           headers={"Idempotency-Key": uuid4().hex}).json()["id"]
        self.api("POST", "/families/current/leave", recipient)
        self.assertEqual(self.api("GET", f"/orders/{pending}", sender).json()["state"], "cancelled")
        self.api("GET", f"/orders/{pending}", recipient, 403)
        rejoined = self.join(recipient, invitation["invite"])
        self.assertNotEqual(joined["member_id"], rejoined["member_id"])
        self.api("GET", f"/orders/{pending}", recipient, 404)
        another = self.api("POST", "/orders", sender, 201, json={
            **body, "receiver_id": rejoined["member_id"], "title": "周末聚餐"
        }, headers={"Idempotency-Key": uuid4().hex}).json()["id"]
        self.api("POST", f"/orders/{another}/respond", recipient, json={
            "action": "reject", "note": "今天没空"
        })
        detail = self.api("GET", f"/orders/{another}", sender).json()
        self.assertEqual((detail["state"], detail["events"][-1]["note"]), ("rejected", "今天没空"))
        self.assertEqual(detail["title"], "周末聚餐")
        self.api("POST", "/notifications/read-all", sender)
        self.assertEqual(self.api("GET", "/notifications", sender).json()["unread"], 0)

    def test_invite_lifecycle_and_dissolution(self):
        owner, member, newcomer = (self.actor() for _ in range(3))
        self.family(owner)
        invitation = self.invite(owner)
        self.join(member, invitation["code"])
        alternate = self.invite(member)
        self.assertFalse(self.api("POST", "/families/current/leave", member).json()["dissolved"])
        self.api("POST", "/invites/preview", newcomer, 409, json={"invite": alternate["invite"]})
        self.assertTrue(self.api("POST", "/families/current/leave", owner).json()["dissolved"])
        self.api("POST", "/invites/preview", newcomer, 404, json={"invite": invitation["invite"]})
        self.api("GET", "/families/current/members", owner, 403)

    def test_late_review_cannot_publish_old_version(self):
        author = self.actor()
        self.family(author)
        media = self.api("POST", "/media", author, 201, content=PNG).json()["id"]
        self.assertTrue((Path(self.temp_dir.name) / UUID(media).hex).exists())
        dish = self.api("POST", "/dishes", author, 201, json={
            "name": "旧版", "category": "素菜", "media_ids": [media]
        }).json()["id"]
        self.api("PUT", f"/dishes/{dish}", author, json={"name": "新版", "category": "素菜"})
        self.drain_jobs()
        trace_id = uuid4().hex
        with Session(self.app.state.engine) as db:
            version = db.scalar(select(DishVersion).where(DishVersion.dish_id == UUID(dish), DishVersion.number == 1))
            image = db.get(DishImage, (version.id, UUID(media)))
            image.trace_id = trace_id
            db.add(ReviewReceipt(trace_id=trace_id, passed=True))
            db.commit()
        self.drain_jobs()
        with Session(self.app.state.engine) as db:
            self.assertEqual(db.get(Dish, UUID(dish)).published_number, 2)
        self.assertEqual(self.api("GET", f"/dishes/{dish}", author).json()["name"], "新版")

    def test_retention_dry_run_and_confirmed_windows(self):
        author = self.actor()
        family = UUID(self.family(author)["id"])
        keep_id = UUID(self.api("POST", "/media", author, 201, content=PNG).json()["id"])
        drop_id = UUID(self.api("POST", "/media", author, 201, content=PNG).json()["id"])
        self.api("POST", "/dishes", author, 201, json={
            "name": "保留图片的菜", "category": "素菜", "media_ids": [str(keep_id)]
        })
        self.drain_jobs()
        store = self.app.state.media
        with Session(self.app.state.engine, expire_on_commit=False) as db:
            db.get(Media, drop_id).orphaned_at = now() - timedelta(days=8)
            db.commit()
            self.assertEqual([row.id for row in media_candidates(db, family_id=family)], [drop_id])
            retention_cycle(db, store, delete_enabled=False)
            self.assertTrue((Path(self.temp_dir.name) / drop_id.hex).exists())
            retention_cycle(db, store, delete_enabled=True)
            self.assertFalse((Path(self.temp_dir.name) / drop_id.hex).exists())
            self.assertTrue((Path(self.temp_dir.name) / keep_id.hex).exists())
        self.api("POST", "/families/current/leave", author)
        with Session(self.app.state.engine, expire_on_commit=False) as db:
            db.get(Family, family).dissolved_at = now() - timedelta(days=29)
            db.commit()
            retention_cycle(db, store, delete_enabled=True)
            self.assertTrue((Path(self.temp_dir.name) / keep_id.hex).exists())
            db.get(Family, family).dissolved_at = now() - timedelta(days=31)
            db.commit()
            retention_cycle(db, store, delete_enabled=True)
        with Session(self.app.state.engine) as db:
            self.assertIsNone(db.get(Family, family))
            self.assertIsNone(db.get(Media, keep_id))
        self.assertFalse((Path(self.temp_dir.name) / keep_id.hex).exists())

    def test_dish_create_is_idempotent_and_reports_review_reason(self):
        author = self.actor()
        self.family(author)
        body = {"name": "番茄炒蛋", "category": "素菜"}
        headers = {"Idempotency-Key": uuid4().hex}
        first = self.api("POST", "/dishes", author, 201, json=body, headers=headers).json()["id"]
        second = self.api("POST", "/dishes", author, 201, json=body, headers=headers).json()["id"]
        self.assertEqual(first, second)
        self.api("POST", "/dishes", author, 409, json={**body, "name": "不同的菜"},
                 headers=headers)
        self.api("PUT", f"/dishes/{first}", author, json={**body, "name": "mock:reject"})
        self.drain_jobs()
        draft = self.api("GET", f"/dishes/{first}?draft=true", author).json()
        self.assertEqual(draft["status"], "rejected")
        self.assertTrue(draft["review_reason"])

    def test_stale_review_expires_and_receipts_are_purged(self):
        author = self.actor()
        self.family(author)
        dish = self.api("POST", "/dishes", author, 201, json={
            "name": "等待审核", "category": "素菜"}).json()["id"]
        with Session(self.app.state.engine) as db:
            version = db.scalar(select(DishVersion).where(
                DishVersion.dish_id == UUID(dish), DishVersion.number == 1))
            db.add(ReviewReceipt(trace_id=uuid4().hex, passed=True))
            db.commit()
            self.assertGreaterEqual(expire_stale_reviews(db, timeout=timedelta(seconds=-1)), 1)
            expired = db.get(DishVersion, version.id)
            self.assertEqual(expired.status, "expired")
            self.assertTrue(expired.review_reason)
        with Session(self.app.state.engine) as db:
            self.assertGreaterEqual(purge_stale_receipts(db, retention=timedelta(seconds=-1)), 1)
        self.drain_jobs()
        self.assertEqual(self.api("GET", f"/dishes/{dish}?draft=true", author).json()["status"],
                         "expired")
