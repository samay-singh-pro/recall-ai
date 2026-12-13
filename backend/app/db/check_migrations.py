"""Migration checks: `python -m app.db.check_migrations drift|heads|roundtrip`.

Why a module and not shell: Alembic's own Python API gives the failure messages, and the tests can
import it. Every check that needs a database uses a throwaway SQLite file in a temp folder, so no
real or developer database is opened and no secret is needed.
"""

import os
import sys
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.util import CommandError

from app.core.config import get_settings

DEFAULT_SCRIPT_LOCATION = Path(__file__).resolve().parent / "migrations"


class CheckFailedError(Exception):
    """A migration check found a problem; the message says what."""


def _config(script_location: Path) -> Config:
    # No ini file on purpose: env.py then skips its logging setup, which would mute other loggers.
    config = Config()
    config.set_main_option("script_location", str(script_location).replace("%", "%%"))
    return config


@contextmanager
def _throwaway_database() -> Iterator[None]:
    """Point DATABASE_URL (which env.py reads through the settings) at a new empty SQLite file."""
    previous = os.environ.get("DATABASE_URL")
    with tempfile.TemporaryDirectory() as folder:
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{Path(folder) / 'check.db'}"
        get_settings.cache_clear()
        try:
            yield
        finally:
            if previous is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = previous
            get_settings.cache_clear()


def check_heads(script_location: Path = DEFAULT_SCRIPT_LOCATION) -> None:
    """Fail unless the migration history has exactly one head. Needs no database."""
    heads = ScriptDirectory.from_config(_config(script_location)).get_heads()
    if len(heads) != 1:
        raise CheckFailedError(
            f"Expected one migration head, found {len(heads)}: {', '.join(sorted(heads))}. "
            "Merge them with `alembic merge`."
        )


def check_drift(script_location: Path = DEFAULT_SCRIPT_LOCATION) -> None:
    """Fail when the migrations, applied to an empty database, do not produce the models' schema."""
    config = _config(script_location)
    with _throwaway_database():
        command.upgrade(config, "head")
        try:
            command.check(config)
        except CommandError as error:
            message = f"Models and migrations differ (migration missing?): {error}"
            raise CheckFailedError(message) from error


def check_roundtrip(script_location: Path = DEFAULT_SCRIPT_LOCATION) -> None:
    """Fail unless the newest migration can be undone and applied again."""
    config = _config(script_location)
    with _throwaway_database():
        command.upgrade(config, "head")
        try:
            command.downgrade(config, "-1")
            command.upgrade(config, "head")
        except Exception as error:
            message = f"Newest migration cannot be undone and re-applied: {error!r}"
            raise CheckFailedError(message) from error


CHECKS: dict[str, Callable[[], None]] = {
    "drift": check_drift,
    "heads": check_heads,
    "roundtrip": check_roundtrip,
}


def main(argv: list[str]) -> int:
    """Run the named check; return the process exit code (0 passed, 1 failed, 2 bad usage)."""
    if len(argv) != 1 or argv[0] not in CHECKS:
        print(f"usage: python -m app.db.check_migrations {'|'.join(CHECKS)}", file=sys.stderr)
        return 2
    try:
        CHECKS[argv[0]]()
    except CheckFailedError as error:
        print(f"FAIL {argv[0]}: {error}", file=sys.stderr)
        return 1
    print(f"OK {argv[0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
