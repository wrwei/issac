"""v1 TOOL_SPECS table: ~40 direct-REST tools (Projects + FMEA + Traceability).

Every entry's name, description, and args_model field descriptions must match the
canonical catalogue in API_REFERENCE.md §7.  LLM tool-selection accuracy depends
on these strings.
"""

from dataclasses import dataclass, field
from pydantic import BaseModel, Field


@dataclass
class ToolSpec:
    name: str
    description: str
    method: str
    path_template: str
    path_params: list[str] = field(default_factory=list)
    args_model: type[BaseModel] | None = None
    specialist: str = ""


# ---------------------------------------------------------------------------
# Projects (catalogue §7.1)
# ---------------------------------------------------------------------------

class CreateProjectArgs(BaseModel):
    userId: str = Field(description="Owner user id (injected from request context)")
    name: str = Field(description="The name of the project to create")
    description: str | None = Field(
        default=None, description="Optional description of the project"
    )


class GetProjectArgs(BaseModel):
    projectId: str | None = Field(
        default=None, description="The MongoDB ID of the project"
    )
    projectName: str | None = Field(
        default=None,
        description="The name of the project (alternative to projectId)",
    )


# list_projects is hand-written (2-call merge); spec kept for catalogue completeness
class ListProjectsArgs(BaseModel):
    userId: str = Field(description="User id (injected from request context)")


# ---------------------------------------------------------------------------
# FMEA Model (catalogue §7.2)
# ---------------------------------------------------------------------------

class CreateFmeaArgs(BaseModel):
    name: str = Field(description="FMEA name")
    description: str | None = None
    analysisKind: str | None = Field(
        default="FMEA", description="One of FMEA, FMECA, FMEDA"
    )
    subjectElement: str | None = Field(
        default=None,
        description="Optional SysML SElement id to anchor the FMEA to",
    )
    linkedSysmlModel: str | None = Field(
        default=None,
        description="Model wrapper id whose Parts populate the Item picker",
    )
    ratingScheme: dict | None = Field(
        default=None,
        description="{min, max, levelLabels?} — default {min:1, max:10}",
    )


class FmeaIdArg(BaseModel):
    id: str = Field(description="FMEA model _id")


class IdArg(BaseModel):
    id: str = Field(description="The MongoDB _id")


class UpdateFmeaArgs(BaseModel):
    id: str = Field(description="FMEA model _id")
    patch: dict = Field(
        description="Object with safe fields to update: name, description, analysisKind, subjectElement, linkedSysmlModel, ratingScheme"
    )


class FmeaCollaboratorArgs(BaseModel):
    id: str = Field(description="FMEA model _id")
    userId: str = Field(description="User id to add or remove as collaborator")


# list_fmeas is hand-written (2-call merge); spec kept for catalogue completeness
class ListFmeasArgs(BaseModel):
    userId: str = Field(description="User id (injected from request context)")


# ---------------------------------------------------------------------------
# FMEA Rows (catalogue §7.3)
# ---------------------------------------------------------------------------

class CreateFmeaRowArgs(BaseModel):
    fmeaModel: str = Field(description="Parent FMEA model _id")
    rowOrder: int = Field(description="User-visible position in the table")
    itemLabel: str | None = Field(default=None, description="Display label for the item")
    itemElement: str | None = Field(
        default=None, description="Optional SysML Part/Item anchor ObjectId"
    )
    function: str | None = Field(default=None)
    failureMode: str | None = Field(default=None)
    cause: str | None = Field(default=None)
    effect: str | None = Field(default=None)
    effectLocal: str | None = Field(default=None)
    effectNextHigher: str | None = Field(default=None)
    effectEnd: str | None = Field(default=None)
    currentControls: str | None = Field(default=None)
    preventionControls: str | None = Field(default=None)
    detectionControls: str | None = Field(default=None)
    severity: float | None = Field(default=None)
    occurrence: float | None = Field(default=None)
    detection: float | None = Field(default=None)
    recommendedAction: str | None = Field(default=None)
    responsibility: str | None = Field(default=None)
    actionTaken: str | None = Field(default=None)
    targetDate: str | None = Field(default=None)
    revisedSeverity: float | None = Field(default=None)
    revisedOccurrence: float | None = Field(default=None)
    revisedDetection: float | None = Field(default=None)
    failureModeRatio: float | None = Field(default=None, description="αm — FMECA")
    failureEffectProbability: float | None = Field(default=None, description="βm — FMECA")
    failureRate: float | None = Field(default=None, description="λp — FMECA/FMEDA")
    missionPhaseTime: float | None = Field(default=None, description="t — FMECA")
    safetyRelated: bool | None = Field(default=None, description="FMEDA")
    safetyMechanism: str | None = Field(default=None, description="FMEDA")
    smCoverage: float | None = Field(default=None, description="FMEDA, 0..1")
    failureCategory: str | None = Field(
        default=None, description="FMEDA: SD|SU|DD|DU"
    )
    notes: str | None = Field(default=None)


class BulkCreateFmeaRowsArgs(BaseModel):
    fmeaModel: str = Field(description="Parent FMEA model _id")
    rows: list[dict] = Field(description="Array of row objects to insert")


class BulkUpdateFmeaRowsArgs(BaseModel):
    entries: list[dict] = Field(
        description="Array of {id: rowId, fields: {...}} to patch"
    )


class UpdateFmeaRowArgs(BaseModel):
    id: str = Field(description="Row _id")
    fields: dict = Field(description="Fields to update on the row")


class SetFmeaRowOrderArgs(BaseModel):
    id: str = Field(description="Row _id")
    newOrder: int = Field(description="New rowOrder position")


class FmeaRowTraceArgs(BaseModel):
    id: str = Field(description="Row _id")


class AddFmeaRowTraceArgs(BaseModel):
    id: str = Field(description="Row _id")
    targetId: str = Field(description="Target element ObjectId")
    projectId: str = Field(description="Project _id")


class RemoveFmeaRowTraceArgs(BaseModel):
    id: str = Field(description="Row _id")
    targetId: str = Field(description="Target element ObjectId to remove")


# ---------------------------------------------------------------------------
# FMEA Component Profile (catalogue §7.4)
# ---------------------------------------------------------------------------

class ListComponentProfilesArgs(BaseModel):
    projectId: str = Field(description="Project _id (injected from context)")


class UpsertComponentProfilesArgs(BaseModel):
    projectId: str = Field(description="Project _id (injected from context)")
    entries: list[dict] = Field(
        description="Array of {partDefinition, fit, failureModes: [{name, distribution}]}"
    )


class DeleteComponentProfileArgs(BaseModel):
    id: str = Field(description="Component profile _id")


# ---------------------------------------------------------------------------
# FMEA Review (catalogue §7.5)
# ---------------------------------------------------------------------------

class StartFmeaReviewArgs(BaseModel):
    fmeaId: str = Field(description="FMEA model _id to review")


class ListFmeaReviewsArgs(BaseModel):
    fmeaId: str = Field(description="FMEA model _id")


class SetFmeaFindingStatusArgs(BaseModel):
    reviewId: str = Field(description="Review _id")
    findingId: str = Field(description="Finding _id within the review")
    status: str = Field(description="accepted|dismissed|pending")


# ---------------------------------------------------------------------------
# FMEA Export (catalogue §7.6)
# ---------------------------------------------------------------------------

class ExportFmeaArgs(BaseModel):
    id: str = Field(description="FMEA model _id")
    format: str = Field(description="xlsx|docx")


# ---------------------------------------------------------------------------
# Traceability (catalogue §7.7)
# ---------------------------------------------------------------------------

class AddTraceArgs(BaseModel):
    source: str = Field(description="Source element ObjectId")
    targets: list[str] = Field(description="Array of target element ObjectIds")
    projectID: str = Field(description="Project _id")
    name: str | None = Field(default=None, description="Optional label")
    description: str | None = Field(default=None, description="Optional description")


class TraceIdArg(BaseModel):
    id: str = Field(description="Traceability link _id")


class TracesByProjectArgs(BaseModel):
    projectID: str = Field(description="Project _id (injected from context)")


class TracesBySourceArgs(BaseModel):
    source: str = Field(description="Source element ObjectId")


class TracesByTargetArgs(BaseModel):
    targetID: str = Field(description="Target element ObjectId")


class TracesByEntityArgs(BaseModel):
    entityID: str = Field(description="Element ObjectId to look up")


class UpdateTraceArgs(BaseModel):
    id: str = Field(description="Traceability link _id")
    patch: dict = Field(
        description="Object with fields to update: name, description, source, targets"
    )


class AddTraceTargetArgs(BaseModel):
    id: str = Field(description="Traceability link _id")
    targetID: str = Field(description="Target element ObjectId to add")


class RemoveTraceTargetArgs(BaseModel):
    id: str = Field(description="Traceability link _id")
    targetID: str = Field(description="Target element ObjectId to remove")


class ResolveElementsArgs(BaseModel):
    ids: list[str] = Field(description="Array of element id strings to resolve")


class DeleteTracesByEntityArgs(BaseModel):
    entityID: str = Field(description="Element ObjectId — deletes all links where it appears")


# ============================================================================
# THE TABLE (~40 entries)
# ============================================================================

TOOL_SPECS: list[ToolSpec] = [
    # ── Projects (§7.1) ──
    ToolSpec(
        name="create_project",
        description=(
            "Creates a new project with the given name and optional description. "
            "Returns the created project with its ID."
        ),
        method="POST",
        path_template="/user/project/add/{userId}",
        path_params=["userId"],
        args_model=CreateProjectArgs,
        specialist="projects",
    ),
    ToolSpec(
        name="get_project",
        description=(
            "Gets detailed information about a specific project by its ID or name."
        ),
        method="GET",
        path_template="/user/project/get/{projectId}",
        path_params=["projectId"],
        args_model=GetProjectArgs,
        specialist="projects",
    ),

    # ── FMEA Model (§7.2) ──
    ToolSpec(
        name="create_fmea",
        description=(
            "Creates a new FMEA / FMECA / FMEDA model document. Returns the created model."
        ),
        method="POST",
        path_template="/modelling/fmea/model/",
        path_params=[],
        args_model=CreateFmeaArgs,
        specialist="fmea",
    ),
    ToolSpec(
        name="get_fmea",
        description="Gets an FMEA header (no rows).",
        method="GET",
        path_template="/modelling/fmea/model/{id}",
        path_params=["id"],
        args_model=FmeaIdArg,
        specialist="fmea",
    ),
    ToolSpec(
        name="get_fmea_bulk",
        description=(
            "Gets an FMEA header AND all its rows (sorted by row order, each row "
            "stamped with traceCount). The primary 'load everything' call."
        ),
        method="GET",
        path_template="/modelling/fmea/model/{id}/bulk",
        path_params=["id"],
        args_model=FmeaIdArg,
        specialist="fmea",
    ),
    ToolSpec(
        name="list_fmeas",
        description=(
            "Lists all FMEAs owned by or shared with the current user. "
            "Returns an array (merges owner + collaborator results)."
        ),
        method="GET",  # multi-call; handled specially in registry
        path_template="/modelling/fmea/model/getbyowner/{userId}",
        path_params=["userId"],
        args_model=ListFmeasArgs,
        specialist="fmea",
    ),
    ToolSpec(
        name="update_fmea",
        description=(
            "Updates safe fields on an FMEA header (name, description, analysisKind, "
            "subjectElement, linkedSysmlModel, ratingScheme). Cannot change owner, "
            "rows, elementId, or id."
        ),
        method="PUT",
        path_template="/modelling/fmea/model/{id}",
        path_params=["id"],
        args_model=UpdateFmeaArgs,
        specialist="fmea",
    ),
    ToolSpec(
        name="add_fmea_collaborator",
        description="Adds a collaborator to an FMEA (idempotent).",
        method="PUT",
        path_template="/modelling/fmea/model/{id}/addcollaborator",
        path_params=["id"],
        args_model=FmeaCollaboratorArgs,
        specialist="fmea",
    ),
    ToolSpec(
        name="remove_fmea_collaborator",
        description="Removes a collaborator from an FMEA.",
        method="DELETE",
        path_template="/modelling/fmea/model/{id}/removecollaborator/{userId}",
        path_params=["id", "userId"],
        args_model=FmeaCollaboratorArgs,
        specialist="fmea",
    ),
    ToolSpec(
        name="delete_fmea",
        description=(
            "Deletes an FMEA and cascades — removes every row, then deletes the header. "
            "Idempotent (returns null if already gone)."
        ),
        method="DELETE",
        path_template="/modelling/fmea/model/{id}",
        path_params=["id"],
        args_model=FmeaIdArg,
        specialist="fmea",
    ),

    # ── FMEA Rows (§7.3) ──
    ToolSpec(
        name="create_fmea_row",
        description=(
            "Creates one FMEA row. Derived fields (rpn, revisedRpn, modeCriticality, "
            "singlePointFailureRate) are computed server-side and must not be set."
        ),
        method="POST",
        path_template="/modelling/fmea/row/",
        path_params=[],
        args_model=CreateFmeaRowArgs,
        specialist="fmea",
    ),
    ToolSpec(
        name="bulk_create_fmea_rows",
        description=(
            "Inserts many rows into one FMEA in a single round-trip. Each row's "
            "elementId is regenerated server-side."
        ),
        method="POST",
        path_template="/modelling/fmea/row/bulk-create",
        path_params=[],
        args_model=BulkCreateFmeaRowsArgs,
        specialist="fmea",
    ),
    ToolSpec(
        name="bulk_update_fmea_rows",
        description=(
            "Applies many per-row patches in a single round-trip. Rows that don't "
            "exist are silently skipped. Returns the rows actually updated."
        ),
        method="POST",
        path_template="/modelling/fmea/row/bulk-update",
        path_params=[],
        args_model=BulkUpdateFmeaRowsArgs,
        specialist="fmea",
    ),
    ToolSpec(
        name="update_fmea_row",
        description=(
            "Updates one FMEA row. Derived fields are recomputed; restricted fields "
            "silently stripped."
        ),
        method="PUT",
        path_template="/modelling/fmea/row/{id}",
        path_params=["id"],
        args_model=UpdateFmeaRowArgs,
        specialist="fmea",
    ),
    ToolSpec(
        name="set_fmea_row_order",
        description=(
            "Reorders one row by setting its rowOrder. Other rows shift to keep the "
            "user-visible order consistent."
        ),
        method="PUT",
        path_template="/modelling/fmea/row/{id}/order",
        path_params=["id"],
        args_model=SetFmeaRowOrderArgs,
        specialist="fmea",
    ),
    ToolSpec(
        name="delete_fmea_row",
        description=(
            "Deletes one row and pulls its id from FMEAModel.rows. Does NOT "
            "auto-delete inbound traceability links."
        ),
        method="DELETE",
        path_template="/modelling/fmea/row/{id}",
        path_params=["id"],
        args_model=IdArg,
        specialist="fmea",
    ),
    ToolSpec(
        name="get_fmea_row_traces",
        description=(
            "Lists every traceability link touching this row, in both directions, "
            "with the other endpoint resolved to {id, type, name}."
        ),
        method="GET",
        path_template="/modelling/fmea/row/{id}/traces",
        path_params=["id"],
        args_model=FmeaRowTraceArgs,
        specialist="fmea",
    ),
    ToolSpec(
        name="add_fmea_row_trace",
        description=(
            "Appends a target to this row's outgoing trace doc (creates the doc on "
            "first call; idempotent)."
        ),
        method="POST",
        path_template="/modelling/fmea/row/{id}/traces",
        path_params=["id"],
        args_model=AddFmeaRowTraceArgs,
        specialist="fmea",
    ),
    ToolSpec(
        name="remove_fmea_row_trace",
        description=(
            "Pulls a target from the row's outgoing trace doc. The trace doc is "
            "auto-deleted when its last target is removed."
        ),
        method="DELETE",
        path_template="/modelling/fmea/row/{id}/traces/{targetId}",
        path_params=["id", "targetId"],
        args_model=RemoveFmeaRowTraceArgs,
        specialist="fmea",
    ),

    # ── FMEA Component Profile (§7.4) ──
    ToolSpec(
        name="list_component_profiles",
        description="Lists all component reliability profiles for the project.",
        method="GET",
        path_template="/modelling/fmea/component-profile/",
        path_params=[],
        args_model=ListComponentProfilesArgs,
        specialist="fmea",
    ),
    ToolSpec(
        name="upsert_component_profiles",
        description=(
            "Upserts many component profiles in one call. If any failure-mode "
            "distribution is invalid (doesn't sum to 1), returns 400 with "
            "data.offenders[] pinpointing the bad entries."
        ),
        method="POST",
        path_template="/modelling/fmea/component-profile/upsert-batch",
        path_params=[],
        args_model=UpsertComponentProfilesArgs,
        specialist="fmea",
    ),
    ToolSpec(
        name="delete_component_profile",
        description="Deletes one component profile by id.",
        method="DELETE",
        path_template="/modelling/fmea/component-profile/{id}",
        path_params=["id"],
        args_model=DeleteComponentProfileArgs,
        specialist="fmea",
    ),

    # ── FMEA Review (§7.5) ──
    ToolSpec(
        name="start_fmea_review",
        description=(
            "Starts a new AI Critique review of an FMEA (4 LLM checks). SYNCHRONOUS "
            "— blocks until all checks complete. Returns the persisted review with findings."
        ),
        method="POST",
        path_template="/modelling/fmea/review/",
        path_params=[],
        args_model=StartFmeaReviewArgs,
        specialist="fmea",
    ),
    ToolSpec(
        name="list_fmea_reviews",
        description="Lists past reviews of an FMEA, newest first.",
        method="GET",
        path_template="/modelling/fmea/review/",
        path_params=[],
        args_model=ListFmeaReviewsArgs,
        specialist="fmea",
    ),
    ToolSpec(
        name="get_fmea_review",
        description="Gets one review (with all embedded findings) by id.",
        method="GET",
        path_template="/modelling/fmea/review/{id}",
        path_params=["id"],
        args_model=IdArg,
        specialist="fmea",
    ),
    ToolSpec(
        name="set_fmea_finding_status",
        description=(
            "Marks one finding as accepted, dismissed, or pending. Dismissed-finding "
            "fingerprints are remembered across future reviews."
        ),
        method="PATCH",
        path_template="/modelling/fmea/review/{reviewId}/finding/{findingId}",
        path_params=["reviewId", "findingId"],
        args_model=SetFmeaFindingStatusArgs,
        specialist="fmea",
    ),

    # ── FMEA Export (§7.6) ──
    ToolSpec(
        name="export_fmea",
        description="Exports an FMEA to XLSX or DOCX. Returns a downloadable file.",
        method="GET",
        path_template="/modelling/fmea/export/{id}",
        path_params=["id"],
        args_model=ExportFmeaArgs,
        specialist="fmea",
    ),

    # ── Traceability (§7.7) ──
    ToolSpec(
        name="add_trace",
        description=(
            "Creates a traceability link from one source element to one or more "
            "targets in a project."
        ),
        method="POST",
        path_template="/modelling/traceability/add",
        path_params=[],
        args_model=AddTraceArgs,
        specialist="traceability",
    ),
    ToolSpec(
        name="get_trace",
        description="Gets one traceability link by id.",
        method="GET",
        path_template="/modelling/traceability/get/{id}",
        path_params=["id"],
        args_model=TraceIdArg,
        specialist="traceability",
    ),
    ToolSpec(
        name="list_traces_by_project",
        description="Lists all traceability links in a project.",
        method="GET",
        path_template="/modelling/traceability/getByProject/{projectID}",
        path_params=["projectID"],
        args_model=TracesByProjectArgs,
        specialist="traceability",
    ),
    ToolSpec(
        name="list_traces_by_source",
        description="Lists all traceability links where the given element is the source.",
        method="GET",
        path_template="/modelling/traceability/getBySource/{source}",
        path_params=["source"],
        args_model=TracesBySourceArgs,
        specialist="traceability",
    ),
    ToolSpec(
        name="list_traces_by_target",
        description="Lists all traceability links where the given element is among the targets.",
        method="GET",
        path_template="/modelling/traceability/getByTarget/{targetID}",
        path_params=["targetID"],
        args_model=TracesByTargetArgs,
        specialist="traceability",
    ),
    ToolSpec(
        name="list_traces_by_entity",
        description=(
            "Returns links where the given element appears as source AND as target. "
            "Shape: {asSource, asTarget}."
        ),
        method="GET",
        path_template="/modelling/traceability/getByEntity/{entityID}",
        path_params=["entityID"],
        args_model=TracesByEntityArgs,
        specialist="traceability",
    ),
    ToolSpec(
        name="get_digital_thread",
        description=(
            "Returns the V-Model digital-thread report for a project: phase coverage, "
            "cross-phase link matrix, and per-link source/target phase classification."
        ),
        method="GET",
        path_template="/modelling/traceability/digitalThread/{projectID}",
        path_params=["projectID"],
        args_model=TracesByProjectArgs,
        specialist="traceability",
    ),
    ToolSpec(
        name="update_trace",
        description=(
            "Updates safe fields on a traceability link (name, description, source, "
            "targets). projectID is not updatable. Returns the updateOne result, not "
            "the document."
        ),
        method="PUT",
        path_template="/modelling/traceability/update/{id}",
        path_params=["id"],
        args_model=UpdateTraceArgs,
        specialist="traceability",
    ),
    ToolSpec(
        name="add_trace_target",
        description="Adds a target to a traceability link (idempotent via $addToSet).",
        method="PUT",
        path_template="/modelling/traceability/addTarget/{id}",
        path_params=["id"],
        args_model=AddTraceTargetArgs,
        specialist="traceability",
    ),
    ToolSpec(
        name="remove_trace_target",
        description=(
            "Removes a target from a traceability link. NOTE: this is a DELETE-with-body "
            "that only edits the targets array — does NOT delete the link itself."
        ),
        method="DELETE",
        path_template="/modelling/traceability/removeTarget/{id}",
        path_params=["id"],
        args_model=RemoveTraceTargetArgs,
        specialist="traceability",
    ),
    ToolSpec(
        name="resolve_elements",
        description=(
            "Resolves a batch of element IDs to their {type, name} across all domain "
            "collections (SysML, GSN/CAE, FMEA, Ecore, Modelica, FMU, Digital Twin "
            "parts). Essential for rendering trace endpoints to humans."
        ),
        method="POST",
        path_template="/modelling/traceability/resolveElements",
        path_params=[],
        args_model=ResolveElementsArgs,
        specialist="traceability",
    ),
    ToolSpec(
        name="delete_trace",
        description=(
            "Deletes one traceability link by id and pulls it from the project's "
            "traceability_models."
        ),
        method="DELETE",
        path_template="/modelling/traceability/delete/{id}",
        path_params=["id"],
        args_model=TraceIdArg,
        specialist="traceability",
    ),
    ToolSpec(
        name="delete_traces_by_entity",
        description=(
            "Deletes every traceability link that has the given element as source OR "
            "as a target. Returns {deletedAsSource, deletedAsTarget}."
        ),
        method="DELETE",
        path_template="/modelling/traceability/deleteByEntity/{entityID}",
        path_params=["entityID"],
        args_model=DeleteTracesByEntityArgs,
        specialist="traceability",
    ),
]
