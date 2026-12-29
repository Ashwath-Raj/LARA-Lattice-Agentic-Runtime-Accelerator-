"""Pilot measurements computed from recorded milestones, never from estimated savings."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import median

from pydantic import BaseModel

from backend.app.services.access import visible


class AttemptMeasures(BaseModel):
    task_id: str
    trace_id: str
    created_at: str
    status: str
    purpose: str
    attempt: int
    synthetic: bool
    evidence_ms: int | None
    package_ms: int | None
    review_ms: int | None
    corrections: int
    feedback: int
    policy_blocked: bool
    model_requests: int
    model_completions: int
    reported_usage_count: int
    input_tokens: int
    output_tokens: int
    inference_ms: int | None


class Timing(BaseModel):
    samples: int
    median_ms: float | None


class PilotMeasures(BaseModel):
    as_of: str
    days: int
    attempts: int
    synthetic_attempts: int
    evidence: Timing
    package: Timing
    review: Timing
    corrections: int
    feedback: int
    policy_blocked_attempts: int
    model_requests: int
    model_completions: int
    reported_usage_count: int
    input_tokens: int
    output_tokens: int
    rows: list[AttemptMeasures]


def elapsed(start: str | None, end: str | None) -> int | None:
    if not start or not end:
        return None
    difference = datetime.fromisoformat(end) - datetime.fromisoformat(start)
    return round(difference.total_seconds() * 1000) if difference >= timedelta(0) else None


def measure(task, events) -> AttemptMeasures:
    times = {}
    corrections = feedback = requested = completed = reported = 0
    tokens_in = tokens_out = 0
    durations = []
    blocked = task["status"] == "BLOCKED_POLICY"
    for event in events:
        if event.get("task_id") != task["task_id"] or event.get("trace_id") != task["trace_id"]:
            continue
        kind = event["event_type"]
        time = event["timestamp"]
        times[kind] = min(time, times.get(kind, time))
        details = event.get("details") or {}
        if kind == "REVIEWER_FEEDBACK":
            feedback += 1
            corrections += int(details.get("kind") == "CORRECTION")
        if event.get("policy_decision") == "DENY" or kind in {
            "SANDBOX_EXECUTION_DENIED",
            "APPROVAL_DENIED",
            "SOURCE_READ_DENIED",
            "TOOL_DENIED",
        }:
            blocked = True
        if kind == "MODEL_REQUESTED":
            requested += 1
        if kind == "MODEL_COMPLETED":
            completed += 1
            if isinstance(details.get("duration_ms"), int):
                durations.append(details["duration_ms"])
            usage = details.get("usage") or {}
            if all(
                isinstance(usage.get(key), int) and usage[key] >= 0
                for key in ("input_tokens", "output_tokens")
            ):
                reported += 1
                tokens_in += usage["input_tokens"]
                tokens_out += usage["output_tokens"]
    return AttemptMeasures(
        task_id=task["task_id"],
        trace_id=task["trace_id"],
        created_at=task["created_at"],
        purpose=task["purpose"],
        status=task["status"],
        attempt=task["attempt"],
        synthetic=task["synthetic"],
        evidence_ms=elapsed(task["created_at"], times.get("EVIDENCE_ASSEMBLED")),
        package_ms=elapsed(task["created_at"], times.get("WORK_PACKAGE_PREPARED")),
        review_ms=elapsed(times.get("APPROVAL_REQUESTED"), times.get("APPROVAL_DECIDED")),
        corrections=corrections,
        feedback=feedback,
        policy_blocked=blocked,
        model_requests=requested,
        model_completions=completed,
        reported_usage_count=reported,
        input_tokens=tokens_in,
        output_tokens=tokens_out,
        inference_ms=sum(durations) if durations else None,
    )


def timing(values) -> Timing:
    samples = [value for value in values if value is not None]
    return Timing(samples=len(samples), median_ms=median(samples) if samples else None)


def report(repo, principal, *, days, purpose, task_id, offset, limit) -> PilotMeasures:
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    filters = {"tenant_id": principal.tenant_id}
    if task_id:
        filters["task_id"] = task_id
    # Only metadata already available to this identity may contribute to the denominator.
    tasks = {
        task["task_id"]: task
        for task in repo.list("tasks", filters)
        if visible(principal, task)
        and (not purpose or task["purpose"] == purpose)
        and (task_id or since <= datetime.fromisoformat(task["created_at"]) <= now)
    }
    by_task = defaultdict(list)
    if tasks:
        for event in repo.list("audit_events", filters):
            if event.get("task_id") in tasks:
                by_task[event["task_id"]].append(event)
    rows = [measure(task, by_task[key]) for key, task in tasks.items()]
    rows.sort(key=lambda row: row.created_at, reverse=True)
    return PilotMeasures(
        as_of=now.isoformat(),
        days=days,
        attempts=len(rows),
        synthetic_attempts=sum(row.synthetic for row in rows),
        evidence=timing(row.evidence_ms for row in rows),
        package=timing(row.package_ms for row in rows),
        review=timing(row.review_ms for row in rows),
        corrections=sum(row.corrections for row in rows),
        feedback=sum(row.feedback for row in rows),
        policy_blocked_attempts=sum(row.policy_blocked for row in rows),
        model_requests=sum(row.model_requests for row in rows),
        model_completions=sum(row.model_completions for row in rows),
        reported_usage_count=sum(row.reported_usage_count for row in rows),
        input_tokens=sum(row.input_tokens for row in rows),
        output_tokens=sum(row.output_tokens for row in rows),
        rows=rows[offset : offset + limit],
    )
