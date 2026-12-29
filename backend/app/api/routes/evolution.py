from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from backend.app.agents.strategies import OPTIONS
from backend.app.core.dependencies import get_current_principal
from backend.app.domain.models import Principal
from backend.app.schemas.operations import EvolutionProposal, SignalSet
from backend.app.services.evolution import EvolutionService

router = APIRouter(prefix="/evolution", tags=["evolution"])
svc = EvolutionService()
Actor = Annotated[Principal, Depends(get_current_principal)]


class Candidate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    signal_id: str = Field(min_length=3, max_length=80)
    strategy: Literal["revision_check", "record_index", "history_check", "freshness_priority"]


class Reason(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    reason: str = Field(min_length=8, max_length=500)


class Rollback(Reason):
    target_id: Literal["agent:research", "agent:analysis", "agent:verification"]
    rollback_to_version: str = Field(min_length=1, max_length=50)


@router.get("/signals", response_model=SignalSet, response_model_exclude_none=True)
def signals(principal: Actor):
    return {"signals": svc.signals(principal), "options": OPTIONS}


@router.get("/proposals", response_model=list[EvolutionProposal], response_model_exclude_none=True)
def proposals(principal: Actor):
    return svc.list_proposals(principal)


@router.get(
    "/proposals/{proposal_id}", response_model=EvolutionProposal, response_model_exclude_none=True
)
def proposal(proposal_id: str, principal: Actor):
    return svc.get_proposal(principal, proposal_id)


@router.post(
    "/proposals",
    status_code=201,
    response_model=EvolutionProposal,
    response_model_exclude_none=True,
)
def propose(req: Candidate, principal: Actor):
    return svc.create_proposal(principal, req.signal_id, req.strategy)


@router.post(
    "/proposals/{proposal_id}/evaluate",
    response_model=EvolutionProposal,
    response_model_exclude_none=True,
)
def evaluate(proposal_id: str, principal: Actor):
    return svc.evaluate_candidate(principal, proposal_id)


@router.post(
    "/proposals/{proposal_id}/approve",
    response_model=EvolutionProposal,
    response_model_exclude_none=True,
)
def approve(proposal_id: str, req: Reason, principal: Actor):
    return svc.approve_and_promote(principal, proposal_id, req.reason)


@router.post(
    "/proposals/{proposal_id}/reject",
    response_model=EvolutionProposal,
    response_model_exclude_none=True,
)
def reject(proposal_id: str, req: Reason, principal: Actor):
    return svc.reject(principal, proposal_id, req.reason)


@router.post(
    "/versions/{version_id}/rollback",
    response_model=EvolutionProposal,
    response_model_exclude_none=True,
)
def rollback(version_id: str, req: Rollback, principal: Actor):
    return svc.rollback(principal, version_id, req.target_id, req.rollback_to_version, req.reason)
