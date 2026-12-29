from hashlib import sha256
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Response, UploadFile

from backend.app.adapters.storage import get_storage_adapter
from backend.app.core.config import settings
from backend.app.core.dependencies import get_current_principal
from backend.app.core.errors import NotFoundError, PolicyDeniedError, ValidationError
from backend.app.domain.models import Principal
from backend.app.repositories.base import get_repository
from backend.app.schemas.work import Attachment
from backend.app.services.access import project_task, require_task
from backend.app.services.attachments import (
    filename,
    inspect,
    owned_attachment,
    public_file,
    read_attachment,
)
from backend.app.services.audit import AuditService, now_iso
from backend.app.services.policy import PolicyEngine, matches_work

router = APIRouter(prefix="/files", tags=["files"])
repo = get_repository()
audit = AuditService(repo)


@router.post("/upload", status_code=201, response_model=Attachment)
def upload_file(
    file: UploadFile = File(...), principal: Principal = Depends(get_current_principal)
):
    gate = PolicyEngine(repo).evaluate(
        principal, "file.upload", "file:new", "inspection_maintenance"
    )
    if gate.decision != "ALLOW":
        raise PolicyDeniedError("Upload requires an operational identity")
    mime = (file.content_type or "").split(";")[0]
    if mime not in settings.ALLOWED_UPLOAD_MIME_TYPES:
        raise ValidationError("Use PDF, TXT, Markdown, JSON, JPEG or PNG")
    content = file.file.read(settings.MAX_UPLOAD_SIZE_BYTES + 1)
    if len(content) > settings.MAX_UPLOAD_SIZE_BYTES:
        raise ValidationError("Attachment exceeds the upload limit")
    name = filename(file.filename)
    file_id = f"fil_{uuid4().hex}"
    meta = {
        "file_id": file_id,
        "filename": name,
        "content_type": mime,
        "size_bytes": len(content),
        "sha256": sha256(content).hexdigest(),
        "uploaded_by": principal.principal_id,
        "project": principal.attributes["project"],
        "department": principal.attributes["department"],
        "tenant_id": principal.tenant_id,
        "created_at": now_iso(),
        **inspect(content, mime),
    }
    meta["storage_uri"] = get_storage_adapter().upload_file(file_id, content, mime, name)
    key = ("files", file_id)
    audit.commit(
        {key: meta},
        {key: None},
        audit.event(
            "ATTACHMENT_STORED",
            principal.principal_id,
            tenant_id=principal.tenant_id,
            action="file.upload",
            resource_id=file_id,
            policy_decision=gate.decision,
            details={"size_bytes": len(content), "sha256": meta["sha256"]},
        ),
    )
    return public_file(meta)


@router.get(
    "/{file_id}/download",
    response_class=Response,
    responses={
        200: {
            "description": "Integrity-checked private attachment",
            "content": {
                mime: {"schema": {"type": "string", "format": "binary"}}
                for mime in settings.ALLOWED_UPLOAD_MIME_TYPES
            },
        }
    },
)
def download_file(
    file_id: str, task_id: str | None = None, principal: Principal = Depends(get_current_principal)
):
    if task_id:
        task = require_task(repo, principal, task_id)
        if project_task(repo, principal, task).get("redacted") or file_id not in task.get(
            "attachment_ids", []
        ):
            raise NotFoundError("Attachment unavailable")
        meta = repo.get("files", file_id)
        if (
            not meta
            or not matches_work(principal, meta)
            or meta.get("uploaded_by") != task["created_by"]
        ):
            raise NotFoundError("Attachment unavailable")
    else:
        meta = owned_attachment(repo, principal, file_id)
    data = read_attachment(meta)
    audit.record_event(
        "ATTACHMENT_DOWNLOADED",
        principal.principal_id,
        tenant_id=principal.tenant_id,
        task_id=task_id,
        trace_id=task["trace_id"] if task_id else None,
        resource_id=file_id,
        action="file.read",
        policy_decision="ALLOW",
    )
    return Response(
        data,
        media_type=meta["content_type"],
        headers={
            "Content-Disposition": "attachment; filename*=UTF-8''"
            + quote(meta["filename"], safe=""),
            "X-Content-Type-Options": "nosniff",
        },
    )
