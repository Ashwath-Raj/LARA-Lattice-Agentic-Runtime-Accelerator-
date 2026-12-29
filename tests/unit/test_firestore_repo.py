from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from backend.app.core.config import Settings
from backend.app.core.errors import NotFoundError
from backend.app.repositories.base import FirestoreRepository


@pytest.fixture
def store():
    # Exercise the adapter's document mapping without credentials or an SDK import.
    instance = FirestoreRepository.__new__(FirestoreRepository)
    instance.db = MagicMock()
    return instance


def test_firestore_doc_ref_replaces_colons(store):
    store._doc_ref("sources", "tenant|source:assets")
    store.db.collection.return_value.document.assert_called_once_with("tenant|source__assets")
    with pytest.raises(NotFoundError):
        store._doc_ref("sources", "a/b")


def test_firestore_get_and_missing(store):
    snapshot = store.db.collection.return_value.document.return_value.get.return_value
    snapshot.exists = True
    snapshot.to_dict.return_value = {"example": 1}
    assert store.get("sources", "a") == {"example": 1}
    snapshot.exists = False
    assert store.get("sources", "a") is None


def test_firestore_filtered_reads_and_atomic_writes(store, monkeypatch):
    firestore = pytest.importorskip(
        "google.cloud.firestore", reason="Optional Google driver profile"
    )
    query = store.db.collection.return_value
    query.where.return_value.stream.return_value = [MagicMock(to_dict=lambda: {"id": "abc"})]
    assert store.list("tasks", {"tenant_id": "a"}) == [{"id": "abc"}]
    monkeypatch.setattr(firestore, "transactional", lambda operation: operation)
    snapshot = query.document.return_value.get.return_value
    snapshot.exists = False
    store.commit({("tasks", "t"): {"tenant_id": "a"}}, {("tasks", "t"): None})
    tx = store.db.transaction.return_value
    tx.set.assert_called_once_with(query.document.return_value, {"tenant_id": "a"})


def test_cloud_selection_is_explicit():
    params = dict(
        _env_file=None,
        ENVIRONMENT="production",
        SECRET_KEY="b" * 48,
        COOKIE_SECURE=True,
        LARA_DEMO=False,
        LARA_MODEL_PROVIDER="rules",
        GOOGLE_CLOUD_PROJECT=None,
    )
    assert Settings(**params, LARA_REPOSITORY="sqlite").LARA_REPOSITORY == "sqlite"
    with pytest.raises(ValidationError):
        Settings(**params, LARA_REPOSITORY="firestore")
