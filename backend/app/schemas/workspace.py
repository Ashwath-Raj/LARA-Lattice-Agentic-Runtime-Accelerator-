"""Import contract for an operator-managed workspace. Identity and policy are separate."""

from datetime import UTC, datetime
from datetime import date as Date
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from backend.app.services.retrieval import compare_observations

Identifier = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9][A-Z0-9_.-]{0,63}$")]
Attribute = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}$")]
Metric = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,62}$")]
Unit = Annotated[str, StringConstraints(min_length=1, max_length=24)]
Number = Annotated[float, Field(strict=True, ge=-1e12, le=1e12, allow_inf_nan=False)]
Description = Annotated[str, StringConstraints(min_length=1, max_length=2000)]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, hide_input_in_errors=True)


class Threshold(Record):
    unit: Unit
    review_threshold: Number


class Reading(Record):
    metric: Metric
    value: Number
    unit: Unit
    observed_at: AwareDatetime


class Asset(Record):
    asset_id: Identifier
    department: Attribute
    project: Attribute
    site: str = Field(min_length=1, max_length=150)
    asset_type: Attribute
    last_verified: AwareDatetime
    operating_envelope: dict[Metric, Threshold] = Field(min_length=1, max_length=30)


class Report(Record):
    asset_id: Identifier
    reported_at: AwareDatetime
    summary: Description
    observations: list[Reading] = Field(min_length=1, max_length=30)


class Incident(Report):
    incident_id: Identifier


class Inspection(Report):
    inspection_id: Identifier


class Procedure(Record):
    asset_id: Identifier
    document_id: Identifier
    revision: Attribute
    effective_date: Date
    status: Literal["CURRENT", "OBSOLETE"]
    content: str = Field(min_length=1, max_length=64000)


class Maintenance(Record):
    asset_id: Identifier
    record_id: Identifier
    date: Date
    summary: Description
    outcome: Description


class Contract(Record):
    asset_id: Identifier
    contract_id: Identifier
    vendor: str = Field(min_length=1, max_length=150)
    terms_summary: Description


class Workspace(Record):
    format: Literal["lara.workspace.v1"]
    tenant_id: Attribute
    synthetic: bool = Field(default=False, strict=True)
    assets: list[Asset] = Field(min_length=1)
    incidents: list[Incident]
    inspections: list[Inspection]
    maintenance_history: list[Maintenance]
    procedures: list[Procedure] = Field(min_length=1)
    vendor_contracts: list[Contract] = Field(default_factory=list)

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.tenant_id == "demo-enterprise":
            raise ValueError("The demo tenant is reserved for the built-in synthetic workspace")
        if not self.incidents and not self.inspections:
            raise ValueError("Provide at least one incident or inspection")
        assets = {asset.asset_id: asset for asset in self.assets}
        for rows, name in (
            (self.assets, "asset_id"),
            (self.incidents, "incident_id"),
            (self.inspections, "inspection_id"),
            (self.maintenance_history, "record_id"),
            (self.vendor_contracts, "contract_id"),
        ):
            if len({getattr(row, name) for row in rows}) != len(rows):
                raise ValueError(f"Duplicate {name} within the workspace")
        records = [
            *self.incidents,
            *self.inspections,
            *self.procedures,
            *self.maintenance_history,
            *self.vendor_contracts,
        ]
        if any(row.asset_id not in assets for row in records):
            raise ValueError(
                "Every report, procedure, contract and maintenance record needs a registered asset"
            )
        for i, report in enumerate([*self.incidents, *self.inspections]):
            _, errors = compare_observations(
                report.model_dump(mode="json"), assets[report.asset_id].model_dump(mode="json")
            )
            if errors:
                raise ValueError(
                    f"Report {i + 1} has invalid units, values, duplicates or missing measurements"
                )
            if any(r.observed_at > report.reported_at for r in report.observations):
                raise ValueError(f"Report {i + 1} predates a reading")
        effective = datetime.now(UTC).date()
        active, revisions = set(), set()
        for procedure in self.procedures:
            key = (procedure.asset_id, procedure.document_id, procedure.revision)
            if key in revisions:
                raise ValueError("Duplicate procedure revision for an asset")
            revisions.add(key)
            if procedure.status != "CURRENT":
                continue
            if procedure.asset_id in active or procedure.effective_date > effective:
                raise ValueError("An asset must have exactly one currently effective procedure")
            active.add(procedure.asset_id)
        if active != set(assets):
            raise ValueError("A current procedure is required for every asset")
        return self
