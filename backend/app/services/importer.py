"""Install a validated workspace and its source index as one versioned snapshot."""

from collections import defaultdict
import json

from backend.app.core.config import ROOT, settings
from backend.app.core.errors import ConflictError, ValidationError
from backend.app.repositories.base import BaseRepository, tenant_key
from backend.app.schemas.workspace import Workspace
from backend.app.services.audit import AuditService, now_iso
from backend.app.services.retrieval import fingerprint
from backend.app.services.policy import scope_key


def _partition(workspace):
    """Never load another department's records into an authorised source response."""
    assets = {a.asset_id: a for a in workspace.assets}
    groups = defaultdict(lambda: defaultdict(list))
    for name in (
        "assets",
        "incidents",
        "inspections",
        "maintenance_history",
        "vendor_contracts",
        "procedures",
    ):
        for row in getattr(workspace, name):
            asset = assets[row.asset_id]
            key = scope_key(asset.project, asset.department)
            record = row.model_dump(mode="json")
            record.update(
                tenant_id=workspace.tenant_id,
                project=asset.project,
                department=asset.department,
                classification="INTERNAL",
            )
            source = name
            if name in {"incidents", "inspections"}:
                record["site"] = asset.site
            if name == "vendor_contracts":
                record.update(
                    classification="CONFIDENTIAL",
                    allowed_roles=["supervisor", "runtime_admin"],
                    purpose_restriction="incident_investigation",
                )
            if name == "procedures":
                source = "sop-" + row.status.lower()
            groups[key][source].append(record)
    return groups


def _sources(workspace, groups):
    documents = {}
    manifests = defaultdict(dict)
    for scope, sources in groups.items():
        asset = sources["assets"][0]
        for name in (
            "assets",
            "incidents",
            "inspections",
            "maintenance_history",
            "vendor_contracts",
            "sop-current",
            "sop-obsolete",
        ):
            rows = sources[name]
            if not rows and name in {"sop-obsolete", "vendor_contracts"}:
                continue
            doc = {
                "tenant_id": workspace.tenant_id,
                "synthetic": workspace.synthetic,
                "project": asset["project"],
                "department": asset["department"],
                "classification": "CONFIDENTIAL" if name == "vendor_contracts" else "INTERNAL",
                "records": rows,
            }
            digest = fingerprint(doc)
            manifests[name][scope] = digest
            documents["sources", tenant_key(workspace.tenant_id, f"{name}@{scope}")] = doc
    return documents, manifests


def prepare(workspace: Workspace):
    groups = _partition(workspace)
    documents, manifests = _sources(workspace, groups)
    # The reference topology is code-owned. Operator imports cannot grant roles,
    # register tools, change relationships or supply agent instructions.
    for kind, field in (("graph_nodes", "node_id"), ("graph_edges", "edge_id")):
        template = ROOT / "data" / "synthetic" / (kind + ".json")
        for template_item in json.loads(template.read_text(encoding="utf-8")):
            item = dict(template_item, tenant_id=workspace.tenant_id, synthetic=workspace.synthetic)
            if kind == "graph_nodes":
                key = item.get("document_key")
                if key and key not in {"attachments", "memory"}:
                    if key.startswith("sop-"):
                        item.pop("revision", None)
                        item.pop("effective_date", None)
                    item["scope_manifests"] = manifests[key]
                item["work_scopes"] = sorted(groups)
            documents[kind, tenant_key(workspace.tenant_id, item[field])] = item
    if settings.LARA_REPOSITORY == "firestore":
        sizes = [
            len(json.dumps(value, ensure_ascii=False).encode()) for value in documents.values()
        ]
        if len(documents) > 420 or max(sizes) > 850000 or sum(sizes) > 7500000:
            raise ValidationError(
                "The snapshot exceeds the Firestore adapter budget. Use SQL or a smaller workspace."
            )
    return documents


def install(repo: BaseRepository, workspace: Workspace, expected_version: int = 0):
    if settings.production and workspace.synthetic:
        raise ValidationError("Synthetic workspaces cannot be installed in production")
    if settings.LARA_REPOSITORY == "memory":
        raise ValidationError("Workspace imports require a persistent repository")
    tenant = workspace.tenant_id
    meta_key = ("graph_meta", tenant_key(tenant, "current"))
    old = repo.get(*meta_key)
    if (old or {}).get("version", 0) != expected_version:
        raise ConflictError(
            "Workspace already exists or changed. Check its version before updating."
        )
    if old and (
        old.get("tenant_id") != tenant or bool(old.get("synthetic")) != workspace.synthetic
    ):
        raise ConflictError("Use separate tenants for synthetic and operational data")
    writes = prepare(workspace)
    # Keep manual availability decisions across imports. The graph version below
    # changes atomically even when only a procedure or a reading changed.
    if old:
        for key, item in writes.items():
            if key[0] in {"graph_nodes", "graph_edges"}:
                previous = repo.get(*key)
                if previous and "enabled" in previous:
                    item["enabled"] = previous["enabled"]
    meta = {
        "tenant_id": tenant,
        "synthetic": workspace.synthetic,
        "version": expected_version + 1,
        "updated_at": now_iso(),
        "format": workspace.format,
        "work_scopes": sorted(
            {scope_key(asset.project, asset.department) for asset in workspace.assets}
        ),
        "manifest_hash": fingerprint(workspace.model_dump(mode="json")),
    }
    writes[meta_key] = meta
    audit = AuditService(repo)
    audit.commit(
        writes,
        {meta_key: old},
        audit.event(
            "WORKSPACE_IMPORTED",
            "system:import",
            tenant_id=tenant,
            action="workspace.import",
            details={
                "version": meta["version"],
                "manifest_hash": meta["manifest_hash"],
                "asset_count": len(workspace.assets),
                "procedure_count": len(workspace.procedures),
                "report_count": len(workspace.incidents) + len(workspace.inspections),
            },
        ),
    )
    return meta
