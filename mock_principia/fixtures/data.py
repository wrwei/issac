"""Canned fixture data for the mock Principia backend."""

PROJECTS = [
    {
        "_id": "proj-001",
        "name": "AV System",
        "description": "Autonomous vehicle safety analysis",
        "owner": "user-001",
        "collaborators": [],
        "phases": [
            {"phase_name": "Requirements", "models": []},
            {"phase_name": "Architecture", "models": []},
            {"phase_name": "System Design", "models": []},
            {"phase_name": "Subsystem Design", "models": []},
            {"phase_name": "Module Design", "models": []},
            {"phase_name": "Implementation", "models": []},
            {"phase_name": "Inspections", "models": []},
            {"phase_name": "Integration", "models": []},
            {"phase_name": "Readiness", "models": []},
            {"phase_name": "Acceptance", "models": []},
        ],
        "createdAt": "2026-06-01T10:00:00.000Z",
        "updatedAt": "2026-06-01T10:00:00.000Z",
    },
    {
        "_id": "proj-002",
        "name": "Hydrogen Plant",
        "description": "Green hydrogen production facility",
        "owner": {"_id": "user-002", "name": "Bob"},
        "collaborators": ["user-001"],
        "phases": [],
        "createdAt": "2026-05-15T08:30:00.000Z",
        "updatedAt": "2026-05-15T08:30:00.000Z",
    },
]

FMEA_MODELS = [
    {
        "_id": "fmea-001",
        "elementId": "elem-fmea-001",
        "name": "Braking System FMEA",
        "description": "FMEA for the electronic braking subsystem",
        "owner": "user-001",
        "collaborators": [],
        "analysisKind": "FMEA",
        "ratingScheme": {"min": 1, "max": 10},
        "rows": ["row-001", "row-002"],
        "createdAt": "2026-06-02T14:00:00.000Z",
    },
    {
        "_id": "fmea-002",
        "elementId": "elem-fmea-002",
        "name": "Battery FMEDA",
        "description": "FMEDA for Li-ion battery pack",
        "owner": "user-001",
        "analysisKind": "FMEDA",
        "rows": [],
        "createdAt": "2026-06-03T09:00:00.000Z",
    },
]

FMEA_ROWS = [
    {
        "_id": "row-001",
        "elementId": "elem-row-001",
        "fmeaModel": "fmea-001",
        "rowOrder": 1,
        "itemLabel": "Brake Caliper",
        "function": "Apply clamping force to brake disc",
        "failureMode": "Caliper seizure",
        "cause": "Corrosion due to road salt",
        "effectLocal": "Uneven pad wear",
        "effectNextHigher": "Reduced braking on one wheel",
        "effectEnd": "Increased stopping distance",
        "severity": 8,
        "occurrence": 3,
        "detection": 5,
        "rpn": 120,
        "currentControls": "Annual inspection",
        "traceCount": 0,
    },
    {
        "_id": "row-002",
        "elementId": "elem-row-002",
        "fmeaModel": "fmea-001",
        "rowOrder": 2,
        "itemLabel": "Brake Pad",
        "function": "Provide friction surface",
        "failureMode": "Excessive wear",
        "cause": "High-duty cycling",
        "effectLocal": "Reduced pad thickness",
        "effectNextHigher": "Metal-on-metal contact",
        "effectEnd": "Brake failure",
        "severity": 9,
        "occurrence": 4,
        "detection": 3,
        "rpn": 108,
        "currentControls": "Wear sensor indicator",
        "traceCount": 1,
    },
]

COMPONENT_PROFILES = [
    {
        "_id": "cp-001",
        "project": "proj-001",
        "partDefinition": "part-def-001",
        "fit": 120.0,
        "failureModes": [
            {"name": "Open circuit", "distribution": 0.4},
            {"name": "Short circuit", "distribution": 0.35},
            {"name": "Parameter drift", "distribution": 0.25},
        ],
    },
]

REVIEWS = [
    {
        "_id": "review-001",
        "fmeaModel": "fmea-001",
        "requestedBy": "user-001",
        "startedAt": "2026-06-04T10:00:00.000Z",
        "finishedAt": "2026-06-04T10:00:30.000Z",
        "status": "complete",
        "modelVersion": "claude-opus-4-7",
        "findings": [
            {
                "_id": "finding-001",
                "check": "coverage",
                "targetRow": "row-001",
                "fingerprint": "fp-cov-001",
                "rationale": "Missing row for brake fluid failure mode",
                "status": "pending",
            },
        ],
    },
]

TRACEABILITY_LINKS = [
    {
        "_id": "trace-001",
        "name": "Req-to-FMEA",
        "description": "Links safety requirement to FMEA row",
        "source": "elem-req-001",
        "targets": ["elem-row-001"],
        "projectID": "proj-001",
    },
]
