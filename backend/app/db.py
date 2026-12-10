from datetime import UTC

from sqlalchemy import create_engine, text
from sqlalchemy.dialects.mysql import DATETIME
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.types import TypeDecorator

from .config import Settings


class UTCTimestamp(TypeDecorator):
    """Store UTC in MySQL DATETIME and restore timezone-aware values on read."""

    impl = DATETIME
    cache_ok = True

    def __init__(self):
        super().__init__(fsp=6)

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.utcoffset() is None:
            raise ValueError("Database timestamps must be timezone aware")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=UTC) if value is not None else None


def is_duplicate_key(error: IntegrityError) -> bool:
    return error.orig.args[0] == 1062


def make_engine(settings: Settings) -> Engine:
    return create_engine(
        settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        pool_recycle=1800,
        isolation_level="READ COMMITTED",
        connect_args={
            "connect_timeout": 5,
            "charset": "utf8mb4",
            "init_command": "SET SESSION time_zone = '+00:00'",
        },
    )


def check_database(engine: Engine) -> None:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1 FROM jobs LIMIT 1"))
        connection.execute(text("SELECT 1 FROM review_receipts LIMIT 1"))
