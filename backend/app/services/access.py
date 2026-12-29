"""Shared visibility rules for task projections, files, approvals and their audit history."""

from backend.app.core.errors import NotFoundError
from backend.app.services.policy import (
    LEVELS,
    PolicyEngine,
    clearance,
    entitled,
    matches_work,
    read_action,
    valid_subject,
)


def visible(p, task):
    return bool(
        valid_subject(p)
        and task
        and task.get("tenant_id") == p.tenant_id
        and (
            task.get("created_by") == p.principal_id
            or entitled(p, "audit.read.full")
            or ("supervisor" in p.roles and matches_work(p, task))
        )
    )


def require_task(repo, p, task_id):
    task = repo.get("tasks", task_id)
    if not visible(p, task):
        raise NotFoundError("Investigation unavailable")
    return task


def can_read_work(p, task):
    if not visible(p, task) or "auditor" in p.roles:
        return False
    return matches_work(p, task) and clearance(p) >= LEVELS.get(
        task.get("classification", "INTERNAL"), 100
    )


def sources_visible(repo, p, task, cache=None):
    """A decision cache may be shared only within one request for this identity."""
    if not can_read_work(p, task):
        return False
    route = task.get("route")
    if not route:
        return True
    policy = PolicyEngine(repo)
    permissions = cache if cache is not None else {}
    for source in route["permitted_sources"]:
        key = (p.tenant_id, p.principal_id, task["purpose"], source)
        if key not in permissions:
            decision = policy.evaluate(p, read_action(source), source, task["purpose"])
            permissions[key] = decision.decision == "ALLOW"
        if not permissions[key]:
            return False
    return True


def project_task(repo, p, task, *, summary=False, permissions=None):
    # An audit entitlement never grants access to protected source data. If permissions
    # changed after inference, withhold generated derivatives as well as raw evidence.
    view = {**task}
    view.pop("worker_id", None)
    view.pop("model_profile", None)
    view.pop("lease_expires_at", None)
    view.pop("credential_version", None)
    if not sources_visible(repo, p, task, permissions):
        view.update(
            prompt="",
            title="Restricted investigation",
            result=None,
            attachment_ids=[],
            attachments=[],
            route=None,
            plan=None,
            redacted=True,
            error=None,
            incident_id=None,
            inspection_id=None,
            asset_id=None,
        )
    elif summary:
        view.update(
            result=None, route=None, plan=None, prompt="", attachments=[], attachment_ids=[]
        )
    return view


def visible_events(repo, p, events):
    if not valid_subject(p):
        return []
    tasks = {}
    permissions = {}
    result = []
    for e in events:
        if e.get("tenant_id") != p.tenant_id:
            continue
        task_id = e.get("task_id")
        own = e.get("principal_id") == p.principal_id
        if task_id:
            if task_id not in tasks:
                task = repo.get("tasks", task_id)
                tasks[task_id] = (
                    project_task(repo, p, task, summary=True, permissions=permissions)
                    if visible(p, task)
                    else None
                )
            task = tasks[task_id]
            if not task:
                continue
            if task.get("redacted"):
                e = {
                    **e,
                    "resource_id": None,
                    "details": {
                        k: v
                        for k, v in e.get("details", {}).items()
                        if k
                        in {
                            "to_status",
                            "from_status",
                            "agent_id",
                            "version",
                            "model",
                            "provider",
                            "duration_ms",
                            "graph_version",
                            "decision",
                            "status",
                            "attempt",
                        }
                    },
                }
        elif not own and not entitled(p, "audit.read.full"):
            continue
        result.append(e)
    return result
