"""Guards for the migrations: no drift from the models, one head, newest one can be undone.

Each check runs the real Alembic migrations on the throwaway SQLite file from the conftest
(`DATABASE_URL` points inside `tmp_path`), so no real database and no secret is involved.
"""

import importlib
import shutil
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

import app.modules
from app.core.config import get_settings
from app.db.base import Base

BACKEND_DIR = Path(__file__).resolve().parents[2]
SCRIPT_LOCATION = BACKEND_DIR / "app" / "db" / "migrations"


def alembic_config(script_location: Path = SCRIPT_LOCATION) -> Config:
    """Alembic config that finds the migrations from any working folder."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(script_location))
    return config


def import_all_models() -> None:
    """Import every `app.modules.*.models`, so a new model is compared even if env.py forgot it."""
    # Folders, not pkgutil: pkgutil cannot see a module folder without `__init__.py` (memories).
    for modules_dir in app.modules.__path__:
        for folder in sorted(Path(modules_dir).iterdir()):
            if (folder / "models.py").is_file():
                importlib.import_module(f"app.modules.{folder.name}.models")


def sync_database_url(tmp_path: Path) -> str:
    """The throwaway database as a plain (non-async) URL; refuses anything outside `tmp_path`."""
    url = get_settings().database_url
    assert str(tmp_path) in url, f"DATABASE_URL must point inside the test folder, got {url}"
    return url.replace("sqlite+aiosqlite", "sqlite", 1)


def describe_differences(url: str, metadata: sa.MetaData) -> list[str]:
    """What the database at `url` lacks or has extra compared with `metadata`, one line each."""
    engine = sa.create_engine(url)
    try:
        with engine.connect() as connection:
            context = MigrationContext.configure(
                connection, opts={"compare_type": True, "render_as_batch": True}
            )
            diffs: list[Any] = compare_metadata(context, metadata)
    finally:
        engine.dispose()
    lines: list[str] = []
    for diff in diffs:
        # a change to an existing column comes back as a list of tuples
        for item in diff if isinstance(diff, list) else [diff]:
            if item[0] in ("add_column", "remove_column"):
                lines.append(f"{item[0]} {item[2]}.{item[3].name}")
            else:
                lines.append(" ".join(str(part) for part in item if part is not None))
    return lines


def app_metadata() -> sa.MetaData:
    """A copy of the app's tables only; tables other tests register on `Base` are left out."""
    import_all_models()
    copy = sa.MetaData()
    for mapper in Base.registry.mappers:
        if mapper.class_.__module__.startswith("app."):
            for table in mapper.tables:
                if isinstance(table, sa.Table):
                    table.to_metadata(copy)
    return copy


def assert_single_head(script: ScriptDirectory) -> None:
    """Fail naming every head when the migration history has branched."""
    heads = script.get_heads()
    assert len(heads) == 1, f"Migration history has {len(heads)} heads: {', '.join(heads)}"


def test_migrations_match_models(tmp_path: Path) -> None:
    url = sync_database_url(tmp_path)
    metadata = app_metadata()
    command.upgrade(alembic_config(), "head")

    differences = describe_differences(url, metadata)

    assert not differences, "Migrations differ from models: " + "; ".join(differences)


def test_drift_is_reported_when_model_gains_column_without_migration(tmp_path: Path) -> None:
    url = sync_database_url(tmp_path)
    changed = app_metadata()
    command.upgrade(alembic_config(), "head")
    changed.tables["memories"].append_column(sa.Column("nickname", sa.String(50)))

    differences = describe_differences(url, changed)

    assert differences == ["add_column memories.nickname"]


def test_history_has_single_head() -> None:
    assert_single_head(ScriptDirectory.from_config(alembic_config()))


def test_two_heads_are_reported(tmp_path: Path) -> None:
    versions = tmp_path / "scripts" / "versions"
    shutil.copytree(SCRIPT_LOCATION / "versions", versions, ignore=shutil.ignore_patterns("__*"))
    script = ScriptDirectory.from_config(alembic_config(tmp_path / "scripts"))
    (head,) = script.get_heads()
    parent = script.get_revision(head).down_revision
    (versions / "branch.py").write_text(
        f'revision = "aaaa00000000"\ndown_revision = "{parent}"\n'
        "branch_labels = None\ndepends_on = None\n\n\n"
        "def upgrade() -> None:\n    pass\n\n\ndef downgrade() -> None:\n    pass\n"
    )

    branched = ScriptDirectory.from_config(alembic_config(tmp_path / "scripts"))

    with pytest.raises(AssertionError, match="2 heads: .*aaaa00000000"):
        assert_single_head(branched)


def test_newest_migration_can_undo_and_redo(tmp_path: Path) -> None:
    sync_database_url(tmp_path)
    config = alembic_config()

    command.upgrade(config, "head")
    command.downgrade(config, "-1")
    command.upgrade(config, "head")
