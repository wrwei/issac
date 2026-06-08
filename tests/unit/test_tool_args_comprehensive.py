"""Comprehensive validation tests for ALL tool argument models.

Covers all ~40+ args models that are not yet tested in test_schemas_validation.py,
plus boundary-value tests for models that are tested.
"""

import pytest
import pydantic

from app.tools.specs import (
    CreateProjectArgs,
    GetProjectArgs,
    ListProjectsArgs,
    CreateFmeaArgs,
    FmeaIdArg,
    IdArg,
    UpdateFmeaArgs,
    FmeaCollaboratorArgs,
    ListFmeasArgs,
    CreateFmeaRowArgs,
    BulkCreateFmeaRowsArgs,
    BulkUpdateFmeaRowsArgs,
    UpdateFmeaRowArgs,
    SetFmeaRowOrderArgs,
    FmeaRowTraceArgs,
    AddFmeaRowTraceArgs,
    RemoveFmeaRowTraceArgs,
    ListComponentProfilesArgs,
    UpsertComponentProfilesArgs,
    DeleteComponentProfileArgs,
    StartFmeaReviewArgs,
    ListFmeaReviewsArgs,
    SetFmeaFindingStatusArgs,
    ExportFmeaArgs,
    AddTraceArgs,
    TraceIdArg,
    TracesByProjectArgs,
    TracesBySourceArgs,
    TracesByTargetArgs,
    TracesByEntityArgs,
    UpdateTraceArgs,
    AddTraceTargetArgs,
    RemoveTraceTargetArgs,
    ResolveElementsArgs,
    DeleteTracesByEntityArgs,
)

from app.tools.eol_tools import EolSysmlArgs, EolGsnArgs


# ── Projects args models ──────────────────────────────────────────────────

class TestCreateProjectArgs:
    def test_minimal_valid(self):
        obj = CreateProjectArgs(userId="u1", name="Test Project")
        assert obj.userId == "u1"
        assert obj.name == "Test Project"
        assert obj.description is None

    def test_with_description(self):
        obj = CreateProjectArgs(userId="u1", name="P", description="A description")
        assert obj.description == "A description"

    def test_missing_userId_raises(self):
        with pytest.raises(pydantic.ValidationError):
            CreateProjectArgs(name="P")

    def test_missing_name_raises(self):
        with pytest.raises(pydantic.ValidationError):
            CreateProjectArgs(userId="u1")

    def test_very_long_name(self):
        long_name = "P" * 500
        obj = CreateProjectArgs(userId="u1", name=long_name)
        assert len(obj.name) == 500


class TestGetProjectArgs:
    def test_minimal_no_args(self):
        """Both projectId and projectName are optional."""
        obj = GetProjectArgs()
        assert obj.projectId is None
        assert obj.projectName is None

    def test_with_project_id(self):
        obj = GetProjectArgs(projectId="proj-001")
        assert obj.projectId == "proj-001"

    def test_with_project_name(self):
        obj = GetProjectArgs(projectName="AV System")
        assert obj.projectName == "AV System"

    def test_with_both(self):
        obj = GetProjectArgs(projectId="proj-001", projectName="AV System")
        assert obj.projectId == "proj-001"
        assert obj.projectName == "AV System"


class TestListProjectsArgs:
    def test_minimal_valid(self):
        obj = ListProjectsArgs(userId="u1")
        assert obj.userId == "u1"

    def test_missing_userId_raises(self):
        with pytest.raises(pydantic.ValidationError):
            ListProjectsArgs()


# ── FMEA Model args ───────────────────────────────────────────────────────

class TestFmeaIdArg:
    def test_minimal_valid(self):
        obj = FmeaIdArg(id="fmea-001")
        assert obj.id == "fmea-001"

    def test_missing_id_raises(self):
        with pytest.raises(pydantic.ValidationError):
            FmeaIdArg()


class TestIdArg:
    def test_minimal_valid(self):
        obj = IdArg(id="abc-123")
        assert obj.id == "abc-123"

    def test_missing_id_raises(self):
        with pytest.raises(pydantic.ValidationError):
            IdArg()


class TestListFmeasArgs:
    def test_minimal_valid(self):
        obj = ListFmeasArgs(userId="u1")
        assert obj.userId == "u1"


class TestFmeaCollaboratorArgs:
    def test_minimal_valid(self):
        obj = FmeaCollaboratorArgs(id="fmea-001", userId="user-002")
        assert obj.id == "fmea-001"
        assert obj.userId == "user-002"

    def test_missing_id_raises(self):
        with pytest.raises(pydantic.ValidationError):
            FmeaCollaboratorArgs(userId="u1")

    def test_missing_userId_raises(self):
        with pytest.raises(pydantic.ValidationError):
            FmeaCollaboratorArgs(id="fmea-001")


# ── FMEA Row args ─────────────────────────────────────────────────────────

class TestBulkCreateFmeaRowsArgs:
    def test_minimal_valid(self):
        obj = BulkCreateFmeaRowsArgs(fmeaModel="fmea-001", rows=[])
        assert obj.fmeaModel == "fmea-001"
        assert obj.rows == []

    def test_with_rows(self):
        rows = [
            {"rowOrder": 1, "itemLabel": "Item 1"},
            {"rowOrder": 2, "itemLabel": "Item 2"},
        ]
        obj = BulkCreateFmeaRowsArgs(fmeaModel="fmea-001", rows=rows)
        assert len(obj.rows) == 2

    def test_missing_fmeaModel_raises(self):
        with pytest.raises(pydantic.ValidationError):
            BulkCreateFmeaRowsArgs(rows=[])

    def test_missing_rows_raises(self):
        with pytest.raises(pydantic.ValidationError):
            BulkCreateFmeaRowsArgs(fmeaModel="fmea-001")


class TestBulkUpdateFmeaRowsArgs:
    def test_minimal_valid(self):
        obj = BulkUpdateFmeaRowsArgs(entries=[])
        assert obj.entries == []

    def test_with_entries(self):
        entries = [
            {"id": "row-001", "fields": {"severity": 9}},
            {"id": "row-002", "fields": {"itemLabel": "New Label"}},
        ]
        obj = BulkUpdateFmeaRowsArgs(entries=entries)
        assert len(obj.entries) == 2

    def test_missing_entries_raises(self):
        with pytest.raises(pydantic.ValidationError):
            BulkUpdateFmeaRowsArgs()


class TestUpdateFmeaRowArgs:
    def test_minimal_valid(self):
        obj = UpdateFmeaRowArgs(id="row-001", fields={})
        assert obj.id == "row-001"
        assert obj.fields == {}

    def test_missing_id_raises(self):
        with pytest.raises(pydantic.ValidationError):
            UpdateFmeaRowArgs(fields={})

    def test_missing_fields_raises(self):
        with pytest.raises(pydantic.ValidationError):
            UpdateFmeaRowArgs(id="row-001")


class TestSetFmeaRowOrderArgs:
    def test_minimal_valid(self):
        obj = SetFmeaRowOrderArgs(id="row-001", newOrder=5)
        assert obj.id == "row-001"
        assert obj.newOrder == 5

    def test_missing_id_raises(self):
        with pytest.raises(pydantic.ValidationError):
            SetFmeaRowOrderArgs(newOrder=5)

    def test_missing_newOrder_raises(self):
        with pytest.raises(pydantic.ValidationError):
            SetFmeaRowOrderArgs(id="row-001")

    def test_zero_order(self):
        obj = SetFmeaRowOrderArgs(id="row-001", newOrder=0)
        assert obj.newOrder == 0

    def test_negative_order(self):
        obj = SetFmeaRowOrderArgs(id="row-001", newOrder=-1)
        assert obj.newOrder == -1

    def test_large_order(self):
        obj = SetFmeaRowOrderArgs(id="row-001", newOrder=999999)
        assert obj.newOrder == 999999


class TestFmeaRowTraceArgs:
    def test_minimal_valid(self):
        obj = FmeaRowTraceArgs(id="row-001")
        assert obj.id == "row-001"


class TestAddFmeaRowTraceArgs:
    def test_minimal_valid(self):
        obj = AddFmeaRowTraceArgs(
            id="row-001", targetId="elem-req-001", projectId="proj-001"
        )
        assert obj.id == "row-001"
        assert obj.targetId == "elem-req-001"
        assert obj.projectId == "proj-001"

    def test_missing_targetId_raises(self):
        with pytest.raises(pydantic.ValidationError):
            AddFmeaRowTraceArgs(id="row-001", projectId="proj-001")

    def test_missing_projectId_raises(self):
        with pytest.raises(pydantic.ValidationError):
            AddFmeaRowTraceArgs(id="row-001", targetId="elem-req-001")


class TestRemoveFmeaRowTraceArgs:
    def test_minimal_valid(self):
        obj = RemoveFmeaRowTraceArgs(id="row-001", targetId="elem-req-001")
        assert obj.id == "row-001"
        assert obj.targetId == "elem-req-001"


# ── FMEA Component Profile args ───────────────────────────────────────────

class TestUpsertComponentProfilesArgs:
    def test_minimal_valid(self):
        obj = UpsertComponentProfilesArgs(projectId="proj-001", entries=[])
        assert obj.projectId == "proj-001"
        assert obj.entries == []

    def test_with_entries(self):
        entries = [{"partDefinition": "p1", "fit": 100.0, "failureModes": []}]
        obj = UpsertComponentProfilesArgs(projectId="proj-001", entries=entries)
        assert len(obj.entries) == 1

    def test_validation_error_with_invalid_entry(self):
        """Entry dict can contain anything — no nested validation."""
        obj = UpsertComponentProfilesArgs(
            projectId="proj-001", entries=[{"random": "stuff"}]
        )
        assert len(obj.entries) == 1


class TestDeleteComponentProfileArgs:
    def test_minimal_valid(self):
        obj = DeleteComponentProfileArgs(id="cp-001")
        assert obj.id == "cp-001"


# ── FMEA Review args ──────────────────────────────────────────────────────

class TestListFmeaReviewsArgs:
    def test_minimal_valid(self):
        obj = ListFmeaReviewsArgs(fmeaId="fmea-001")
        assert obj.fmeaId == "fmea-001"


class TestSetFmeaFindingStatusArgs:
    def test_minimal_valid(self):
        obj = SetFmeaFindingStatusArgs(
            reviewId="review-001", findingId="finding-001", status="accepted"
        )
        assert obj.reviewId == "review-001"
        assert obj.findingId == "finding-001"
        assert obj.status == "accepted"

    def test_all_status_values(self):
        for status in ("accepted", "dismissed", "pending"):
            obj = SetFmeaFindingStatusArgs(
                reviewId="r1", findingId="f1", status=status
            )
            assert obj.status == status

    def test_any_string_accepted_for_status(self):
        """Status field has no Literal constraint."""
        obj = SetFmeaFindingStatusArgs(
            reviewId="r1", findingId="f1", status="unknown-status"
        )
        assert obj.status == "unknown-status"


# ── FMEA Export args ──────────────────────────────────────────────────────

class TestExportFmeaArgs:
    def test_minimal_valid(self):
        obj = ExportFmeaArgs(id="fmea-001", format="xlsx")
        assert obj.id == "fmea-001"
        assert obj.format == "xlsx"

    def test_docx_format(self):
        obj = ExportFmeaArgs(id="fmea-001", format="docx")
        assert obj.format == "docx"

    def test_invalid_format_accepted_at_model_level(self):
        """Model doesn't validate format — server does."""
        obj = ExportFmeaArgs(id="fmea-001", format="pdf")
        assert obj.format == "pdf"


# ── Traceability args ─────────────────────────────────────────────────────

class TestTraceIdArg:
    def test_minimal_valid(self):
        obj = TraceIdArg(id="trace-001")
        assert obj.id == "trace-001"


class TestTracesByProjectArgs:
    def test_minimal_valid(self):
        obj = TracesByProjectArgs(projectID="proj-001")
        assert obj.projectID == "proj-001"

    def test_missing_projectID_raises(self):
        with pytest.raises(pydantic.ValidationError):
            TracesByProjectArgs()


class TestTracesBySourceArgs:
    def test_minimal_valid(self):
        obj = TracesBySourceArgs(source="elem-001")
        assert obj.source == "elem-001"


class TestTracesByTargetArgs:
    def test_minimal_valid(self):
        obj = TracesByTargetArgs(targetID="elem-002")
        assert obj.targetID == "elem-002"


class TestTracesByEntityArgs:
    def test_minimal_valid(self):
        obj = TracesByEntityArgs(entityID="elem-003")
        assert obj.entityID == "elem-003"


class TestUpdateTraceArgs:
    def test_minimal_valid(self):
        obj = UpdateTraceArgs(id="trace-001", patch={})
        assert obj.id == "trace-001"
        assert obj.patch == {}

    def test_with_patch_data(self):
        obj = UpdateTraceArgs(
            id="trace-001", patch={"name": "New Name", "description": "Updated"}
        )
        assert obj.patch["name"] == "New Name"


class TestAddTraceTargetArgs:
    def test_minimal_valid(self):
        obj = AddTraceTargetArgs(id="trace-001", targetID="elem-004")
        assert obj.id == "trace-001"
        assert obj.targetID == "elem-004"


class TestRemoveTraceTargetArgs:
    def test_minimal_valid(self):
        obj = RemoveTraceTargetArgs(id="trace-001", targetID="elem-004")
        assert obj.id == "trace-001"
        assert obj.targetID == "elem-004"


class TestDeleteTracesByEntityArgs:
    def test_minimal_valid(self):
        obj = DeleteTracesByEntityArgs(entityID="elem-005")
        assert obj.entityID == "elem-005"


# ── EOL args ──────────────────────────────────────────────────────────────

class TestEolArgsEdgeCases:
    def test_eol_sysml_with_script_only(self):
        obj = EolSysmlArgs(eolScript="var x = 1;")
        assert obj.eolScript == "var x = 1;"
        assert obj.sysmlModelId is None

    def test_eol_gsn_with_script_only(self):
        obj = EolGsnArgs(eolScript="var y = 2;")
        assert obj.eolScript == "var y = 2;"
        assert obj.gsnModelId is None

    def test_eol_sysml_with_long_script(self):
        long_script = "// EOL Script\n" * 1000
        obj = EolSysmlArgs(eolScript=long_script)
        assert len(obj.eolScript) > 10000

    def test_eol_gsn_empty_script(self):
        obj = EolGsnArgs(eolScript="")
        assert obj.eolScript == ""


# ── Boundary value tests ──────────────────────────────────────────────────

class TestCreateFmeaRowArgsBoundaries:
    def test_severity_zero(self):
        obj = CreateFmeaRowArgs(fmeaModel="fmea-001", rowOrder=1, severity=0)
        assert obj.severity == 0

    def test_severity_negative(self):
        obj = CreateFmeaRowArgs(fmeaModel="fmea-001", rowOrder=1, severity=-1.5)
        assert obj.severity == -1.5

    def test_occurrence_large(self):
        obj = CreateFmeaRowArgs(fmeaModel="fmea-001", rowOrder=1, occurrence=999.9)
        assert obj.occurrence == 999.9

    def test_detection_zero(self):
        obj = CreateFmeaRowArgs(fmeaModel="fmea-001", rowOrder=1, detection=0)
        assert obj.detection == 0

    def test_sm_coverage_bounds(self):
        """SM coverage 0..1 — model accepts any float."""
        obj_zero = CreateFmeaRowArgs(fmeaModel="f", rowOrder=1, smCoverage=0.0)
        obj_one = CreateFmeaRowArgs(fmeaModel="f", rowOrder=1, smCoverage=1.0)
        obj_over = CreateFmeaRowArgs(fmeaModel="f", rowOrder=1, smCoverage=1.5)
        assert obj_zero.smCoverage == 0.0
        assert obj_one.smCoverage == 1.0
        assert obj_over.smCoverage == 1.5

    def test_failure_rate_very_small(self):
        obj = CreateFmeaRowArgs(fmeaModel="f", rowOrder=1, failureRate=1e-9)
        assert obj.failureRate == 1e-9

    def test_all_fmeda_fields(self):
        """All FMEDA-specific fields should be accepted."""
        obj = CreateFmeaRowArgs(
            fmeaModel="fmea-001",
            rowOrder=1,
            safetyRelated=True,
            safetyMechanism="Watchdog Timer",
            smCoverage=0.99,
            failureCategory="DU",
            failureRate=1.5e-6,
            missionPhaseTime=7200.0,
            failureModeRatio=0.3,
            failureEffectProbability=0.5,
        )
        assert obj.safetyRelated is True
        assert obj.safetyMechanism == "Watchdog Timer"
        assert obj.smCoverage == 0.99
        assert obj.failureCategory == "DU"


class TestCreateFmeaArgsBoundaries:
    def test_rating_scheme_with_level_labels(self):
        scheme = {"min": 1, "max": 5, "levelLabels": ["VL", "L", "M", "H", "VH"]}
        obj = CreateFmeaArgs(name="Test", ratingScheme=scheme)
        assert obj.ratingScheme == scheme

    def test_rating_scheme_none_defaults(self):
        obj = CreateFmeaArgs(name="Test")
        assert obj.ratingScheme is None

    def test_analysis_kinds(self):
        for kind in ("FMEA", "FMECA", "FMEDA", "custom"):
            obj = CreateFmeaArgs(name="T", analysisKind=kind)
            assert obj.analysisKind == kind


class TestResolveElementsArgsBoundaries:
    def test_ids_empty_array(self):
        obj = ResolveElementsArgs(ids=[])
        assert obj.ids == []

    def test_ids_many_elements(self):
        obj = ResolveElementsArgs(ids=[f"elem-{i:04d}" for i in range(100)])
        assert len(obj.ids) == 100

    def test_ids_with_mixed_types(self):
        obj = ResolveElementsArgs(ids=["row-001", "req-001", "part-001", "unknown-001"])
        assert len(obj.ids) == 4


class TestAddTraceArgsBoundaries:
    def test_multiple_targets(self):
        obj = AddTraceArgs(
            source="elem-001",
            targets=[f"elem-{i:03d}" for i in range(50)],
            projectID="proj-001",
        )
        assert len(obj.targets) == 50

    def test_optional_name_and_description(self):
        obj = AddTraceArgs(
            source="elem-001",
            targets=["elem-002"],
            projectID="proj-001",
        )
        assert obj.name is None
        assert obj.description is None

    def test_with_name_and_description(self):
        obj = AddTraceArgs(
            source="elem-001",
            targets=["elem-002"],
            projectID="proj-001",
            name="My Link",
            description="Linking requirement to design",
        )
        assert obj.name == "My Link"
        assert obj.description == "Linking requirement to design"


# ── pydantic coercion tests ───────────────────────────────────────────────

class TestPydanticCoercion:
    def test_int_to_float_coercion(self):
        """Int values should be accepted for float fields, coerced to float."""
        obj = CreateFmeaRowArgs(
            fmeaModel="f", rowOrder=1, severity=8, occurrence=3, detection=5
        )
        # Pydantic v2 coerces int → float for float fields
        assert isinstance(obj.severity, float)
        assert obj.severity == 8.0
        assert obj.occurrence == 3.0
        assert obj.detection == 5.0

    def test_string_int_coercion_raises(self):
        """String numbers are NOT coerced for int fields."""
        with pytest.raises(pydantic.ValidationError):
            CreateFmeaRowArgs(fmeaModel="f", rowOrder="not-a-number")

    def test_extra_fields_ignored_on_model(self):
        """Extra fields are ignored by pydantic with extra='ignore'."""
        # All spec models have default extra behavior
        obj = CreateFmeaArgs(name="Test", unknown_field="should be ignored")
        assert obj.name == "Test"
        with pytest.raises(AttributeError):
            obj.unknown_field
