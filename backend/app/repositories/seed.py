"""Load the synthetic workspace once, without replacing operational records on restart."""

import json
from datetime import datetime, timezone

from backend.app.core.config import ROOT, settings
from backend.app.core.errors import ConflictError
from backend.app.core.security import hash_password
from backend.app.repositories.base import BaseRepository, Changes

DEMO_TENANT = "demo-enterprise"
SEED_VERSION = "2.1.0"


def seed_demo(repo: BaseRepository):
    if settings.production:
        raise RuntimeError("Synthetic data is disabled in production")
    marker = ("demo_seed", "status")
    current = repo.get(*marker)
    path = ROOT / "data" / "synthetic"

    def read(name):
        return json.loads((path / f"{name}.json").read_text(encoding="utf-8"))

    now = datetime.now(timezone.utc).isoformat()
    meta = repo.get("graph_meta", "current")
    if meta and meta.get("tenant_id") != DEMO_TENANT:
        raise RuntimeError("Use a separate database for synthetic data")
    if current and current.get("seed_version") == SEED_VERSION:
        # Existing demos acquire the optional route only on explicit activation.
        # Never replace manually managed availability or change pending tasks at startup.
        if meta and not settings.GOBOXD_KILL_SWITCH:
            additions = {}
            for kind, field, key in (
                ("graph_nodes", "node_id", "tool:goboxd-sandbox"),
                ("graph_edges", "edge_id", "edge:registered-check"),
            ):
                if repo.get(kind, key) is None:
                    additions[kind, key] = next(item for item in read(kind) if item[field] == key)
            if additions:
                graph = ("graph_meta", "current")
                repo.commit(
                    {
                        **additions,
                        graph: {**meta, "version": meta["version"] + 1, "updated_at": now},
                    },
                    {**dict.fromkeys(additions), graph: meta},
                )
        return
    changes: Changes = {}
    checks = {marker: current, ("graph_meta", "current"): meta}
    for p in read("users")["principals"]:
        key = ("principals", p["principal_id"])
        if not repo.get(*key):
            changes[key] = {
                **p,
                "tenant_id": DEMO_TENANT,
                "synthetic": True,
                "password_hash": hash_password(settings.DEMO_PASSWORD),
            }
            checks[key] = None
    for collection, id_field in (("graph_nodes", "node_id"), ("graph_edges", "edge_id")):
        for doc in read(collection):
            changes[collection, doc[id_field]] = doc
    for name in ("incidents", "inspections", "assets", "maintenance_history", "vendor_contracts"):
        changes["sources", name] = read(name)
    for name, revision, status, effective in [
        ("current", "3.2", "CURRENT", "2026-09-01"),
        ("obsolete", "2.1", "OBSOLETE", "2025-02-01"),
    ]:
        fn = f"SOP-MNT-014-{name}.md"
        changes["sources", f"sop-{name}"] = {
            "tenant_id": DEMO_TENANT,
            "synthetic": True,
            "classification": "INTERNAL",
            "document_id": "SOP-MNT-014",
            "status": status,
            "revision": revision,
            "effective_date": effective,
            "asset_id": "P-204",
            "content": (ROOT / "data" / "sops" / fn).read_text(encoding="utf-8"),
        }
    failure = read("evolution_failure")
    changes["signals", failure["failure_id"]] = {
        **failure,
        "tenant_id": DEMO_TENANT,
        "created_at": now,
    }
    event_id = "evt_seed_failure_001"
    if not repo.get("audit_events", event_id):
        changes["audit_events", event_id] = {
            "event_id": event_id,
            "timestamp": now,
            "trace_id": failure["trace_id"],
            "tenant_id": DEMO_TENANT,
            "event_type": "SYNTHETIC_FAILURE_OBSERVED",
            "principal_id": "system:seed",
            "details": {"failure_id": failure["failure_id"]},
        }
    changes[marker] = {"tenant_id": DEMO_TENANT, "synthetic": True, "seed_version": SEED_VERSION}
    changes["graph_meta", "current"] = {
        **changes[marker],
        "version": (meta or {}).get("version", 0) + 1,
        "updated_at": now,
    }
    try:
        repo.commit(changes, checks)
    except ConflictError:
        if repo.get(*marker) != changes[marker]:
            raise
