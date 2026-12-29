"""Public graph projections. Internal scope manifests cannot enter an API response."""

from typing import Literal

from pydantic import BaseModel

from backend.app.services.planning import Purpose


class GraphVersion(BaseModel):
    version: int
    graph_version: int
    updated_at: str | None
    synthetic: bool


class Node(BaseModel):
    node_id: str
    label: str
    type: str
    classification: str
    capabilities: list[str]
    revision: str | None
    effective_date: str | None
    trust_score: float


class RouteNode(Node):
    selected: bool
    decision_id: str
    policy_id: str


class ConfigurableNode(Node):
    enabled: bool


class Edge(BaseModel):
    edge_id: str
    source: str
    target: str
    edge_type: str
    weight: float


class RouteEdge(Edge):
    selected: bool


class ConfigurableEdge(Edge):
    enabled: bool


class GraphCatalogue(BaseModel):
    version: int
    nodes: list[ConfigurableNode]
    edges: list[ConfigurableEdge]


class ScoredPath(BaseModel):
    capability: str
    path: list[str]
    edge_ids: list[str]
    score_components: dict[str, float]
    score: float


class RouteResolveResponse(BaseModel):
    route_id: str
    task_id: str
    principal_id: str
    graph_version: int
    resolved_at: str
    purpose: Purpose
    intent: str
    required_capabilities: list[str]
    missing_capabilities: list[str]
    status: Literal["RESOLVED", "BLOCKED"]
    selected_path: list[str]
    selected_sources: list[str]
    permitted_sources: list[str]
    permitted_agents: list[str]
    permitted_tools: list[str]
    selected_paths: list[ScoredPath]
    alternative_paths: list[list[str]]
    alternatives: list[ScoredPath]
    excluded_candidates: list[dict]
    score_components: dict[str, float]
    weights: dict[str, float]
    score: float
    policy_decision_ids: list[str]
    nodes: list[RouteNode]
    edges: list[RouteEdge]
