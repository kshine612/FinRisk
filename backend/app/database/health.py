from dataclasses import dataclass
from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.orm import Session

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


@dataclass(frozen=True)
class DatabaseStatus:
    reachable: bool
    current_revision: str | None
    head_revision: str | None

    @property
    def migrations_applied(self) -> bool:
        return self.reachable and self.current_revision == self.head_revision


def check_database(db: Session) -> DatabaseStatus:
    """Probe the connection and compare the applied Alembic revision with the code's head."""
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("script_location", str(ALEMBIC_INI.parent / "alembic"))
    head = ScriptDirectory.from_config(config).get_current_head()
    try:
        db.execute(text("SELECT 1"))
        connection = db.connection()
        current = MigrationContext.configure(connection).get_current_revision()
    except Exception:
        return DatabaseStatus(reachable=False, current_revision=None, head_revision=head)
    return DatabaseStatus(reachable=True, current_revision=current, head_revision=head)
