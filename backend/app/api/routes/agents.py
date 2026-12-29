from fastapi import APIRouter, Depends

from backend.app.agents.registry import AgentRegistry
from backend.app.core.dependencies import get_current_principal
from backend.app.domain.models import Principal
from backend.app.schemas.operations import Agent, AgentVersion

router = APIRouter(prefix="/agents", tags=["agents"])
registry = AgentRegistry()


@router.get("", response_model=list[Agent])
def list_agents(principal: Principal = Depends(get_current_principal)):
    return registry.list_agents(principal.tenant_id)


@router.get("/{agent_id}", response_model=Agent)
def get_agent(agent_id: str, principal: Principal = Depends(get_current_principal)):
    return registry.get_agent(agent_id, principal.tenant_id)


@router.get("/{agent_id}/versions", response_model=list[AgentVersion])
def get_versions(agent_id: str, principal: Principal = Depends(get_current_principal)):
    return registry.get_agent_versions(agent_id, principal.tenant_id)


@router.get("/{agent_id}/skills", response_model=list[str])
def get_skills(agent_id: str, principal: Principal = Depends(get_current_principal)):
    return registry.get_agent_skills(agent_id, principal.tenant_id)
