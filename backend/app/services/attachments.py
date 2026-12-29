"""Only scoped documents can enter an investigation. Excerpts remain untrusted."""

import json
import os
import re
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

from backend.app.adapters.storage import get_storage_adapter
from backend.app.core.errors import NotFoundError, StorageError, ValidationError
from backend.app.services.policy import valid_subject


def filename(name):
    base = (name or "attachment").replace("\\", "/").split("/")[-1]
    return re.sub(r'["\x00-\x1f\x7f]', "_", base).strip(". ")[:140] or "attachment"


def inspect(content: bytes, mime: str) -> dict:
    if not content:
        raise ValidationError("Empty files cannot be used as evidence")
    magic = {
        "image/jpeg": b"\xff\xd8\xff",
        "image/png": b"\x89PNG\r\n\x1a\n",
        "application/pdf": b"%PDF-",
    }
    if mime in magic and not content.startswith(magic[mime]):
        raise ValidationError("File signature does not match its declared type")
    if mime.startswith("image/"):
        return {"extraction": "reference_only", "excerpt": ""}
    if mime == "application/pdf":
        # No provider credentials or writable application paths are needed for text extraction.
        try:
            parsed = subprocess.run(
                [sys.executable, "-I", str(Path(__file__).with_name("pdf_text.py"))],
                input=content,
                capture_output=True,
                check=True,
                timeout=12,
                env={key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ},
            )
            text = parsed.stdout.decode("utf-8")
        except (subprocess.SubprocessError, UnicodeError, OSError):
            raise ValidationError(
                "Unable to read PDF. Use an unlocked, text-based report."
            ) from None
    else:
        try:
            text = content.decode("utf-8-sig")
            if "\x00" in text:
                raise ValueError()
            if mime == "application/json":
                json.loads(text)
        except (ValueError, RecursionError):
            raise ValidationError("Use UTF-8 text or valid JSON") from None
    excerpt = " ".join(text.split())[:2400]
    return {"extraction": "text_excerpt" if excerpt else "reference_only", "excerpt": excerpt}


def owned_attachment(repo, principal, file_id):
    meta = repo.get("files", file_id)
    if (
        not meta
        or not valid_subject(principal)
        or meta.get("tenant_id") != principal.tenant_id
        or meta.get("uploaded_by") != principal.principal_id
        or meta.get("project") != principal.attributes["project"]
        or meta.get("department") != principal.attributes["department"]
    ):
        raise NotFoundError("Attachment unavailable")
    return meta


def read_attachment(meta):
    data, _ = get_storage_adapter().download_file(meta["file_id"])
    if len(data) != meta["size_bytes"] or sha256(data).hexdigest() != meta["sha256"]:
        raise StorageError(
            "Attachment failed its integrity check",
            code="ATTACHMENT_INTEGRITY_ERROR",
            status_code=503,
        )
    return data


def public_file(meta):
    return {
        k: meta[k]
        for k in (
            "file_id",
            "filename",
            "size_bytes",
            "content_type",
            "created_at",
            "sha256",
            "extraction",
            "uploaded_by",
        )
    }
