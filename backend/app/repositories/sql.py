"""A shared SQL layout for local SQLite volumes and remote PostgreSQL databases."""

import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from backend.app.core.errors import ConflictError
from backend.app.core.private_files import private_opener
from backend.app.repositories.base import BaseRepository, check_expected

_SCHEMA = """
CREATE TABLE IF NOT EXISTS lara_documents (
    collection TEXT NOT NULL,
    doc_id TEXT NOT NULL,
    tenant_id TEXT,
    task_id TEXT,
    trace_id TEXT,
    payload TEXT NOT NULL,
    PRIMARY KEY(collection, doc_id)
)
"""
_UPSERT = """
INSERT INTO lara_documents (collection, doc_id, tenant_id, task_id, trace_id, payload)
VALUES (?, ?, ?, ?, ?, ?)
ON CONFLICT(collection, doc_id) DO UPDATE SET
tenant_id=excluded.tenant_id, task_id=excluded.task_id,
trace_id=excluded.trace_id, payload=excluded.payload
"""
_SELECT = "SELECT payload FROM lara_documents WHERE collection=? AND doc_id=?"


class SQLRepository(BaseRepository):
    def __init__(self, *, path: Path | None = None, database_url: str | None = None):
        self.pool = None
        if database_url:
            from psycopg.errors import UniqueViolation
            from psycopg_pool import ConnectionPool

            self.conflict = UniqueViolation
            self.pool = ConnectionPool(database_url, min_size=1, max_size=8, timeout=10, open=True)
        elif path:
            self.path = Path(path)
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            # Pre-create before SQLite opens it so even the first bytes are private.
            with open(self.path, "ab", opener=private_opener):
                pass
            self.conflict = sqlite3.IntegrityError
        else:
            raise ValueError("Supply a database URL or SQLite path")
        with self._connection(write=True) as db:
            db.execute(_SCHEMA)
            for column in ("task_id", "trace_id"):
                db.execute(
                    f"CREATE INDEX IF NOT EXISTS lara_{column} "
                    f"ON lara_documents (collection, tenant_id, {column})"
                )

    @contextmanager
    def _connection(self, write=False):
        if self.pool:
            with self.pool.connection() as db:
                yield db
        else:
            with closing(sqlite3.connect(self.path, timeout=15, isolation_level=None)) as db, db:
                if write:
                    db.execute("BEGIN IMMEDIATE")
                yield db

    def _sql(self, statement):
        return statement.replace("?", "%s") if self.pool else statement

    def _get(self, db, key, lock=False):
        suffix = " FOR UPDATE" if lock and self.pool else ""
        row = db.execute(self._sql(_SELECT + suffix), key).fetchone()
        return json.loads(row[0]) if row else None

    def get(self, collection, doc_id):
        with self._connection() as db:
            return self._get(db, (collection, doc_id))

    def list(self, collection, filters=None):
        filters = filters or {}
        statement = "SELECT payload FROM lara_documents WHERE collection=?"
        args = [collection]
        for column in ("tenant_id", "task_id", "trace_id"):
            if filters.get(column) is not None:
                statement += f" AND {column}=?"
                args.append(filters[column])
        with self._connection() as db:
            docs = (json.loads(row[0]) for row in db.execute(self._sql(statement), args))
            return [doc for doc in docs if all(doc.get(k) == v for k, v in filters.items())]

    def tasks_in(self, states):
        if not states:
            return []
        # Filter in the database so periodic recovery does not send closed cases,
        # including their reports and evidence, back to each application worker.
        status = (
            "(payload::json ->> 'status')" if self.pool else "json_extract(payload, '$.status')"
        )
        slots = ", ".join("?" for _ in states)
        sql = (
            f"SELECT payload FROM lara_documents WHERE collection='tasks' AND {status} IN ({slots})"
        )
        with self._connection() as db:
            return [json.loads(row[0]) for row in db.execute(self._sql(sql), sorted(states))]

    def _commit(self, changes, expected):
        try:
            with self._connection(write=True) as db:
                # Consistent locking order, including across competing approval requests.
                for key, old in sorted(expected.items()):
                    check_expected(self._get(db, key, lock=True), old)
                for key, data in sorted(changes.items()):
                    sql = _UPSERT
                    if key in expected and expected[key] is None:
                        # An absent row has no lock in PostgreSQL. Let the PK enforce create-only.
                        sql = sql.split("ON CONFLICT")[0]
                    db.execute(
                        self._sql(sql),
                        (
                            *key,
                            data.get("tenant_id"),
                            data.get("task_id"),
                            data.get("trace_id"),
                            json.dumps(data, allow_nan=False),
                        ),
                    )
        except self.conflict as exc:
            raise ConflictError("A record was created concurrently. Refresh to continue.") from exc
