import sqlite3
import uuid
from pathlib import Path

from alembic import command
from alembic.config import Config

BACKEND_DIR = Path(__file__).resolve().parents[2]
BEFORE_PINNING = "4f2258e59b8a"
USER_ID = uuid.uuid4().hex
MEMORY_ID = uuid.uuid4().hex


def alembic_config() -> Config:
    """Alembic's settings; the database comes from DATABASE_URL, set by the test fixtures."""
    return Config(str(BACKEND_DIR / "alembic.ini"))


def columns_of_memories(database: Path) -> set[str]:
    with sqlite3.connect(database) as connection:
        return {row[1] for row in connection.execute("PRAGMA table_info(memories)")}


def insert_old_memory(database: Path) -> None:
    """Save a user and a memory the way the database looked before pinning existed."""
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO users (id, created_at, updated_at, name, email, password_hash)"
            " VALUES (?, '2026-01-01 00:00:00', '2026-01-01 00:00:00',"
            " 'Asha', 'a@example.com', 'x')",
            (USER_ID,),
        )
        connection.execute(
            "INSERT INTO memories (id, created_at, updated_at, user_id, type, title, raw_text)"
            " VALUES (?, '2026-01-01 00:00:00', '2026-01-01 00:00:00', ?, 'text', 'Old one', 'hi')",
            (MEMORY_ID, USER_ID),
        )


def test_upgrade_keeps_rows_and_sets_unpinned(tmp_path: Path) -> None:
    database = tmp_path / "test.db"
    command.upgrade(alembic_config(), BEFORE_PINNING)
    assert "is_pinned" not in columns_of_memories(database)
    insert_old_memory(database)

    command.upgrade(alembic_config(), "head")

    with sqlite3.connect(database) as connection:
        rows = connection.execute("SELECT title, raw_text, is_pinned FROM memories").fetchall()
    assert rows == [("Old one", "hi", 0)]


def test_downgrade_is_reversible(tmp_path: Path) -> None:
    database = tmp_path / "test.db"
    command.upgrade(alembic_config(), BEFORE_PINNING)
    insert_old_memory(database)
    command.upgrade(alembic_config(), "head")

    command.downgrade(alembic_config(), BEFORE_PINNING)

    assert "is_pinned" not in columns_of_memories(database)
    with sqlite3.connect(database) as connection:
        rows = connection.execute("SELECT title, raw_text FROM memories").fetchall()
    assert rows == [("Old one", "hi")]
