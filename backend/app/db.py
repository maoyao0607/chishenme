from datetime import UTC

from sqlalchemy import create_engine, text
from sqlalchemy.dialects.mysql import DATETIME
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.types import TypeDecorator

from .config import ROOT, Settings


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


class DatabaseNotReady(RuntimeError):
    """The database is reachable but its schema is not at the expected revision."""


def expected_schema_heads() -> set[str]:
    """Current migration head(s) shipped with this codebase."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    config = Config(str(ROOT / "backend" / "alembic.ini"))
    return set(ScriptDirectory.from_config(config).get_heads())


def check_database(engine: Engine) -> None:
    with engine.connect() as connection:
        revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
        current = {str(revision)} if revision else set()
        for table in ("users", "families", "dishes", "dish_versions", "orders", "jobs",
                      "review_receipts"):
            connection.execute(text(f"SELECT 1 FROM {table} LIMIT 1"))
    expected = expected_schema_heads()
    if current != expected:
        raise DatabaseNotReady(
            f"database schema is at {sorted(current) or ['<none>']}, "
            f"code expects {sorted(expected)}"
        )
