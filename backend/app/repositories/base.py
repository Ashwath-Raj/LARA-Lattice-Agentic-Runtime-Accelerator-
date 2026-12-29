"""Document storage with atomic state changes and append-only event records."""

from __future__ import annotations

from abc import ABC, abstractmethod
from copy import deepcopy
from threading import RLock
from typing import Any

from backend.app.core.config import settings
from backend.app.core.errors import ConflictError, NotFoundError

Document = dict[str, Any]
Key = tuple[str, str]
Changes = dict[Key, Document]
Checks = dict[Key, Document | None]


def tenant_key(tenant_id: str, item: str) -> str:
    """Namespace shared catalogue IDs. Preserve the original demo document keys."""
    if not tenant_id or not item or "|" in tenant_id or "|" in item:
        raise ValueError("Invalid tenant or document key")
    return item if tenant_id == "demo-enterprise" else f"{tenant_id}|{item}"


def check_expected(actual: Document | None, expected: Document | None):
    if actual != expected:
        raise ConflictError("The record changed. Refresh before trying again.", "STALE_RECORD")


class BaseRepository(ABC):
    @abstractmethod
    def get(self, collection: str, doc_id: str) -> Document | None: ...

    @abstractmethod
    def list(self, collection: str, filters: Document | None = None) -> list[Document]: ...

    def tasks_in(self, states: set[str]) -> list[Document]:
        return [task for task in self.list("tasks") if task.get("status") in states]

    @abstractmethod
    def _commit(self, changes: Changes, expected: Checks) -> None: ...

    def commit(self, changes: Changes, expected: Checks | None = None) -> None:
        """Compare snapshots then write as a unit. None requires an absent record."""
        checks = dict(expected or {})
        for key in changes:
            if key[0] in {"audit_events", "agent_versions", "maintenance_requests"}:
                checks[key] = None
        self._commit(changes, checks)

    def set(self, collection: str, doc_id: str, data: Document) -> None:
        self.commit({(collection, doc_id): data})

    def update(self, collection: str, doc_id: str, updates: Document) -> None:
        old = self.get(collection, doc_id)
        if old is None:
            raise NotFoundError("Cannot update a missing record")
        key = (collection, doc_id)
        self.commit({key: {**old, **updates}}, {key: old})


class InMemoryRepository(BaseRepository):
    def __init__(self, seed: bool = True):
        if settings.production:
            raise RuntimeError("In-memory storage is disabled in production")
        self._storage: dict[str, dict[str, Document]] = {}
        self._lock = RLock()
        if seed:
            from backend.app.repositories.seed import seed_demo

            seed_demo(self)

    def get(self, collection, doc_id):
        with self._lock:
            return deepcopy(self._storage.get(collection, {}).get(doc_id))

    def list(self, collection, filters=None):
        with self._lock:
            return [
                deepcopy(d)
                for d in self._storage.get(collection, {}).values()
                if all(d.get(k) == v for k, v in (filters or {}).items())
            ]

    def _commit(self, changes, expected):
        with self._lock:
            for key, old in expected.items():
                check_expected(self.get(*key), old)
            for (collection, doc_id), data in deepcopy(changes).items():
                self._storage.setdefault(collection, {})[doc_id] = data


class FirestoreRepository(BaseRepository):
    def __init__(self, project: str, database: str = "(default)"):
        from google.cloud import firestore

        self.db = firestore.Client(project=project, database=database)

    def _doc_ref(self, collection, doc_id):
        if not doc_id or "/" in doc_id or doc_id in {".", ".."}:
            raise NotFoundError("Invalid document ID")
        return self.db.collection(collection).document(doc_id.replace(":", "__"))

    def get(self, collection, doc_id):
        doc = self._doc_ref(collection, doc_id).get()
        return doc.to_dict() if doc.exists else None

    def list(self, collection, filters=None):
        from google.cloud.firestore_v1.base_query import FieldFilter

        query = self.db.collection(collection)
        for key, value in (filters or {}).items():
            query = query.where(filter=FieldFilter(key, "==", value))
        return [doc.to_dict() for doc in query.stream()]

    def tasks_in(self, states):
        from google.cloud.firestore_v1.base_query import FieldFilter

        query = self.db.collection("tasks").where(
            filter=FieldFilter("status", "in", sorted(states))
        )
        return [doc.to_dict() for doc in query.stream()]

    def _commit(self, changes, expected):
        from google.cloud import firestore

        @firestore.transactional
        def apply(tx):
            for key, old in expected.items():
                snapshot = self._doc_ref(*key).get(transaction=tx)
                check_expected(snapshot.to_dict() if snapshot.exists else None, old)
            for key, data in changes.items():
                tx.set(self._doc_ref(*key), data)

        apply(self.db.transaction())


_repo_instance: BaseRepository | None = None
_repo_lock = RLock()


def get_repository() -> BaseRepository:
    global _repo_instance
    with _repo_lock:
        if _repo_instance is not None:
            return _repo_instance
        from backend.app.repositories.seed import seed_demo
        from backend.app.repositories.sql import SQLRepository

        settings.require_drivers()
        match settings.LARA_REPOSITORY:
            case "memory":
                repo = InMemoryRepository(seed=False)
            case "firestore":
                repo = FirestoreRepository(
                    settings.GOOGLE_CLOUD_PROJECT, settings.FIRESTORE_DATABASE
                )
            case "postgres":
                repo = SQLRepository(database_url=settings.DATABASE_URL)
            case "sqlite":
                repo = SQLRepository(path=settings.LARA_DATA_DIR / "lara.sqlite3")
            case _:
                raise RuntimeError("Unknown repository")
        if settings.LARA_DEMO:
            seed_demo(repo)
        _repo_instance = repo
        return repo
