# EOL reference — appended to mode prompts at build time

**Source:** `principia_prototype/server/core/services/ai/prompts/eolReference.js`

This file holds two exports:
- **`EOL_SYSML_REFERENCE`** — appended to `domain_model`, `requirement`, `state_machine` mode prompts.
- **`EOL_GSN_REFERENCE`** — appended to `gsn` mode prompt.

Each section's body between the markers is the literal string the corresponding Python constant should hold (e.g. `eol_reference.EOL_SYSML_REFERENCE`, `eol_reference.EOL_GSN_REFERENCE`).

---

## `EOL_SYSML_REFERENCE`

<!-- BEGIN_SYSML -->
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
// Select parts with a specific name
var result = SysML!SPartDefinition.all.select(p | p.declaredName = "Engine");

// Select elements that have owned attributes
var withAttrs = SysML!SPartDefinition.all.select(p | p.ownedAttribute.size() > 0);
```

**Collecting (map):**
```eol
// Get all part names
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
// Access a property
var p = SysML!SPartDefinition.all.first();
p.declaredName.println();

// Navigate references (ObjectId references are auto-resolved to Documents)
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
// The element is persisted to MongoDB when the script completes
```

**Modifying elements:**
```eol
var part = SysML!SPartDefinition.all.selectOne(p | p.declaredName = "Engine");
if (part.isDefined()) {
    part.declaredName = "EngineV2";
    part.isAbstract = true;
    // Changes are persisted to MongoDB when the script completes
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
// Count by type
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

## SysML v2 Type Hierarchy (174+ types)

The model name prefix is `SysML!`. Types are stored in the `selements` MongoDB collection.

```
SElement (root)
├── SNamespace
│   ├── SPackage
│   │   └── SLibraryPackage
│   └── SType
│       ├── SClassifier
│       │   ├── SClass
│       │   ├── SDataType
│       │   ├── SStructure
│       │   │   └── SMetaclass
│       │   ├── SAssociation
│       │   │   ├── SAssociationStructure
│       │   │   └── SInteraction
│       │   ├── SBehavior
│       │   │   ├── SFunction
│       │   │   │   └── SPredicate
│       │   └── SDefinition
│       │       ├── SAttributeDefinition
│       │       │   └── SEnumerationDefinition
│       │       └── SOccurrenceDefinition
│       │           ├── SItemDefinition
│       │           │   ├── SMetadataDefinition
│       │           │   └── SPartDefinition
│       │           │       ├── SConnectionDefinition
│       │           │       │   ├── SAllocationDefinition
│       │           │       │   └── SInterfaceDefinition
│       │           │       ├── SRenderingDefinition
│       │           │       └── SViewDefinition
│       │           ├── SPortDefinition
│       │           │   └── SConjugatedPortDefinition
│       │           ├── SActionDefinition
│       │           │   ├── SFlowDefinition
│       │           │   ├── SStateDefinition
│       │           │   └── SCalculationDefinition
│       │           │       └── SCaseDefinition
│       │           │           ├── SAnalysisCaseDefinition
│       │           │           ├── SUseCaseDefinition
│       │           │           └── SVerificationCaseDefinition
│       │           └── SConstraintDefinition
│       │               └── SRequirementDefinition
│       │                   ├── SConcernDefinition
│       │                   └── SViewpointDefinition
│       └── SFeature
│           ├── SMultiplicity
│           │   └── SMultiplicityRange
│           ├── SStep
│           │   └── SExpression
│           │       ├── SBooleanExpression
│           │       │   └── SInvariant
│           │       ├── SFeatureReferenceExpression
│           │       ├── SMetadataAccessExpression
│           │       ├── SNullExpression
│           │       ├── SLiteralExpression
│           │       │   ├── SLiteralBoolean
│           │       │   ├── SLiteralInfinity
│           │       │   ├── SLiteralInteger
│           │       │   ├── SLiteralRational
│           │       │   └── SLiteralString
│           │       └── SInstantiationExpression
│           │           ├── SConstructorExpression
│           │           └── SInvocationExpression
│           │               ├── STriggerInvocationExpression
│           │               └── SOperatorExpression
│           │                   ├── SCollectExpression
│           │                   ├── SFeatureChainExpression
│           │                   ├── SIndexExpression
│           │                   └── SSelectExpression
│           ├── SConnector
│           │   ├── SBindingConnector
│           │   ├── SSuccession
│           │   └── SFlow
│           │       └── SSuccessionFlow
│           ├── SFlowEnd
│           ├── SMetadataFeature
│           ├── SPayloadFeature
│           └── SUsage
│               ├── SAttributeUsage
│               │   └── SEnumerationUsage
│               ├── SReferenceUsage
│               ├── SOccurrenceUsage
│               │   ├── SItemUsage
│               │   │   ├── SMetadataUsage
│               │   │   └── SPartUsage
│               │   │       ├── SRenderingUsage
│               │   │       └── SViewUsage
│               │   ├── SPortUsage
│               │   ├── SEventOccurrenceUsage
│               │   ├── SActionUsage
│               │   │   ├── SAcceptActionUsage
│               │   │   ├── SAssignmentActionUsage
│               │   │   ├── SIfActionUsage
│               │   │   ├── SPerformActionUsage
│               │   │   ├── SSendActionUsage
│               │   │   ├── STerminateActionUsage
│               │   │   ├── STransitionUsage
│               │   │   ├── SControlNode
│               │   │   │   ├── SDecisionNode
│               │   │   │   ├── SForkNode
│               │   │   │   ├── SJoinNode
│               │   │   │   └── SMergeNode
│               │   │   ├── SStateUsage
│               │   │   │   └── SExhibitStateUsage
│               │   │   ├── SLoopActionUsage
│               │   │   │   ├── SForLoopActionUsage
│               │   │   │   └── SWhileLoopActionUsage
│               │   │   └── SCalculationUsage
│               │   │       └── SCaseUsage
│               │   │           ├── SAnalysisCaseUsage
│               │   │           ├── SUseCaseUsage
│               │   │           │   └── SIncludeUseCaseUsage
│               │   │           └── SVerificationCaseUsage
│               │   └── SConstraintUsage
│               │       ├── SAssertConstraintUsage
│               │       └── SRequirementUsage
│               │           ├── SSatisfyRequirementUsage
│               │           ├── SConcernUsage
│               │           └── SViewpointUsage
│               └── SConnectorAsUsage
│                   ├── SBindingConnectorAsUsage
│                   ├── SSuccessionAsUsage
│                   ├── SConnectionUsage
│                   │   ├── SAllocationUsage
│                   │   └── SInterfaceUsage
│                   └── SFlowUsage
│                       └── SSuccessionFlowUsage
├── SRelationship
│   ├── SAnnotation
│   ├── SDependency
│   ├── SDifferencing
│   ├── SDisjoining
│   ├── SFeatureChaining
│   ├── SFeatureInverting
│   ├── SIntersecting
│   ├── STypeFeaturing
│   ├── SUnioning
│   ├── SConjugation
│   │   └── SPortConjugation
│   ├── SSpecialization
│   │   ├── SSubclassification
│   │   ├── SFeatureTyping
│   │   │   └── SConjugatedPortTyping
│   │   └── SSubsetting
│   │       ├── SCrossSubsetting
│   │       ├── SRedefinition
│   │       └── SReferenceSubsetting
│   ├── SImport
│   │   ├── SMembershipImport
│   │   │   └── SMembershipExpose
│   │   ├── SNamespaceImport
│   │   │   └── SNamespaceExpose
│   │   └── SExpose
│   └── SMembership
│       └── SOwningMembership
│           ├── SFeatureValue
│           ├── SVariantMembership
│           ├── SElementFilterMembership
│           └── SFeatureMembership
│               ├── SEndFeatureMembership
│               ├── SObjectiveMembership
│               ├── SStateSubactionMembership
│               ├── STransitionFeatureMembership
│               ├── SViewRenderingMembership
│               ├── SResultExpressionMembership
│               └── SParameterMembership
│                   ├── SActorMembership
│                   ├── SStakeholderMembership
│                   ├── SSubjectMembership
│                   └── SReturnParameterMembership
│               └── SRequirementConstraintMembership
│                   ├── SFramedConcernMembership
│                   └── SRequirementVerificationMembership
└── SAnnotatingElement
    ├── SComment
    │   └── SDocumentation
    └── STextualRepresentation
```

### Key SysML Property Reference

**Common fields (all SElement subtypes):**
- `elementId` (String) — unique identifier
- `declaredName` (String) — user-specified name
- `declaredShortName` (String) — short name / alias
- `name` (String) — derived name
- `qualifiedName` (String) — fully qualified path (e.g., "Package1::PartA")
- `type` → alias for `__t` discriminator field
- `id` → alias for `_id` MongoDB ObjectId

**SPackage:**
- `packageName` (String), `ownedMembership` (refs), `member` (refs)

**SPartDefinition / SItemDefinition / SPortDefinition:**
- `isAbstract` (Boolean), `isIndividual` (Boolean), `isVariation` (Boolean)
- `ownedAttribute` (refs → SAttributeUsage[])
- `ownedPart` (refs → SPartUsage[])
- `ownedPort` (refs → SPortUsage[])
- `ownedItem` (refs → SItemUsage[])
- `ownedInterface` (refs → SInterfaceUsage[])
- `ownedSpecialization` (refs → SSpecialization[])
- `ownedSubclassification` (refs → SSubclassification[])

**SPartUsage / SItemUsage / SPortUsage:**
- `definition` (refs → Definition[])
- `isComposite` (Boolean), `isReadOnly` (Boolean)

**SAttributeDefinition / SAttributeUsage:**
- `isAbstract` (Boolean), `isDerived` (Boolean), `isReadOnly` (Boolean)

**SRequirementDefinition:**
- `reqId` (String), `text` (String[])
- `subjectParameter` (ref), `actorParameter` (refs), `stakeholderParameter` (refs)
- `assumedConstraint` (refs), `requiredConstraint` (refs)

**SRequirementUsage:**
- `definition` (refs → RequirementDefinition[])

**SStateUsage:**
- `isInitial` (Boolean), `isFinal` (Boolean), `isComposite` (Boolean)
- `entryAction` (ref), `doAction` (ref), `exitAction` (ref)
- `ownedTransition` (refs → STransitionUsage[])

**STransitionUsage:**
- `source` (ref → SStateUsage), `target` (ref → SStateUsage)
- `trigger` (ref), `guard` (ref), `effect` (ref)

**SSpecialization / SSubclassification:**
- `general` (ref — the supertype), `specific` (ref — the subtype)

**SFeatureTyping:**
- `typedFeature` (ref), `type` (ref — the definition)

**SFeatureMembership / SOwningMembership:**
- `memberElement` (ref), `ownedMemberElement` (ref)
- `membershipOwningNamespace` (ref)

**SDocumentation:**
- `body` (String) — documentation text
- `annotatedElement` (ref)
<!-- END_SYSML -->

---

## `EOL_GSN_REFERENCE`

<!-- BEGIN_GSN -->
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
<!-- END_GSN -->
