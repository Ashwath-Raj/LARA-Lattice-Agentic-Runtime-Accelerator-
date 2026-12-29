"""Read only selected, re-authorised source records, with stable provenance."""

import json
from datetime import UTC, date, datetime
from hashlib import sha256
from math import isfinite

from pydantic import BaseModel, Field

from backend.app.core.errors import ConflictError, PolicyDeniedError
from backend.app.repositories.base import get_repository, tenant_key
from backend.app.services.attachments import owned_attachment
from backend.app.services.audit import AuditService, now_iso
from backend.app.services.planning import make_plan
from backend.app.services.policy import (
    LEVELS,
    PolicyEngine,
    clearance,
    matches_work,
    read_action,
    scope_key,
    valid_subject,
)


def fingerprint(data):
    return sha256(
        json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


class EvidenceItem(BaseModel):
    evidence_id: str
    source_id: str
    source_title: str
    source_revision: str
    classification: str
    content: str
    location: str
    relevance_score: float
    retrieved_at: str
    provenance: dict
    context_only: bool = False


class RetrievalResult(BaseModel):
    task_id: str | None
    query: str
    principal_id: str
    tenant_id: str
    permitted_sources: list[str]
    excluded_sources: list[dict]
    evidence: list[EvidenceItem] = Field(default_factory=list)
    ranking_explanation: dict
    retrieved_at: str
    observations: list[dict] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)
    asset_id: str | None = None
    incident_id: str | None = None
    inspection_id: str | None = None
    procedure: dict | None = None


def record_visible(p, row, purpose, classification):
    if row.get("tenant_id", p.tenant_id) != p.tenant_id:
        return False
    if row.get("project") and row["project"] != p.attributes["project"]:
        return False
    if row.get("department") and row["department"] != p.attributes["department"]:
        return False
    if "allowed_roles" in row and not set(p.roles).intersection(row["allowed_roles"]):
        return False
    if row.get("purpose_restriction", purpose) != purpose:
        return False
    return LEVELS.get(row.get("classification", classification), 100) <= min(
        clearance(p), LEVELS[classification]
    )


def _time(row):
    return next(
        (
            row[k]
            for k in ("reported_at", "last_verified", "date", "effective_date", "created_at")
            if row.get(k)
        ),
        None,
    )


def _metric(name):
    return name.replace("_", " ").replace("rms", "RMS")


def _number(value):
    return type(value) in (int, float) and abs(value) <= 1e12 and isfinite(value)


def compare_observations(observation, asset):
    """Compare like-for-like recorded values. Missing units never acquire default thresholds."""
    observed = observation.get("observations", [])
    envelope = asset.get("operating_envelope", {})
    errors, rows = [], []
    if not observed or not envelope:
        return rows, ["The observation or asset operating envelope is missing."]
    seen = set()
    for item in observed[:30]:
        metric, unit = item.get("metric", ""), item.get("unit")
        limit = envelope.get(metric, {})
        value, threshold = item.get("value"), limit.get("review_threshold")
        if (
            not metric
            or not unit
            or unit != limit.get("unit")
            or not (_number(value) and _number(threshold))
        ):
            errors.append(
                f"Confirm the measurement, unit and review threshold for {_metric(metric) or 'the reading'}."
            )
            continue
        try:
            observed_at = datetime.fromisoformat(item["observed_at"])
            if observed_at.tzinfo is None:
                raise ValueError()
        except (KeyError, ValueError, TypeError):
            errors.append(f"A timestamp with a time zone is required for {_metric(metric)}.")
            continue
        key = (metric, observed_at.astimezone(UTC))
        if key in seen:
            errors.append(f"Resolve duplicate readings of {_metric(metric)} at the same time.")
            continue
        seen.add(key)
        rows.append(
            {
                "metric": metric,
                "value": value,
                "unit": unit,
                "threshold": threshold,
                "observed_at": item["observed_at"],
                "above_threshold": value > threshold,
            }
        )
    for metric in envelope.keys() - {row["metric"] for row in rows}:
        errors.append(f"Provide a valid reading for {_metric(metric)}.")
    if len(observed) > 30:
        errors.append("Narrow this report to at most 30 measurements.")
    return rows, errors


def memory_dependencies(repo, p, task):
    """Revalidate recalled context at each new delegation and at the decision boundary."""
    dependencies = {}
    for item in (task.get("result") or {}).get("retrieved_evidence", []):
        if not item["source_id"].startswith("memory:"):
            continue
        key = ("memory", item["location"])
        row = repo.get(*key)
        if (
            not row
            or not matches_work(p, row)
            or row["status"] != "APPROVED"
            or row["asset_id"] != task["asset_id"]
            or datetime.fromisoformat(row["expires_at"]) <= datetime.now(UTC)
            or fingerprint(row) != item["provenance"]["sha256"]
        ):
            raise PolicyDeniedError(
                "Recalled case context expired or changed. Start a fresh investigation."
            )
        dependencies[key] = row
    return dependencies


class DeterministicKnowledgeRetrievalEngine:
    def __init__(self, repo=None, policy_engine=None, audit_service=None):
        self.repo = repo or get_repository()
        self.policy = policy_engine or PolicyEngine(self.repo)
        self.audit = audit_service or AuditService(self.repo)

    def _open(self, p, source_id, purpose, *, task_id=None, trace_id=None, scope=None):
        key = tenant_key(p.tenant_id, source_id)
        node = self.repo.get("graph_nodes", key)
        action = read_action(source_id)
        decision = self.policy.evaluate(
            p, action, source_id, purpose, {"node": node, "task_id": task_id, "delegation": scope}
        )
        allowed = decision.decision == "ALLOW"
        self.audit.record_event(
            "SOURCE_READ_AUTHORIZED" if allowed else "SOURCE_READ_DENIED",
            p.principal_id,
            task_id=task_id,
            trace_id=trace_id,
            tenant_id=p.tenant_id,
            action=action,
            resource_id=source_id if allowed else None,
            policy_decision=decision.decision,
            reason_code=decision.reason_code,
            details={"policy_id": decision.policy_id, "decision_id": decision.decision_id},
        )
        if not allowed:
            raise PolicyDeniedError("Source access changed during retrieval")
        if node["document_key"] in {"attachments", "memory"}:
            return node, {}
        name = node["document_key"]
        manifests = node.get("scope_manifests")
        if manifests is not None:
            scope_id = scope_key(p.attributes["project"], p.attributes["department"])
            name = f"{name}@{scope_id}"
        doc = self.repo.get("sources", tenant_key(p.tenant_id, name))
        if manifests is not None and (not doc or fingerprint(doc) != manifests.get(scope_id)):
            raise ConflictError("The workspace index changed. Resolve the case again.")
        if not doc:
            return node, {}
        if doc.get("tenant_id") != p.tenant_id or not record_visible(
            p, doc, purpose, node["classification"]
        ):
            raise PolicyDeniedError("Source scope does not match the permitted route")
        return node, doc

    def catalogue(self, p, *, purpose=None, q="", pin=None, offset=0, limit=100):
        """Page only the summaries that the current identity can open."""
        out = {}
        term = q.strip().casefold()
        fields = ("incident_id", "asset_id", "inspection_id", "reported_at", "site")
        for key, workflow in (
            ("source:incident-log", "incident_investigation"),
            ("source:inspection-register", "inspection_maintenance"),
        ):
            if purpose and purpose != workflow:
                continue
            if self.policy.evaluate(p, "source.read", key, workflow).decision != "ALLOW":
                continue
            node, doc = self._open(p, key, workflow)
            matches = []
            for row in doc.get("records", []):
                if not record_visible(p, row, workflow, node["classification"]):
                    continue
                report_id = row.get("incident_id") or row.get("inspection_id")
                if term and not any(
                    term in value.casefold() for value in (report_id, row["asset_id"], row["site"])
                ):
                    continue
                summary = {field: row.get(field) for field in fields}
                if pin and report_id == pin:
                    # Keep a revision's original report discoverable on the first page.
                    matches.insert(0, summary)
                elif len(matches) < offset + limit:
                    matches.append(summary)
                if not pin and len(matches) >= offset + limit:
                    break
            out[workflow] = matches[offset : offset + limit]
        return out

    def retrieve(
        self,
        query,
        principal,
        task_id=None,
        purpose="incident_investigation",
        max_results=30,
        *,
        plan=None,
        route=None,
        attachment_ids=(),
        trace_id=None,
        scope=None,
    ):
        from backend.app.services.highways import HighwayResolver

        if not valid_subject(principal):
            raise PolicyDeniedError("Active identity required")
        plan = plan or make_plan(query, purpose=purpose, attachments=bool(attachment_ids))
        resolver = HighwayResolver(self.repo, self.policy)
        route = route or resolver.resolve_routes(principal, task_id or "preview", plan=plan)
        if (
            route["principal_id"] != principal.principal_id
            or route["purpose"] != plan.purpose
            or route["status"] != "RESOLVED"
        ):
            raise PolicyDeniedError("No complete authorised route is available")
        if route["graph_version"] != resolver.get_version(principal)["version"]:
            raise ConflictError("Graph changed before retrieval. Run this request again.")
        result = RetrievalResult(
            task_id=task_id,
            query=query,
            principal_id=principal.principal_id,
            tenant_id=principal.tenant_id,
            permitted_sources=route["permitted_sources"],
            excluded_sources=route["excluded_candidates"],
            retrieved_at=now_iso(),
            ranking_explanation={
                "graph_version": route["graph_version"],
                "route_id": route["route_id"],
            },
            asset_id=plan.asset_id,
            incident_id=plan.incident_id,
            inspection_id=plan.inspection_id,
        )
        chosen = {c["capability"]: c for c in route["selected_paths"]}
        p = principal

        def load(cap):
            path = chosen[cap]["path"]
            node, doc = self._open(
                p, path[-1], plan.purpose, task_id=task_id, trace_id=trace_id, scope=scope
            )
            rows = [
                row
                for row in doc.get("records", [])
                if record_visible(p, row, plan.purpose, node["classification"])
            ]
            return node, doc, rows

        def add(node, row, location, text, *, context_only=False):
            if len(result.evidence) >= min(max_results, 40):
                return
            digest = fingerprint(row)
            source = node["node_id"]
            revision = node.get("revision") or row.get("revision") or digest[:10]
            result.evidence.append(
                EvidenceItem(
                    evidence_id="ev_" + fingerprint([source, location, digest])[:14],
                    source_id=source,
                    source_title=node["name"],
                    source_revision=revision,
                    classification=node["classification"],
                    content=text[:2400],
                    location=location,
                    relevance_score=next(
                        c["score"] for c in chosen.values() if c["path"][-1] == source
                    ),
                    retrieved_at=result.retrieved_at,
                    context_only=context_only,
                    provenance={
                        "record_id": location,
                        "timestamp": _time(row),
                        "sha256": digest,
                        "synthetic": bool(node.get("synthetic")),
                        "route_id": route["route_id"],
                    },
                )
            )

        primary = (
            "incident_research" if plan.purpose == "incident_investigation" else "inspection_record"
        )
        primary_node, _, records = load(primary)
        records = [
            r
            for r in records
            if (not plan.incident_id or r.get("incident_id") == plan.incident_id)
            and (not plan.inspection_id or r.get("inspection_id") == plan.inspection_id)
            and (not plan.asset_id or r.get("asset_id") == plan.asset_id)
        ]
        if not (plan.incident_id or plan.inspection_id or plan.asset_id) or len(records) != 1:
            result.issues.append(
                "Select a single matching incident or inspected asset from the workspace."
            )
            return result
        record = records[0]
        result.asset_id = record["asset_id"]
        result.incident_id = record.get("incident_id")
        result.inspection_id = record.get("inspection_id")
        location = result.incident_id or result.inspection_id
        facts = [
            f"{_metric(row.get('metric', ''))} {row.get('value', '?')} {row.get('unit', '?')} at {row.get('observed_at', '?')}"
            for row in record.get("observations", [])[:30]
        ]
        add(
            primary_node,
            record,
            location,
            f"{result.asset_id} · {record['summary']} " + ". ".join(facts),
        )
        asset_node, _, rows = load("asset_context")
        assets = [row for row in rows if row.get("asset_id") == result.asset_id]
        if len(assets) != 1:
            result.issues.append("No unique authorised asset record matches the report.")
            return result
        asset = assets[0]
        limits = [
            f"{_metric(k)} {v.get('review_threshold', '?')} {v.get('unit', '?')}"
            for k, v in asset.get("operating_envelope", {}).items()
        ]
        add(
            asset_node,
            asset,
            result.asset_id,
            f"{asset['site']} · {asset['asset_type'].replace('_', ' ')}. "
            + "Review thresholds: "
            + ", ".join(limits),
        )
        result.observations, errors = compare_observations(record, asset)
        result.issues.extend(errors)
        if asset.get("site") != record.get("site"):
            result.issues.append("The asset and report identify different sites.")
        sop_node, sop, procedures = load("procedure_check")
        # A provisioned workspace can supply a different current SOP for every asset.
        # Its document and all revision metadata have already matched the graph digest.
        if "scope_manifests" in sop_node:
            applicable = [
                doc
                for doc in procedures
                if doc["asset_id"] == result.asset_id and doc["status"] == "CURRENT"
            ]
            if len(applicable) != 1:
                result.issues.append("A single current procedure for this asset is required.")
                return result
            sop = applicable[0]
            sop_node = {
                **sop_node,
                "revision": sop["revision"],
                "effective_date": sop["effective_date"],
            }
        current = (
            sop.get("status") == "CURRENT"
            and sop.get("asset_id") == result.asset_id
            and sop.get("revision") == sop_node.get("revision")
            and sop.get("content")
            and sop.get("effective_date") == sop_node.get("effective_date")
        )
        try:
            current = (
                current and date.fromisoformat(sop["effective_date"]) <= datetime.now(UTC).date()
            )
        except (ValueError, KeyError, TypeError):
            current = False
        if current:
            result.procedure = {
                k: sop[k] for k in ("document_id", "revision", "status", "effective_date")
            }
            add(sop_node, sop, sop["document_id"], sop["content"])
        else:
            result.issues.append(
                "A current procedure with a matching revision and effective date is required."
            )
        history_node, history, rows = load("maintenance_history")
        if "records" not in history:
            result.issues.append("Maintenance history is unavailable.")
        for row in sorted(rows, key=lambda r: r["date"], reverse=True):
            if row["asset_id"] == result.asset_id:
                add(
                    history_node,
                    row,
                    row["record_id"],
                    f"{row['date']} · {row['summary']} {row['outcome'].replace('_', ' ').lower()}.",
                )
                if len(result.evidence) >= 10:
                    break
        if "inspection_record" in chosen and primary != "inspection_record":
            node, _, rows = load("inspection_record")
            for row in rows:
                if row["asset_id"] == result.asset_id:
                    add(node, row, row["inspection_id"], row["summary"], context_only=True)
                    break
        if "commercial_context" in chosen:
            node, _, rows = load("commercial_context")
            for row in rows:
                if row["asset_id"] == result.asset_id:
                    add(
                        node,
                        row,
                        row["contract_id"],
                        f"{row['vendor']} · {row['terms_summary']}",
                        context_only=True,
                    )
        if attachment_ids and "attachments" in chosen:
            node, _, _ = load("attachments")
            for file_id in attachment_ids:
                meta = owned_attachment(self.repo, p, file_id)
                excerpt = meta["excerpt"] or "Reference only. No text was extracted."
                add(node, meta, file_id, f"{meta['filename']} · {excerpt}", context_only=True)
        if "reviewed_memory" in chosen:
            node, _, _ = load("reviewed_memory")
            rows = self.repo.list(
                "memory",
                {"tenant_id": p.tenant_id, "asset_id": result.asset_id, "status": "APPROVED"},
            )
            # An expired or out-of-scope summary cannot displace an eligible one.
            now = datetime.now(UTC)
            eligible = (
                row
                for row in rows
                if matches_work(p, row)
                and row["classification"] == "INTERNAL"
                and datetime.fromisoformat(row["expires_at"]) > now
            )
            for row in sorted(
                eligible, key=lambda x: (x["created_at"], x["memory_id"]), reverse=True
            )[:3]:
                add(node, row, row["memory_id"], row["summary"], context_only=True)
        self.audit.record_event(
            "EVIDENCE_ASSEMBLED",
            p.principal_id,
            task_id=task_id,
            trace_id=trace_id,
            tenant_id=p.tenant_id,
            action="evidence.assemble",
            details={
                "evidence": [
                    {
                        "evidence_id": e.evidence_id,
                        "source": e.source_id,
                        "revision": e.source_revision,
                        "sha256": e.provenance["sha256"],
                    }
                    for e in result.evidence
                ],
                "issues": len(result.issues),
                "route_id": route["route_id"],
            },
        )
        return result
