import logging
from datetime import timedelta
from time import monotonic, sleep

import httpx
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .config import Settings
from .db import DatabaseNotReady, check_database, make_engine
from .jobs import expire_stale_reviews, process_one, purge_stale_receipts
from .media import make_media_store
from .models import Job
from .retention import retention_cycle
from .wechat import MockWeChat, RealWeChat

logger = logging.getLogger(__name__)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = Settings()
    engine = make_engine(settings)
    store = make_media_store(settings)
    database_ready: bool | None = None
    next_retention = 0.0
    next_backlog_report = 0.0
    logger.info("Worker started (%s)", settings.app_env)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        with httpx.Client(base_url="https://api.weixin.qq.com", timeout=8) as client:
            wechat = MockWeChat() if settings.app_env == "local" else RealWeChat(settings, client)
            while True:
                try:
                    with Session(engine, expire_on_commit=False) as db:
                        if not database_ready:
                            check_database(engine)
                        if monotonic() >= next_retention:
                            retention_cycle(db, store, delete_enabled=settings.retention_delete_enabled)
                            expire_stale_reviews(
                                db, timeout=timedelta(hours=settings.review_timeout_hours))
                            purge_stale_receipts(
                                db, retention=timedelta(days=settings.receipt_retention_days))
                            next_retention = monotonic() + 3600
                        if monotonic() >= next_backlog_report:
                            count, oldest = db.execute(select(func.count(), func.min(Job.available_at))
                                                       .where(Job.state == "pending")).one()
                            logger.info("Worker backlog pending=%s oldest_available_at=%s", count, oldest)
                            next_backlog_report = monotonic() + 60
                        processed = process_one(db, settings, wechat, store)
                except (SQLAlchemyError, DatabaseNotReady):
                    if database_ready is not False:
                        logger.warning("Worker waiting for the database and migrations")
                    database_ready = False
                else:
                    if database_ready is not True:
                        logger.info("Worker database ready")
                    database_ready = True
                    if processed:
                        continue
                sleep(settings.worker_poll_seconds)
    except KeyboardInterrupt:
        logger.info("Worker stopped")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
