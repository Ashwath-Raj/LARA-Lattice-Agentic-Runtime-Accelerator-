import os

import pytest

from backend.app.core.config import settings


def upload(client, content=b"simple synthetic field note", mime="text/plain", name="report.txt"):
    return client.post("/api/v1/files/upload", files={"file": (name, content, mime)})


def test_file_upload_and_download(client, login, tmp_path):
    login()
    reply = upload(client, name="../report.txt")
    assert reply.status_code == 201
    info = reply.json()
    assert "storage_uri" not in info and "excerpt" not in info
    assert info["filename"] == "report.txt" and info["extraction"] == "text_excerpt"
    path = tmp_path / "uploads" / info["file_id"]
    if os.name == "posix":
        assert path.stat().st_mode & 0o777 == 0o600
    url = "/api/v1/files/" + info["file_id"] + "/download"
    downloaded = client.get(url)
    assert downloaded.content == b"simple synthetic field note"
    assert downloaded.headers["content-disposition"].startswith("attachment")
    # Both a truncated object and a same-length replacement must be withheld.
    for changed in (b"modified", b"X" * len(downloaded.content)):
        path.write_bytes(changed)
        failed = client.get(url)
        assert failed.status_code == 503
        assert failed.json()["error"]["code"] == "ATTACHMENT_INTEGRITY_ERROR"
        assert "content-disposition" not in failed.headers
        assert changed not in failed.content


@pytest.mark.parametrize(
    ("mime", "data"),
    [
        ("text/html", b"<html>"),
        ("image/png", b"text"),
        ("application/json", b"{"),
        ("application/pdf", b"not pdf"),
        ("text/plain", b""),
    ],
)
def test_file_upload_rejects_unsupported_or_invalid_data(client, login, mime, data):
    login()
    assert upload(client, data, mime).status_code == 422


def test_file_upload_rejected_oversized(client, login, monkeypatch):
    login()
    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_BYTES", 1024)
    assert upload(client, b"a" * 1025).status_code == 422
    assert upload(client, b"a" * 70000).status_code == 413


def test_file_download_ownership_and_tenant_isolation(client, login, repo):
    login()
    meta = upload(client).json()
    url = "/api/v1/files/" + meta["file_id"] + "/download"
    login("supervisor")
    assert client.get(url).status_code == 404
    login()
    repo.update("files", meta["file_id"], {"tenant_id": "foreign"})
    assert client.get(url).status_code == 404
    assert client.get("/api/v1/files/nonexistent/download").status_code == 404
