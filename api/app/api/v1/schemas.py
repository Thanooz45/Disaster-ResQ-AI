"""Pydantic v2 request and response schemas for SDP API v1."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str
    password: str


class DemoRoleLoginRequest(BaseModel):
    role: str = Field(
        pattern="^(viewer|analyst|coordinator|approver|admin|data_analyst|disaster_management_officer|officer|rescue_team)$"
    )


class EventCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    hazard_type: str = Field(
        default="flood",
        pattern="^(flood|cyclone|earthquake|landslide|wildfire)$",
    )
    status: str = Field(default="active", pattern="^(draft|active|contained|closed|archived)$")
    area_of_interest: Dict[str, Any]
    started_at: datetime
    observed_at: Optional[datetime] = None
    source_name: str = Field(default="coordinator_entry", max_length=120)
    data_mode: str = Field(default="demo", pattern="^(demo|uploaded|external|operational)$")
    description: Optional[str] = None
    limitations: Optional[List[str]] = None


class EventUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    status: Optional[str] = Field(default=None, pattern="^(draft|active|contained|closed|archived)$")
    area_of_interest: Optional[Dict[str, Any]] = None
    observed_at: Optional[datetime] = None
    description: Optional[str] = None
    version: int = Field(ge=1)


class ScenarioAdvanceRequest(BaseModel):
    status: Optional[str] = Field(default=None, pattern="^(draft|active|contained|closed|archived)$")
    clock_minutes: int = Field(default=60, ge=1, le=10080)


class ReferenceLayerCreateRequest(BaseModel):
    layer_type: str = Field(pattern="^(population_grid|admin_boundary|critical_facility|road_network)$")
    name: str = Field(min_length=2, max_length=200)
    geometry: Dict[str, Any]
    properties: Dict[str, Any] = Field(default_factory=dict)
    data_mode: str = Field(default="uploaded", pattern="^(demo|uploaded|external|operational)$")
    source_name: str = Field(default="uploaded_reference", max_length=120)
    observed_at: Optional[datetime] = None
    licence: Optional[str] = None


class AnalysisJobCreateRequest(BaseModel):
    job_type: str = Field(default="flood_segmentation", pattern="^(flood_segmentation|damage_detection)$")
    evidence_asset_ids: List[str] = Field(default_factory=list)
    model_version: str = Field(default="default")
    options: Dict[str, Any] = Field(default_factory=dict)


class DamageObservationReviewRequest(BaseModel):
    action: str = Field(pattern="^(accept|reject)$")
    notes: Optional[str] = None


class AffectedAreaReviewRequest(BaseModel):
    action: str = Field(pattern="^(accept|reject|edit)$")
    notes: Optional[str] = None
    edited_geometry: Optional[Dict[str, Any]] = None
    edited_name: Optional[str] = Field(default=None, max_length=160)
    severity_level: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    access_isolation_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)


class PriorityOverrideRequest(BaseModel):
    new_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    new_rank: Optional[int] = Field(default=None, ge=1)
    reason: str = Field(min_length=3, max_length=1000)


class ResourceTypeCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    unit: str = Field(min_length=1, max_length=40)
    category: str = Field(min_length=2, max_length=60)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    default_unit_cost: Optional[float] = Field(default=None, ge=0.0)
    is_integer_unit: bool = True


class DepotCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    geometry: Dict[str, Any]
    status: str = Field(default="active", pattern="^(active|inactive)$")
    capacity_metadata: Dict[str, Any] = Field(default_factory=dict)
    data_mode: str = Field(default="demo", pattern="^(demo|uploaded|external|operational)$")
    source_name: str = Field(default="logistics_entry", max_length=120)


class InventoryPatchRequest(BaseModel):
    quantity: Optional[float] = Field(default=None, ge=0.0)
    reserved_quantity: Optional[float] = Field(default=None, ge=0.0)
    unit_cost: Optional[float] = Field(default=None, ge=0.0)
    version: int = Field(ge=1)


class DemandCreateRequest(BaseModel):
    area_id: str
    resource_type_id: str
    requested_quantity: float = Field(ge=0.0)
    priority_weight: float = Field(default=1.0, gt=0.0)
    assumptions: Optional[str] = None


class DemandInlineInput(BaseModel):
    area_id: str
    resource_type_id: str
    quantity: float = Field(ge=0.0)
    priority_weight: float = Field(default=1.0, gt=0.0)


class OptimisationRunCreateRequest(BaseModel):
    scenario_name: str = Field(min_length=2, max_length=160)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    budget: Optional[float] = Field(default=None, ge=0.0)
    demands: Optional[List[DemandInlineInput]] = None
    constraints: Dict[str, Any] = Field(default_factory=lambda: {"allow_unmet_demand": True})
    algorithm: str = Field(default="ortools_min_cost", pattern="^(ortools_min_cost|greedy_baseline)$")


class SavePlanRequest(BaseModel):
    reserve_inventory: bool = False
    notes: Optional[str] = None


class TeamCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    callsign: str = Field(min_length=2, max_length=60)
    capabilities: List[str] = Field(default_factory=list)
    capacity: int = Field(default=4, ge=1)
    status: str = Field(default="available", pattern="^(available|assigned|unavailable|offline)$")
    base_geometry: Dict[str, Any]
    contact_ref: Optional[str] = Field(default=None, max_length=200)
    data_mode: str = Field(default="demo", pattern="^(demo|uploaded|external|operational)$")
    source_name: str = Field(default="team_registry", max_length=120)


class TeamPatchRequest(BaseModel):
    status: Optional[str] = Field(default=None, pattern="^(available|assigned|unavailable|offline)$")
    capabilities: Optional[List[str]] = None
    capacity: Optional[int] = Field(default=None, ge=1)
    contact_ref: Optional[str] = None


class TeamLocationUpdateRequest(BaseModel):
    geometry: Dict[str, Any]
    observed_at: Optional[datetime] = None
    source_name: str = Field(default="team_checkin", max_length=120)


class TaskCreateRequest(BaseModel):
    area_id: str
    task_type: str = Field(min_length=2, max_length=80)
    title: str = Field(min_length=2, max_length=200)
    priority: int = Field(default=1, ge=1, le=10)
    required_capability: str = Field(min_length=2, max_length=80)
    required_people: int = Field(default=2, ge=1)


class AssignmentProposalRequest(BaseModel):
    task_ids: Optional[List[str]] = None
    team_ids: Optional[List[str]] = None
    auto_select: bool = True


class AssignmentDecisionRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


class RouteVerifyRequest(BaseModel):
    review_status: str = Field(pattern="^(verified|rejected)$")
    notes: Optional[str] = None


class AlertCreateRequest(BaseModel):
    audience: str = Field(min_length=2, max_length=120)
    channel: str = Field(default="mock_outbox", max_length=40)
    language: str = Field(default="en", max_length=20)
    title: str = Field(min_length=2, max_length=200)
    body: str = Field(min_length=5, max_length=2000)
    source_facts: List[str] = Field(min_length=1)
    data_mode: str = Field(default="demo", pattern="^(demo|uploaded|external|operational)$")
    expires_at: datetime


class AlertApproveRequest(BaseModel):
    reason: Optional[str] = None


class AlertSendRequest(BaseModel):
    idempotency_key: str = Field(min_length=4, max_length=120)
    confirm_send: bool = False
    confirmation_phrase: str = ""


class AlertCancelRequest(BaseModel):
    reason: Optional[str] = None


class ObservationCreateRequest(BaseModel):
    observation_type: str = Field(min_length=2, max_length=60)
    geometry: Dict[str, Any]
    value: Optional[float] = None
    unit: Optional[str] = Field(default=None, max_length=30)
    notes: Optional[str] = None
    observed_at: Optional[datetime] = None
    source_name: str = Field(default="field_report", max_length=120)
    data_mode: str = Field(default="operational", pattern="^(demo|uploaded|external|operational)$")
