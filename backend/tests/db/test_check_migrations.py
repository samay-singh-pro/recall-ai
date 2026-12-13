import os
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.script import ScriptDirectory
from sqlalchemy import Column, Integer, Table

from app.db.base import Base
from app.db.check_migrations import (
    DEFAULT_SCRIPT_LOCATION,
    CheckFailedError,
    _config,
    check_drift,
    check_heads,
    check_roundtrip,
    main,
)

MIGRATION_TEMPLATE = '''"""test migration"""

from collections.abc import Sequence

revision: str = "{revision}"
down_revision: str | Sequence[str] | None = "{down_revision}"


def upgrade() -> None:
    pass


def downgrade() -> None:
    {downgrade_body}
'''


@pytest.fixture(autouse=True)
def only_app_tables() -> Iterator[None]:
    """Hide tables that other tests register on the shared metadata (the `sample_*` ones)."""
    hidden = [table for name, table in Base.metadata.tables.items() if name.startswith("sample_")]
    for table in hidden:
        Base.metadata.remove(table)
    yield
    for table in hidden:
        Base.metadata._add_table(table.name, table.schema, table)


@pytest.fixture
def script_dir(tmp_path: Path) -> Path:
    """A private copy of the real migrations that a test may add to."""
    target = tmp_path / "migrations"
    shutil.copytree(DEFAULT_SCRIPT_LOCATION, target, ignore=shutil.ignore_patterns("__pycache__"))
    return target


def add_migration(script_dir: Path, revision: str, down_revision: str, downgrade_body: str) -> None:
    (script_dir / "versions" / f"zz_{revision}.py").write_text(
        MIGRATION_TEMPLATE.format(
            revision=revision, down_revision=down_revision, downgrade_body=downgrade_body
        )
    )


def real_head(script_dir: Path) -> str:
    return ScriptDirectory.from_config(_config(script_dir)).get_current_head() or ""


def test_heads_passes_on_repo() -> None:
    check_heads()


def test_heads_fails_on_two_branches(script_dir: Path) -> None:
    head = real_head(script_dir)
    add_migration(script_dir, "branch_a", head, "pass")
    add_migration(script_dir, "branch_b", head, "pass")

    with pytest.raises(CheckFailedError) as error:
        check_heads(script_dir)

    assert "found 2" in str(error.value)
    assert "branch_a" in str(error.value)
    assert "branch_b" in str(error.value)


def test_drift_passes_on_repo() -> None:
    check_drift()


def test_drift_fails_when_model_has_no_migration() -> None:
    table = Table("zz_forgotten_table", Base.metadata, Column("id", Integer, primary_key=True))
    try:
        with pytest.raises(CheckFailedError) as error:
            check_drift()
    finally:
        Base.metadata.remove(table)

    assert "zz_forgotten_table" in str(error.value)


def test_roundtrip_passes_on_repo() -> None:
    check_roundtrip()


def test_roundtrip_fails_on_broken_downgrade(script_dir: Path) -> None:
    broken = 'raise RuntimeError("no way back")'
    add_migration(script_dir, "broken_down", real_head(script_dir), broken)

    with pytest.raises(CheckFailedError) as error:
        check_roundtrip(script_dir)

    assert "no way back" in str(error.value)


def test_checks_never_touch_configured_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    configured = tmp_path / "developer.db"
    url = f"sqlite+aiosqlite:///{configured}"
    monkeypatch.setenv("DATABASE_URL", url)

    check_drift()
    check_roundtrip()

    assert not configured.exists()
    assert os.environ["DATABASE_URL"] == url


def test_main_exit_codes(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["heads"]) == 0
    assert main(["nonsense"]) == 2
    assert "OK heads" in capsys.readouterr().out
