"""Tenant-scoped, versioned specialist instructions. Permissions live outside versions."""

from backend.app.core.config import ROOT
from backend.app.core.errors import ConflictError, NotFoundError
from backend.app.repositories.base import get_repository, tenant_key
from backend.app.services.retrieval import fingerprint

BASELINE = "1.0.0"
CATALOGUE = {
    "agent:research": {
        "name": "Research",
        "role": "researcher",
        "description": "Selects cited observations, asset records and applicable procedures from the permitted route.",
        "capabilities": ["Evidence selection", "Revision review"],
        "skills": ["Source attribution", "Procedure status", "Evidence gaps"],
    },
    "agent:analysis": {
        "name": "Analysis",
        "role": "analyst",
        "description": "Compares measured values with the asset record and drafts a recommendation with uncertainty.",
        "capabilities": ["Evidence synthesis", "Draft preparation"],
        "skills": ["Threshold comparison", "Hypothesis analysis", "Uncertainty"],
    },
    "agent:verification": {
        "name": "Verification",
        "role": "verifier",
        "description": "Independently checks citations, procedure revisions and claims before a work package can advance.",
        "capabilities": ["Claim review", "Scope checks"],
        "skills": ["Citation coverage", "Revision integrity", "Contradiction review"],
    },
}


def pointer_key(tenant_id, agent_id):
    return ("active_versions", tenant_key(tenant_id, agent_id))


def version_key(tenant_id, agent_id, version):
    return ("agent_versions", tenant_key(tenant_id, f"{agent_id}@{version}"))


def version_record(tenant_id, agent_id, version, prompt, controls, **metadata):
    return {
        "tenant_id": tenant_id,
        "agent_id": agent_id,
        "version_id": version,
        "content": prompt,
        "controls": controls,
        "content_hash": fingerprint({"prompt": prompt, "controls": controls}),
        **metadata,
    }


class AgentRegistry:
    def __init__(self, repo=None):
        self.repo = repo or get_repository()

    def version(self, tenant_id, agent_id, version_id=None):
        if agent_id not in CATALOGUE:
            raise NotFoundError("Unknown specialist")
        if not version_id:
            pointer = self.repo.get(*pointer_key(tenant_id, agent_id))
            version_id = pointer["version_id"] if pointer else BASELINE
        if version_id == BASELINE:
            content = (ROOT / "prompts" / f"{agent_id.split(':')[1]}_agent_v1.md").read_text(
                encoding="utf-8"
            )
            return version_record(tenant_id, agent_id, BASELINE, content, {}, parent_version=None)
        record = self.repo.get(*version_key(tenant_id, agent_id, version_id))
        if not record or record["tenant_id"] != tenant_id or record["agent_id"] != agent_id:
            raise NotFoundError("Agent version unavailable")
        if record["content_hash"] != fingerprint(
            {"prompt": record["content"], "controls": record["controls"]}
        ):
            raise ConflictError("The active instructions failed the version integrity check")
        return record

    def get_agent(self, agent_id, tenant_id="demo-enterprise"):
        version = self.version(tenant_id, agent_id)
        node = self.repo.get("graph_nodes", tenant_key(tenant_id, agent_id))
        enabled = bool(node and node["status"] == "ACTIVE" and node.get("enabled", True))
        return {
            **CATALOGUE[agent_id],
            "agent_id": agent_id,
            "current_version": version["version_id"],
            "parent_version": version.get("parent_version"),
            "content_hash": version["content_hash"],
            "status": "ACTIVE" if enabled else "DISABLED",
        }

    def list_agents(self, tenant_id="demo-enterprise"):
        return [self.get_agent(agent_id, tenant_id) for agent_id in CATALOGUE]

    def get_agent_versions(self, agent_id, tenant_id="demo-enterprise"):
        active = self.version(tenant_id, agent_id)
        versions = self.repo.list("agent_versions", {"tenant_id": tenant_id, "agent_id": agent_id})
        versions.append(self.version(tenant_id, agent_id, BASELINE))
        return [
            {
                **{k: v for k, v in row.items() if k not in {"content", "controls"}},
                "status": "ACTIVE" if row["version_id"] == active["version_id"] else "ARCHIVED",
            }
            for row in sorted(versions, key=lambda x: x.get("created_at", ""), reverse=True)
        ]

    def get_agent_skills(self, agent_id, tenant_id="demo-enterprise"):
        return self.get_agent(agent_id, tenant_id)["skills"]
