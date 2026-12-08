from collections.abc import Callable, Sequence
from typing import Any

from sqlalchemy import or_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

_CHUNK_SIZE = 500


def upsert_changed(
    db: Session,
    model: type[Any],
    rows: Sequence[dict[str, Any]],
    *,
    key_columns: Sequence[str],
    value_columns: Sequence[str],
    stamp_column: str = "ingested_at",
) -> int:
    """Insert rows, or update existing ones only when a stored value differs.

    Returns how many rows were inserted or changed. Re-running over identical data writes
    nothing and leaves `stamp_column` untouched. RETURNING provides the count because
    cursor.rowcount is -1 for this statement on PostgreSQL with psycopg.
    """
    if not rows:
        return 0
    dialect = db.get_bind().dialect.name
    insert: Callable[..., Any]
    if dialect == "postgresql":
        insert = pg_insert
    elif dialect == "sqlite":
        insert = sqlite_insert
    else:
        raise NotImplementedError(f"Upsert is not implemented for {dialect}")

    written = 0
    for offset in range(0, len(rows), _CHUNK_SIZE):
        chunk = rows[offset : offset + _CHUNK_SIZE]
        stmt = insert(model).values(list(chunk))
        changed = or_(
            *(
                getattr(model, column).is_distinct_from(getattr(stmt.excluded, column))
                for column in value_columns
            )
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[getattr(model, column) for column in key_columns],
            set_={
                **{column: getattr(stmt.excluded, column) for column in value_columns},
                stamp_column: getattr(stmt.excluded, stamp_column),
            },
            where=changed,
        )
        written += len(db.execute(stmt.returning(getattr(model, key_columns[0]))).all())
    return written
