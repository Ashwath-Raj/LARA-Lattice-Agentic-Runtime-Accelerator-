from fastapi import APIRouter, Depends

from backend.app.agents.registry import AgentRegistry
from backend.app.core.dependencies import get_current_principal
from backend.app.domain.models import Principal

router = APIRouter(prefix="/agents", tags=["agents"])
registry = AgentRegistry()


@router.get("")
def list_agents(principal: Principal = Depends(get_current_principal)):
    return registry.list_agents(principal.tenant_id)


@router.get("/{agent_id}")
def get_agent(agent_id: str, principal: Principal = Depends(get_current_principal)):
    return registry.get_agent(agent_id, principal.tenant_id)


@router.get("/{agent_id}/versions")
def get_versions(agent_id: str, principal: Principal = Depends(get_current_principal)):
    return registry.get_agent_versions(agent_id, principal.tenant_id)


@router.get("/{agent_id}/skills")
def get_skills(agent_id: str, principal: Principal = Depends(get_current_principal)):
    return registry.get_agent_skills(agent_id, principal.tenant_id)
