import sqlite3
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

BACKEND_DIR = Path(__file__).resolve().parents[2]
BEFORE_PINS = "4f2258e59b8a"
NOW = "2026-12-01 10:00:00.000000"


@pytest.fixture
def old_database(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    """The test database upgraded only to just before pins, holding two old-shaped memories."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    command.upgrade(config, BEFORE_PINS)
    connection = sqlite3.connect(tmp_path / "test.db")
    user_id = uuid.uuid4().hex
    connection.execute(
        "INSERT INTO users (id, email, password_hash, name, created_at, updated_at) "
        "VALUES (?, 'old@example.com', 'x', 'Old', ?, ?)",
        (user_id, NOW, NOW),
    )
    for title in ["First note", "Second note"]:
        connection.execute(
            "INSERT INTO memories (id, user_id, type, title, raw_text, created_at, updated_at) "
            "VALUES (?, ?, 'text', ?, ?, ?, ?)",
            (uuid.uuid4().hex, user_id, title, f"{title} body", NOW, NOW),
        )
    connection.commit()
    yield connection
    connection.close()


def memory_columns(connection: sqlite3.Connection) -> set[str]:
    return {row[1] for row in connection.execute("PRAGMA table_info(memories)")}


def test_upgrade_keeps_old_memories_and_leaves_them_unpinned(
    old_database: sqlite3.Connection,
) -> None:
    command.upgrade(Config(str(BACKEND_DIR / "alembic.ini")), "head")

    rows = old_database.execute(
        "SELECT title, raw_text, type, is_pinned FROM memories ORDER BY title"
    ).fetchall()
    assert rows == [
        ("First note", "First note body", "text", 0),
        ("Second note", "Second note body", "text", 0),
    ]


def test_downgrade_removes_the_column_and_keeps_the_rows(
    old_database: sqlite3.Connection,
) -> None:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    command.upgrade(config, "head")
    assert "is_pinned" in memory_columns(old_database)

    command.downgrade(config, BEFORE_PINS)

    assert "is_pinned" not in memory_columns(old_database)
    rows = old_database.execute("SELECT title, raw_text FROM memories ORDER BY title").fetchall()
    assert rows == [("First note", "First note body"), ("Second note", "Second note body")]
