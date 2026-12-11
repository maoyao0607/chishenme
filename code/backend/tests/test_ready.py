import unittest

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.db import DatabaseNotReady, check_database

TABLES = ("users", "families", "dishes", "dish_versions", "orders", "jobs", "review_receipts")


class ReadyCheckTest(unittest.TestCase):
    """The readiness probe must reject a reachable database whose schema is stale."""

    def setUp(self):
        self.engine = create_engine("sqlite://")
        with self.engine.begin() as connection:
            for table in TABLES:
                connection.execute(text(f"CREATE TABLE {table} (id INTEGER)"))
            connection.execute(text(
                "CREATE TABLE alembic_version (version_num VARCHAR(32) PRIMARY KEY)"))

    def set_revision(self, revision):
        with self.engine.begin() as connection:
            connection.execute(text("DELETE FROM alembic_version"))
            connection.execute(
                text("INSERT INTO alembic_version VALUES (:revision)"), {"revision": revision})

    def test_current_revision_is_ready(self):
        self.set_revision("0009")
        check_database(self.engine)

    def test_stale_revision_is_not_ready(self):
        self.set_revision("0008")
        with self.assertRaises(DatabaseNotReady):
            check_database(self.engine)

    def test_missing_table_is_unavailable(self):
        with self.engine.begin() as connection:
            connection.execute(text("DROP TABLE review_receipts"))
        self.set_revision("0009")
        with self.assertRaises(SQLAlchemyError):
            check_database(self.engine)
