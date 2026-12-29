"""Permission-filtered, bounded traversal of the actual workflow graph."""

from collections import Counter, defaultdict, deque
from datetime import UTC, datetime
from threading import RLock
from time import monotonic
from uuid import uuid4

from backend.app.agents.registry import CATALOGUE, AgentRegistry
from backend.app.agents.strategies import route_weights
from backend.app.core.config import settings
from backend.app.core.errors import ConflictError, LARAError, PolicyDeniedError, ValidationError
from backend.app.repositories.base import get_repository, tenant_key
from backend.app.services.audit import AuditService, now_iso
from backend.app.services.planning import make_plan
from backend.app.services.policy import PolicyEngine, graph_gate, valid_subject

# Direction in which the resolver seeks dependencies. The UI retains the original data-flow arrows.
REVERSE = {"provides_context"}
RELATIONSHIPS = REVERSE | {
    "can_delegate_to",
    "uses_skill",
    "can_invoke",
    "depends_on",
    "related_to",
}


def _unavailable():
    return LARAError(
        "Cannot load a consistent route catalogue.", "ROUTE_RESOLUTION_UNAVAILABLE", 503
    )


def _freshness(record, now):
    if record.get("document_status") in {"OBSOLETE", "WITHDRAWN"}:
        return 0
    if record.get("effective_date") and record["effective_date"] > now.date().isoformat():
        return 0
    if record.get("expires_at") and datetime.fromisoformat(record["expires_at"]) <= now:
        return 0
    ttl = record.get("freshness_ttl_seconds")
    if ttl is None:
        return 1
    stamp = record.get("last_verified") or record.get("updated_at")
    if not stamp or ttl <= 0:
        return 0
    age = (now - datetime.fromisoformat(stamp)).total_seconds()
    return max(0, 1 - age / ttl) if age >= 0 else 0


def _node_view(node):
    return {
        "node_id": node["node_id"],
        "label": node["name"],
        "type": node["type"],
        "classification": node["classification"],
        "capabilities": node["capabilities"],
        "revision": node.get("revision"),
        "effective_date": node.get("effective_date"),
        "trust_score": node["trust_score"],
    }


def _edge_view(edge):
    return {
        "edge_id": edge["edge_id"],
        "source": edge["source_node"],
        "target": edge["target_node"],
        "edge_type": edge["relationship"],
        "weight": edge["trust_score"],
    }


class HighwayResolver:
    def __init__(self, repo=None, policy_engine=None, retrieval_engine=None):
        self.repo = repo or get_repository()
        self.policy = policy_engine or PolicyEngine(self.repo)
        self.retrieval_engine = retrieval_engine
        # Only topology is cached. Decisions and context are per principal and per request.
        self._cache = {}
        self._lock = RLock()

    def get_version(self, principal):
        if not valid_subject(principal):
            raise PolicyDeniedError("Active identity required")
        key = tenant_key(principal.tenant_id, "current")
        try:
            meta = self.repo.get("graph_meta", key)
        except Exception:
            raise _unavailable() from None
        if not meta or meta.get("tenant_id") != principal.tenant_id or not meta.get("version"):
            raise _unavailable()
        return self._public_version(meta)

    @staticmethod
    def _public_version(meta):
        return {
            "version": meta["version"],
            "graph_version": meta["version"],
            "updated_at": meta.get("updated_at"),
            "synthetic": bool(meta.get("synthetic")),
        }

    def _snapshot(self, principal):
        tenant = principal.tenant_id
        try:
            with self._lock:
                meta = self.get_version(principal)
                cached = self._cache.get(tenant)
                if (
                    cached
                    and cached[0]["version"] == meta["version"]
                    and monotonic() - cached[3] < settings.GRAPH_CACHE_TTL_SECONDS
                ):
                    return cached[:3]
                filters = {"tenant_id": tenant}
                nodes = self.repo.list("graph_nodes", filters)
                edges = self.repo.list("graph_edges", filters)
                if (
                    not nodes
                    or len(nodes) > 1000
                    or len(edges) > 4000
                    or self.get_version(principal)["version"] != meta["version"]
                ):
                    raise _unavailable()
                snapshot = (
                    meta,
                    sorted(nodes, key=lambda n: n["node_id"]),
                    sorted(edges, key=lambda e: e["edge_id"]),
                    monotonic(),
                )
                if len(self._cache) >= 32:
                    self._cache.pop(next(iter(self._cache)))
                self._cache[tenant] = snapshot
                return snapshot[:3]
        except Exception:
            self._cache.pop(tenant, None)
            raise _unavailable() from None

    def _permitted(self, p, purpose, needs=None):
        if not valid_subject(p):
            raise PolicyDeniedError("Active identity required")
        meta, raw_nodes, raw_edges = self._snapshot(p)
        now = datetime.now(UTC)
        nodes, edges, excluded, decisions = {}, [], [], {}
        hidden = False
        for node in raw_nodes:
            key = node["node_id"]
            if (
                needs is not None
                and node["type"] != "workflow"
                and not needs.intersection(node["capabilities"])
            ):
                continue
            action = "agent.execute" if node["type"] == "agent" else node["type"] + ".access"
            decision = self.policy.evaluate(p, action, key, purpose, {"node": node})
            if decision.decision != "ALLOW":
                if decision.reason_code == "RESOURCE_NOT_ACTIVE":
                    excluded.append(
                        {
                            "node_id": key,
                            "reason_code": "SUPERSEDED_REVISION"
                            if node.get("status") == "OBSOLETE"
                            else "DISABLED",
                            "revision": node.get("revision"),
                        }
                    )
                elif node["type"] == "source" and purpose in node["purposes"]:
                    hidden = True
                continue
            freshness = _freshness(node, now)
            if not freshness:
                excluded.append({"node_id": key, "reason_code": "STALE_OR_NOT_EFFECTIVE"})
                continue
            nodes[key] = {**node, "freshness": freshness}
            decisions[key] = decision
        if hidden:
            excluded.append(
                {
                    "reason_code": "RESTRICTED_SOURCE",
                    "message": "A restricted source was excluded by access policy.",
                }
            )
        for edge in raw_edges:
            if (
                edge.get("source_node") not in nodes
                or edge.get("target_node") not in nodes
                or edge.get("relationship") not in RELATIONSHIPS
                or not edge.get("enabled")
                or graph_gate(p, edge, purpose)
            ):
                continue
            freshness = _freshness(edge, now)
            if freshness:
                edges.append({**edge, "freshness": freshness})
        return meta, nodes, edges, decisions, excluded

    @staticmethod
    def _candidate(capability, path, links, nodes, required, weights):
        records = [nodes[n] for n in path] + links
        trust = min(r["trust_score"] for r in records)
        latency = sum(r.get("latency_ms", 0) for r in records)
        scores = {
            "relevance": 1 if capability in required else 0.75,
            "trust": trust,
            "freshness": min(r["freshness"] for r in records),
            "availability": min(r.get("availability_score", 1) for r in records),
            "cost_efficiency": 1 / (1 + latency / 500 + len(links) * 0.05),
        }
        scores = {k: round(max(0, min(1, v)), 4) for k, v in scores.items()}
        return {
            "capability": capability,
            "path": path,
            "edge_ids": [e["edge_id"] for e in links],
            "score_components": scores,
            "score": round(sum(scores[k] * w for k, w in weights.items()), 4),
        }

    def resolve_routes(
        self, principal, task_id, purpose="incident_investigation", *, plan=None, versions=None
    ):
        # A version lookup is already a tenant read. Check before opening the registry.
        if not valid_subject(principal):
            raise PolicyDeniedError("Active identity required")
        plan = plan or make_plan(
            "Investigate operational incident and draft maintenance", purpose=purpose
        )
        if versions is None:
            registry = AgentRegistry(self.repo)
            versions = {agent: registry.version(principal.tenant_id, agent) for agent in CATALOGUE}
        controls = {k: v for version in versions.values() for k, v in version["controls"].items()}
        weights = route_weights(controls)
        needs = set(plan.required_capabilities + plan.optional_capabilities)
        meta, nodes, edges, decisions, excluded = self._permitted(principal, plan.purpose, needs)
        adjacency = defaultdict(list)
        for edge in edges:
            start, end = edge["source_node"], edge["target_node"]
            if edge["relationship"] in REVERSE:
                start, end = end, start
            adjacency[start].append((end, edge))
        candidates = defaultdict(list)
        queue = deque()
        if plan.workflow_id in nodes and not plan.blocked_action:
            queue.append(([plan.workflow_id], []))
        truncated = False
        explored = 0
        while queue and explored < settings.GRAPH_MAX_PATHS:
            path, links = queue.popleft()
            explored += 1
            node = nodes[path[-1]]
            for capability in sorted(set(node["capabilities"]) & needs):
                candidate = self._candidate(
                    capability, path, links, nodes, plan.required_capabilities, weights
                )
                candidates[capability].append(candidate)
            if len(links) >= settings.GRAPH_MAX_DEPTH:
                continue
            for target, edge in adjacency[path[-1]]:
                if target in path:
                    continue
                if len(queue) + explored >= settings.GRAPH_MAX_PATHS:
                    truncated = True
                else:
                    queue.append((path + [target], links + [edge]))
        selected, alternatives = [], []
        for cap in plan.required_capabilities + plan.optional_capabilities:
            options = sorted(
                candidates[cap], key=lambda c: (-c["score"], len(c["path"]), c["path"])
            )
            if options:
                selected.append(options[0])
                alternatives.extend(options[1:])
        missing = [cap for cap in plan.required_capabilities if not candidates[cap]]
        chosen = list(dict.fromkeys(n for candidate in selected for n in candidate["path"]))
        chosen_edges = {e for item in selected for e in item["edge_ids"]}
        other_edges = {e for item in alternatives for e in item["edge_ids"]} - chosen_edges
        other_nodes = {n for item in alternatives for n in item["path"]} - set(chosen)
        if plan.blocked_action:
            excluded = [{"reason_code": "PHYSICAL_ACTUATION_UNSUPPORTED"}]
        if queue or truncated:
            excluded.append({"reason_code": "TRAVERSAL_BOUND"})
        components = {
            k: round(sum(c["score_components"][k] for c in selected) / max(1, len(selected)), 4)
            for k in weights
        }
        sources = [k for k in chosen if nodes[k]["type"] in {"source", "memory"}]
        return {
            "route_id": f"route_{uuid4().hex[:16]}",
            "task_id": task_id,
            "principal_id": principal.principal_id,
            "graph_version": meta["version"],
            "resolved_at": now_iso(),
            "purpose": plan.purpose,
            "intent": plan.objective,
            "required_capabilities": plan.required_capabilities,
            "missing_capabilities": missing,
            "status": "BLOCKED" if missing or plan.blocked_action else "RESOLVED",
            "selected_path": chosen,
            "selected_sources": sources,
            "permitted_sources": sources,
            "permitted_tools": [k for k in chosen if nodes[k]["type"] == "tool"],
            "permitted_agents": [k for k in chosen if nodes[k]["type"] == "agent"],
            "selected_paths": selected,
            "alternative_paths": [c["path"] for c in alternatives],
            "alternatives": alternatives,
            "excluded_candidates": excluded,
            "score_components": components,
            "weights": weights,
            "score": round(sum(components[k] * w for k, w in weights.items()), 4),
            "policy_decision_ids": [decisions[k].decision_id for k in chosen],
            "nodes": [
                {
                    **_node_view(nodes[k]),
                    "selected": k in chosen,
                    "decision_id": decisions[k].decision_id,
                    "policy_id": decisions[k].policy_id,
                }
                for k in chosen + sorted(other_nodes)
            ],
            "edges": [
                {**_edge_view(e), "selected": e["edge_id"] in chosen_edges}
                for e in edges
                if e["edge_id"] in chosen_edges | other_edges
            ],
        }

    def preview_route(self, principal, intent, required_capabilities=None, **options):
        plan = make_plan(intent, capabilities=required_capabilities, **options)
        return self.resolve_routes(principal, "preview", plan=plan)

    def get_summary(self, principal, purpose="incident_investigation"):
        meta, nodes, edges, _, _ = self._permitted(principal, purpose)
        return {
            "node_count": len(nodes),
            "edge_count": len(edges),
            "node_types": dict(Counter(n["type"] for n in nodes.values())),
            "version": meta["version"],
            "tenant_id": principal.tenant_id,
        }

    def get_nodes(self, principal, node_type=None, purpose="incident_investigation"):
        nodes = self._permitted(principal, purpose)[1]
        return [_node_view(n) for n in nodes.values() if not node_type or node_type == n["type"]]

    def get_edges(self, principal, purpose="incident_investigation"):
        return [_edge_view(e) for e in self._permitted(principal, purpose)[2]]

    def retrieve_evidence(
        self, query, principal, task_id=None, purpose="incident_investigation", **kwargs
    ):
        from backend.app.services.retrieval import DeterministicKnowledgeRetrievalEngine

        engine = self.retrieval_engine or DeterministicKnowledgeRetrievalEngine(
            self.repo, self.policy
        )
        return engine.retrieve(query, principal, task_id=task_id, purpose=purpose, **kwargs)

    def availability_catalogue(self, principal):
        gate = self.policy.evaluate(principal, "graph.configure", "catalogue", "administration")
        if gate.decision != "ALLOW":
            raise PolicyDeniedError("Administrator role required")
        meta, nodes, edges = self._snapshot(principal)
        # Configuration never includes source content, obsolete records or protected nodes.
        node_list = [
            {**_node_view(n), "enabled": n.get("enabled", True)}
            for n in nodes
            if n.get("status") == "ACTIVE"
            and n.get("classification") == "INTERNAL"
            and n.get("node_id") != "tool:equipment-control"
            and not (n.get("node_id") == "tool:goboxd-sandbox" and settings.GOBOXD_KILL_SWITCH)
        ]
        ids = {n["node_id"] for n in node_list}
        return {
            "version": meta["version"],
            "nodes": node_list,
            "edges": [
                {**_edge_view(e), "enabled": e.get("enabled", True)}
                for e in edges
                if e.get("status") == "ACTIVE"
                and e.get("source_node") in ids
                and e.get("target_node") in ids
            ],
        }

    def set_enabled(self, principal, kind, key, enabled, version, reason):
        decision = self.policy.evaluate(principal, "graph.configure", key, "administration")
        if decision.decision != "ALLOW":
            raise PolicyDeniedError("Administrator role required")
        reason = reason.strip()
        if len(reason) < 8:
            raise ValidationError("Describe why the availability should change")
        catalogue = self.availability_catalogue(principal)
        field = "node_id" if kind == "nodes" else "edge_id"
        if not any(r[field] == key for r in catalogue[kind]):
            raise PolicyDeniedError("This resource cannot be reconfigured")
        meta_key = ("graph_meta", tenant_key(principal.tenant_id, "current"))
        doc_key = ("graph_" + kind, tenant_key(principal.tenant_id, key))
        meta, record = self.repo.get(*meta_key), self.repo.get(*doc_key)
        if not meta or meta.get("version") != version:
            raise ConflictError("Graph version changed. Refresh the graph.")
        if (
            not record
            or record.get("tenant_id") != principal.tenant_id
            or record.get("status") != "ACTIVE"
            or record.get("node_id") == "tool:equipment-control"
        ):
            raise PolicyDeniedError("This resource cannot be reconfigured")
        if record.get("enabled", True) == enabled:
            raise ConflictError("The requested availability is already in effect")
        audit = AuditService(self.repo)
        new_meta = {**meta, "updated_at": now_iso(), "version": version + 1}
        audit.commit(
            {meta_key: new_meta, doc_key: {**record, "enabled": enabled}},
            {meta_key: meta, doc_key: record},
            audit.event(
                "GRAPH_AVAILABILITY_CHANGED",
                principal.principal_id,
                tenant_id=principal.tenant_id,
                resource_id=key,
                action="graph.configure",
                policy_decision="ALLOW",
                details={"reason": reason, "enabled": enabled, "graph_version": version + 1},
            ),
        )
        return self._public_version(new_meta)
