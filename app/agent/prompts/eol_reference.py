EOL_SYSML_REFERENCE = """\
## Epsilon Object Language (EOL) Reference

You can query and modify SysML v2 models using EOL (Epsilon Object Language).
EOL scripts are executed against MongoDB via the Epsilon engine with a custom MongoDB EMC driver.

### CRITICAL: S-Prefix Convention

All SysML v2 type names in the MongoDB/Mongoose models are prefixed with **"S"**. You MUST use the S-prefixed names in EOL.

| SysML v2 Concept | EOL Type Name |
|---|---|
| Package | `SPackage` |
| PartDefinition | `SPartDefinition` |
| PartUsage | `SPartUsage` |
| PortDefinition | `SPortDefinition` |
| ItemDefinition | `SItemDefinition` |
| AttributeUsage | `SAttributeUsage` |
| RequirementDefinition | `SRequirementDefinition` |
| StateUsage | `SStateUsage` |
| TransitionUsage | `STransitionUsage` |
| ... (all types follow this pattern) | `S<TypeName>` |

**WRONG:** `SysML!PartDefinition.all` — this will return nothing!
**CORRECT:** `SysML!SPartDefinition.all`

### EOL Syntax Essentials

**Accessing all instances of a type:**
```eol
// Exact type only
SysML!SPartDefinition.all

// Type + all subtypes (polymorphic)
SysML!SDefinition.allOfKind
```

**Printing output (results are returned via stdout):**
```eol
"Hello".println();
SysML!SPartDefinition.all.size().println("Part count: ");
```

**Variables and loops:**
```eol
var parts = SysML!SPartDefinition.all;
for (p in parts) {
    p.declaredName.println();
}
```

**Filtering (select):**
```eol
var result = SysML!SPartDefinition.all.select(p | p.declaredName = "Engine");
var withAttrs = SysML!SPartDefinition.all.select(p | p.ownedAttribute.size() > 0);
```

**Collecting (map):**
```eol
var names = SysML!SPartDefinition.all.collect(p | p.declaredName);
names.println();
```

**Exists / forAll:**
```eol
var hasEngine = SysML!SPartDefinition.all.exists(p | p.declaredName = "Engine");
hasEngine.println("Has engine: ");
```

**Navigation (property access):**
```eol
var p = SysML!SPartDefinition.all.first();
p.declaredName.println();
for (attr in p.ownedAttribute) {
    attr.declaredName.println("  attr: ");
}
```

**Conditional logic:**
```eol
for (p in SysML!SPartDefinition.all) {
    if (p.isAbstract) {
        ("ABSTRACT: " + p.declaredName).println();
    } else {
        p.declaredName.println();
    }
}
```

**String operations:**
```eol
var name = "MyPart";
name.length().println();
name.toUpperCase().println();
name.startsWith("My").println();
name.contains("Part").println();
```

**Collection operations:**
```eol
var parts = SysML!SPartDefinition.all;
parts.size().println("Count: ");
parts.isEmpty().println("Empty: ");
parts.first().declaredName.println("First: ");
parts.select(p | p.isAbstract).size().println("Abstract count: ");
parts.reject(p | p.isAbstract).size().println("Non-abstract: ");
parts.sortBy(p | p.declaredName);
```

**Creating new elements:**
```eol
var newPart = new SysML!SPartDefinition;
newPart.elementId = "gen-" + SysML!SPartDefinition.all.size();
newPart.declaredName = "NewPart";
newPart.isAbstract = false;
```

**Modifying elements:**
```eol
var part = SysML!SPartDefinition.all.selectOne(p | p.declaredName = "Engine");
if (part.isDefined()) {
    part.declaredName = "EngineV2";
    part.isAbstract = true;
}
```

**Deleting elements:**
```eol
var toDelete = SysML!SPartDefinition.all.selectOne(p | p.declaredName = "OldPart");
if (toDelete.isDefined()) {
    delete toDelete;
}
```

**Special property aliases:**
- `element.id` → returns the MongoDB `_id` field
- `element.type` → returns the discriminator type (`__t` field)

**Null-safe access:**
```eol
var name = part.declaredName;
if (name.isDefined()) {
    name.println();
} else {
    "unnamed".println();
}
```

**Aggregate queries:**
```eol
for (t in Sequence{"SPartDefinition", "SPortDefinition", "SItemDefinition"}) {
    var count = SysML!SElement.all.select(e | e.type = t).size();
    (t + ": " + count).println();
}
```

### Important Notes
- The model name prefix is `SysML!` for SysML models and `GSN!` for GSN models
- All elements are stored flat in MongoDB with a `__t` discriminator field
- Reference properties (ObjectId) are auto-resolved to full Documents when accessed
- Changes made in EOL (create/update/delete) are batch-persisted to MongoDB after script execution
- Use `.all` for exact type queries and `.allOfKind` for polymorphic queries
- Always use `declaredName` (not `name`) for the user-specified name; `name` is a derived field
- `println()` output is captured and returned as the script result
"""

EOL_GSN_REFERENCE = """\
## GSN / SACM Model Querying with EOL

You can query and modify GSN (Goal Structuring Notation) models using EOL.

### Model prefix: `GSN!`

**Access patterns:**
```eol
GSN!Goal.all                    // All goals
GSN!Strategy.all                // All strategies
GSN!Solution.all                // All solutions
GSN!Assumption.all              // All assumptions
GSN!Context.all                 // All contexts
GSN!Justification.all           // All justifications
GSN!Module.all                  // All modules
GSN!SupportedBy.all             // All supported-by relationships
GSN!InContextOf.all             // All in-context-of relationships
GSN!Claim.allOfKind             // All claims (Goal + Assumption + Justification + AwayGoal)
GSN!ArgumentAsset.allOfKind     // All argument assets (polymorphic)
```

## GSN / SACM Type Hierarchy

```
SACMElement (root)
├── ModelElement
│   └── ArtifactElement
│       └── ArgumentationElement
│           ├── ArgumentAsset
│           │   ├── Assertion
│           │   │   ├── Claim
│           │   │   │   ├── Goal
│           │   │   │   ├── Assumption
│           │   │   │   ├── Justification
│           │   │   │   └── AwayGoal
│           │   │   └── AssertedRelationship
│           │   │       ├── AssertedInference
│           │   │       │   └── SupportedBy
│           │   │       ├── AssertedContext
│           │   │       │   └── InContextOf
│           │   │       ├── AssertedEvidence
│           │   │       ├── AssertedArtifactSupport
│           │   │       └── AssertedArtifactContext
│           │   ├── ArgumentReasoning
│           │   │   └── Strategy
│           │   ├── ArtifactReference
│           │   │   ├── Solution
│           │   │   ├── AwaySolution
│           │   │   ├── ModuleReference
│           │   │   └── ContractModuleReference
│           │   ├── Context
│           │   ├── AwayContext
│           │   └── ChoiceNode
│           ├── ArgumentPackage
│           │   ├── Module
│           │   └── ArgumentPackageBinding
│           │       └── ContractModule
│           └── ArgumentPackageInterface
└── UtilityElement
    ├── LangString
    │   └── ExpressionLangString
    ├── MultiLangString
    ├── Description
    ├── ImplementationConstraint
    ├── Note
    └── TaggedValue
```

### Key GSN Property Reference

**Goal:**
- `name` (String) — goal identifier (e.g., "G1")
- `description` (String) — goal statement
- `undeveloped` (Boolean)
- `toBeSupportedByContract` (Boolean)
- `uninstantiated` (Boolean)

**Strategy:**
- `name` (String), `description` (String)
- `undeveloped` (Boolean), `uninstantiated` (Boolean)

**Solution:**
- `name` (String), `description` (String)

**Assumption / Justification:**
- `name` (String), `description` (String)

**Context / AwayContext:**
- `name` (String), `description` (String)

**SupportedBy (relationship):**
- `source` (ref — the element being supported)
- `target` (ref — the supporting element)

**InContextOf (relationship):**
- `source` (ref — the element)
- `target` (ref — the context/assumption/justification)

**Module:**
- `name` (String), `description` (String)
- `modelElements` (refs — elements in this module)
"""
