"""Exercise real SQL transactions and the S3 SDK without a deployment or credentials."""

import io
import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from backend.app.adapters.storage import S3StorageAdapter
from backend.app.core.config import settings
from backend.app.core.errors import ConflictError, StorageError
from backend.app.repositories.sql import SQLRepository


@pytest.fixture(scope="module")
def postgres_socket():
    if os.getenv("LARA_TEST_POSTGRES") != "1":
        pytest.skip("Set LARA_TEST_POSTGRES=1 to run a disposable PostgreSQL cluster")
    # No shared service, database URL, TCP listener or workstation connection profile.
    initdb = shutil.which("initdb")
    if not initdb:
        initdb = str(max(Path("/usr/lib/postgresql").glob("*/bin/initdb"), default=""))
    if not initdb:
        pytest.fail("Install PostgreSQL server tools or add their bin directory to PATH")
    pg_ctl = Path(initdb).with_name("pg_ctl")
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="lara-pg-") as socket:
        data = Path(socket) / "data"
        subprocess.run(
            [initdb, "-D", data, "--auth-local=peer", "--auth-host=reject", "--encoding=UTF8"],
            check=True,
            timeout=45,
        )
        control = [pg_ctl, "-D", data, "-w", "-t", "45"]
        subprocess.run(
            [*control, "-l", Path(socket) / "server.log", "-o", f"-h '' -k {socket}", "start"],
            check=True,
            timeout=60,
        )
        try:
            yield socket
        finally:
            subprocess.run([*control, "-m", "fast", "stop"], check=True, timeout=60)


@pytest.fixture(params=["sqlite", "postgres"])
def store(request, tmp_path, monkeypatch):
    if request.param == "sqlite":
        yield SQLRepository(path=tmp_path / "documents.db")
        return
    for name in list(os.environ):
        if name.startswith("PG"):
            monkeypatch.delenv(name)
    socket = request.getfixturevalue("postgres_socket")
    repo = SQLRepository(database_url=f"host={socket} dbname=postgres")
    try:
        yield repo
    finally:
        repo.pool.close()


def test_competing_decisions_commit_exactly_one_matching_event(store):
    pending = {"status": "AWAITING_APPROVAL", "tenant_id": "demo", "task_id": "case-1"}
    key = ("tasks", "case-1")
    store.commit({key: pending}, {key: None})
    barrier = Barrier(2, timeout=10)

    def decide(status):
        snapshot = store.get(*key)
        barrier.wait()
        updated = {**snapshot, "status": status}
        try:
            store.commit({key: updated, ("audit_events", status): updated}, {key: snapshot})
        except ConflictError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as workers:
        assert sum(workers.map(decide, ["COMPLETED", "CANCELLED"])) == 1
    saved = store.get(*key)
    assert saved["status"] in {"COMPLETED", "CANCELLED"}
    assert store.list("audit_events", {"task_id": "case-1", "tenant_id": "demo"}) == [saved]
    assert store.list("audit_events", {"tenant_id": "other"}) == []
    assert store.tasks_in({"AWAITING_APPROVAL"}) == []
    assert store.tasks_in({"COMPLETED", "CANCELLED"}) == [saved]


def test_failed_batch_rolls_back_prior_writes_and_allows_retry(store):
    first = ("approvals", "draft-2")
    second = ("tasks", "case-2")
    with pytest.raises(ValueError):
        store.commit({first: {"status": "PENDING"}, second: {"reading": float("nan")}})
    assert store.get(*first) is None
    store.commit({first: {"status": "PENDING"}, second: {"reading": 7.2}}, {first: None})
    assert store.get(*second) == {"reading": 7.2}


def test_s3_attachment_request_and_response_contract(monkeypatch):
    pytest.importorskip("boto3")
    from botocore.stub import Stubber

    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "synthetic")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "synthetic")
    monkeypatch.setattr(settings, "S3_BUCKET", "lara-test")
    monkeypatch.setattr(settings, "S3_ENDPOINT_URL", "http://127.0.0.1:1")
    monkeypatch.setattr(settings, "S3_REGION", "us-east-1")
    adapter = S3StorageAdapter()
    target = {"Bucket": "lara-test", "Key": "attachments/file-1"}
    body = io.BytesIO(b"field note")
    with Stubber(adapter.client) as stub:
        stub.add_response(
            "put_object", {}, {**target, "Body": b"field note", "ContentType": "text/plain"}
        )
        stub.add_response("get_object", {"Body": body, "ContentType": "text/plain"}, target)
        stub.add_client_error(
            "get_object", "NoSuchKey", http_status_code=404, expected_params=target
        )
        uri = adapter.upload_file("file-1", b"field note", "text/plain", "note.txt")
        assert uri == "s3://lara-test/attachments/file-1"
        assert adapter.download_file("file-1") == (b"field note", "text/plain")
        assert body.closed
        with pytest.raises(StorageError):
            adapter.download_file("file-1")
        stub.assert_no_pending_responses()
