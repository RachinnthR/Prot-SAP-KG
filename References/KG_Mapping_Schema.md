# KG Mapping Schema — USDM ↔ SADM Knowledge Graph

**Purpose:** Define every node, edge, and cardinality in the USDM–SADM knowledge graph.
The graph serves as a prediction oracle: given a set of protocol anchors (indication, intervention,
endpoint type, activity), look up what SAP content is required, what statistical methods are
typically used, and what SADM classes must be instantiated.

**Validated against:** `PROT_001_usdm_4.0_combined.json`, `SAP_001_sadm_mapping.json`,
`USDM_SAP_extension_v6.yaml`

---

## 1. Node Taxonomy

### 1.1 USDM Nodes (Protocol — Source Layer)

| Node | Description | Instance Example |
|---|---|---|
| `BusinessTherapeuticArea` (BTA) | Indication / disease area from `version.businessTherapeuticAreas[]` | Hematological malignancy |
| `StudyIntervention` | Investigational product from `version.studyInterventions[]` | Omidubicel CF/NF |
| `StudyArm` | Treatment arm from `studyDesign.arms[]` | Omidubicel Transplantation |
| `StudyEpoch` | Study phase from `studyDesign.epochs[]` | Screening, Transplantation, Follow-up |
| `StudyCell` | Arm × Epoch intersection from `studyDesign.studyCells[]` | Single-arm × Follow-up |
| `Objective` | Scientific question from `studyDesign.objectives[]` | Primary Efficacy Objective |
| `Endpoint` | Measurable variable nested in `objective.endpoints[]` | Time to Neutrophil Engraftment |
| `Estimand` | Estimand from `studyDesign.estimands[]` | Primary Estimand — TTE Engraftment |
| `AnalysisPopulation` | Population from `studyDesign.analysisPopulations[]` | Omidubicel Transplanted Population |
| `Activity` | SOA row from `studyDesign.activities[]`; carries `cdashDomain` + `category` extension attrs | CBC Post-Transplant (LB / LABORATORY) |
| `Encounter` | Scheduled visit from `studyDesign.encounters[]` | Day 42, Day 100 |
| `EligibilityCriterionItem` | I/E criterion from `version.eligibilityCriterionItems[]` | Age ≥ 12 years |

### 1.2 SADM Nodes (SAP — Output Layer)

| Node | Description | Cardinality on StudyDesign |
|---|---|---|
| `StudyDefinitionDocument` | SAP document identity, version, type | 1 |
| `NarrativeContent` | Unstructured SAP prose sections | 0..* |
| `Objective` | SAP objective (inherits from USDM, extended) | 1..* |
| `Endpoint` | SAP endpoint (inherits + `isPrimaryEndpointFlag`, `endpointType`) | 1..* |
| `StudyArm` | SAP arm (inherited from USDM) | 1..* |
| `StudyIntervention` | SAP intervention (inherited + `dose`, `route`) | 1..* |
| `StudyEpoch` | SAP epoch (inherited; may collapse USDM epochs) | 1..* |
| `PopulationDefinition` | Narrative-level population definition | 0..* |
| `AnalysisPopulation` | Formal analysis population (ITT, Safety, PP) | 1..* |
| `SubgroupAnalysis` | Pre-specified subgroup analysis | 0..* |
| `DataHandlingConvention` | Visit windows, study day calc, derived variable rules | 1 |
| `MissingDataStrategy` | Missing data / imputation rules per endpoint type | 1..* |
| `IntercurrentEvent` | ICH E9(R1) intercurrent event within an Estimand | 1..* per Estimand |
| `Estimand` | SAP estimand (extended: `summaryMeasure`, `populationLevelSummary`) | 1..* |
| `SampleSizeDetermination` | Sample size rationale, power, assumptions | 1 |
| `AnalysisSoftware` | Statistical software declaration | 1..* |
| `StatisticalHypothesis` | Formal null/alternative hypothesis | 0..* |
| `MultiplicityAdjustment` | Type I error control procedure | 0..* |
| `CensoringRule` | Event definition + censoring rule for TTE endpoints | 0..* |
| `StatisticalAnalysisApproach` (SAA) | Statistical method linked to an Estimand | 1..* |
| `SensitivityAnalysis` | Robustness analysis mirroring primary SAA | 0..* |
| `AssumptionCheck` | Model assumption verification (PH, normality, etc.) | 0..* |
| `StratificationFactor` | Randomisation stratification factor | 0..* |
| `InterimAnalysisDefinition` | Pre-specified interim look or stopping rule | 0..* |
| `SafetyAnalysisFramework` | Safety analysis structure, coding dictionary, grading | 0..1 |
| `AdverseEventDefinition` | Individual AE/SAE/AESI definition | 0..* |
| `ClinicalSignificanceCriteria` | Lab / vital sign markedly abnormal thresholds | 0..* |
| `ProtocolDeviationHandling` | Protocol deviation categorisation and impact | 0..1 |

---

## 2. Edge Taxonomy

Edges are grouped into three domains. Each entry specifies: `From → To`, relationship label,
cardinality (From side : To side), source classification, and prediction relevance.

**Source classifications:**
- `native` — exists in the USDM or SADM schema as a formal attribute
- `inferred` — logically derivable from the data but not a named schema attribute
- `new` — does not exist in either schema; added to close the KG
- `bridge` — crosses the USDM/SADM boundary

**Cardinality notation:** `m..n : p..q` means one instance of From relates to p..q instances of To.

---

### Domain A — Within USDM

| From | → | To | Label | Cardinality | Source |
|---|---|:---:|---|---|---|
| BTA | → | Objective | `contextualizes` | 1..* : 0..* | inferred |
| BTA | → | StudyIntervention | `treatedWith` | 1..* : 1..* | inferred |
| StudyIntervention | → | StudyCell | `scheduledIn` | 1..* : 0..* | native |
| StudyIntervention | → | Objective | `motivates` | 1..* : 0..* | inferred |
| StudyArm | → | StudyCell | `partOf` | 1..* : 1..* | native |
| StudyEpoch | → | StudyCell | `partOf` | 1..* : 1..* | native |
| StudyEpoch | → | Encounter | `contains` | 1 : 0..* | inferred |
| StudyCell | → | Encounter | `contains` | 1 : 0..* | native |
| Objective | → | Endpoint | `measuredBy` | 1 : 1..* | native |
| Estimand | → | Endpoint | `variableOfInterest` | 1..* : 1 | native |
| Estimand | → | AnalysisPopulation | `appliesTo` | 1..* : 1 | native |
| EligibilityCriterionItem | → | AnalysisPopulation | `defines` | 1..* : 1..* | native |
| EligibilityCriterionItem | → | Objective | `scopesPopulationFor` | 0..* : 0..* | inferred |
| **Activity** | → | **Endpoint** | **`measures`** | **0..* : 0..\***  | **new** |
| Encounter | → | Activity | `schedules` | 0..* : 0..* | new |

> **Activity → Endpoint** is the key new intra-USDM link. It is inferred by matching
> `activity.cdashDomain` and `activity.category` to endpoint text. Examples:
> - `ACT-030` (LB / LABORATORY, CBC daily) → `Endpoint: Time to Neutrophil Engraftment`
> - `ACT-036` (LB, Peripheral Blood Chimerism) → `Endpoint: Donor Chimerism`
> - `ACT-038` (CE / SAFETY, Assess Acute GvHD) → `Endpoint: Acute GvHD Grade II-IV`
> - `ACT-026` (AE / SAFETY, Toxicity Assessment) → `Endpoint: Safety and Tolerability`
>
> Matching rule: EFFICACY-category activities map to efficacy endpoints by domain overlap;
> SAFETY/AE-category activities map to safety endpoints; LAB activities map to endpoints
> whose definitions reference the same analyte (ANC, platelet count, bilirubin, etc.).

---

### Domain B — Within SADM

| From | → | To | Label | Cardinality | Source |
|---|---|:---:|---|---|---|
| StudyDefinitionDocument | → | NarrativeContent | `contains` | 1 : 0..* | native |
| PopulationDefinition | → | AnalysisPopulation | `formalizes` | 0..* : 0..1 | native |
| Objective | → | Endpoint | `measuredBy` | 1..* : 1..* | native |
| Estimand | → | Endpoint | `variableOfInterest` | 1..* : 1 | native |
| Estimand | → | AnalysisPopulation | `appliesTo` | 1..* : 1 | native |
| Estimand | → | IntercurrentEvent | `handles` | 1..* : 1..* | native |
| SAA | → | Estimand | `estimates` | 1..* : 1..* | native |
| SAA | → | AnalysisPopulation | `usesPopulation` | 1..* : 1 | native |
| CensoringRule | → | Estimand | `appliesToEstimand` | 0..* : 1..* | native (v6) |
| MissingDataStrategy | → | AnalysisPopulation | `appliesTo` | 0..* : 0..* | native |
| ProtocolDeviationHandling | → | AnalysisPopulation | `affects` | 0..1 : 1..* | native |
| SafetyAnalysisFramework | → | AdverseEventDefinition | `defines` | 0..1 : 1..* | native |
| **CensoringRule** | → | **SAA** | **`governs`** | **0..* : 0..1** | **new** |
| **SAA** | → | **Endpoint** | **`directlyAnalyzes`** | **1..* : 1** | **new** |
| **SafetyAnalysisFramework** | → | **Endpoint** | **`assessedVia`** | **0..1 : 0..\*** | **new** |
| **AdverseEventDefinition** | → | **Endpoint** | **`feedsInto`** | **0..* : 0..1** | **new** |
| **MissingDataStrategy** | → | **SAA** | **`informs`** | **0..* : 0..\*** | **new** |
| **StatisticalHypothesis** | → | **Estimand** | **`testedBy`** | **0..* : 1..\*** | **new** |
| **SensitivityAnalysis** | → | **SAA** | **`mirrors`** | **0..* : 1** | **new** |
| **AssumptionCheck** | → | **SAA** | **`validates`** | **0..* : 1..\*** | **new** |
| **SampleSizeDetermination** | → | **Estimand** | **`poweredFor`** | **1 : 0..\*** | **new** |
| **SubgroupAnalysis** | → | **AnalysisPopulation** | **`restrictsTo`** | **0..* : 1** | **new** |
| **ClinicalSignificanceCriteria** | → | **Endpoint** | **`thresholdsFor`** | **0..* : 1** | **new** |
| **MultiplicityAdjustment** | → | **StatisticalHypothesis** | **`controls`** | **0..* : 1..\*** | **new** |
| **StratificationFactor** | → | **AnalysisPopulation** | **`stratifies`** | **0..* : 1** | **new** |
| **InterimAnalysisDefinition** | → | **SAA** | **`triggers`** | **0..* : 0..\*** | **new** |
| **AnalysisSoftware** | → | **SAA** | **`implements`** | **0..* : 0..\*** | **new** |
| **DataHandlingConvention** | → | **Estimand** | **`governs`** | **1 : 0..\*** | **new** |

> `CensoringRule → SAA (governs)` fixes the schema gap flagged in `_meta.schema_gaps`.
> `SAA → Endpoint (directlyAnalyzes)` is a shortcut that makes the prediction query
> `Activity → Endpoint → SAA` a two-hop path rather than three.

---

### Domain C — USDM → SADM Bridge

Bridge type taxonomy:
- `1:1` — one USDM object maps to exactly one SADM object
- `split` — one USDM object maps to two or more SADM objects (SAP-level disambiguation)
- `merged` — two or more USDM objects collapse to one SADM object (SAP simplification)
- `reconstructed` — no USDM counterpart; SADM object derived entirely from SAP text
- `derived` — SADM object generated from USDM structural properties (not a content copy)
- `study-level` — USDM version/study-level anchor connects to SADM document-level class

| USDM | → | SADM | Label | Bridge Type | Cardinality | Condition |
|---|---|:---:|---|---|---|---|
| BTA | → | StudyDefinitionDocument | `contextualizes` | study-level | 1..* : 1 | always |
| BTA | → | StudyIntervention | `describedIn` | study-level | 1..* : 1..* | always |
| BTA | → | AnalysisSoftware | `anchors` | study-level | 1 : 1..* | always |
| StudyIntervention | → | StudyIntervention | `maps_to` | 1:1 / merged | 1..* : 1..* | always |
| StudyIntervention | → | NarrativeContent | `describedIn` | derived | 0..* : 0..* | always |
| StudyArm | → | StudyArm | `maps_to` | 1:1 | 1..* : 1..* | always |
| StudyArm | → | StratificationFactor | `derivedFrom` | derived | 0..* : 0..* | randomised only |
| StudyEpoch | → | StudyEpoch | `maps_to` | 1:1 / merged | 1..* : 1..* | always |
| StudyEpoch | → | DataHandlingConvention | `definesWindowsFor` | derived | 1..* : 1 | always |
| StudyEpoch | → | InterimAnalysisDefinition | `triggersLookAt` | derived | 0..* : 0..* | when interim pre-specified |
| Objective | → | Objective | `maps_to` | 1:1 | 1..* : 1..* | always |
| Objective | → | MultiplicityAdjustment | `drives` | derived | 0..* : 0..* | multiple primary endpoints |
| Endpoint | → | Endpoint | `maps_to` | 1:1 | 0..* : 1..* | protocol-defined endpoints |
| Endpoint | → | Endpoint (×2) | `split_into` | split | 0..* : 0..* | when SAP disambiguates |
| ∅ | → | Endpoint | `sap_constructed` | reconstructed | — | SAP-only composites (GRFS, cGRFS) |
| Endpoint | → | AssumptionCheck | `requires` | derived | 0..* : 0..* | method-dependent (TTE→PH, continuous→normality) |
| Estimand | → | Estimand | `maps_to` | 1:1 | 0..* : 1..* | protocol-defined estimands |
| ∅ | → | Estimand | `sap_reconstructed` | reconstructed | — | SAP-only estimands |
| **Estimand** | → | **SAA** | **`drives`** | **derived** | **1..* : 1..\*** | **always — core prediction link** |
| Estimand | → | CensoringRule | `requires` | derived | 0..* : 0..* | TTE endpoints only |
| Estimand | → | StatisticalHypothesis | `generates` | derived | 0..* : 0..* | confirmatory trials only |
| Estimand | → | SensitivityAnalysis | `requiresRobustnessTest` | derived | 0..* : 0..* | primary estimands |
| Estimand | → | MissingDataStrategy | `requiresHandling` | derived | 1..* : 1..* | always |
| Estimand | → | SampleSizeDetermination | `powersDetermination` | derived | 0..* : 1 | primary estimand only |
| AnalysisPopulation | → | AnalysisPopulation | `maps_to` | 1:1 | 1..* : 1..* | always |
| AnalysisPopulation | → | PopulationDefinition | `formalizes` | derived | 1..* : 0..* | always |
| AnalysisPopulation | → | SubgroupAnalysis | `spawns` | derived | 0..* : 0..* | pre-specified subgroups only |
| EligibilityCriterionItem | → | AnalysisPopulation | `populatesCriteria` | derived | 1..* : 1..* | always |
| EligibilityCriterionItem | → | ProtocolDeviationHandling | `informs` | derived | 1..* : 0..1 | always |
| **Activity** | → | **Endpoint** | **`measures`** | **inferred** | **0..* : 0..\*** | **cdashDomain + category match** |
| Activity | → | SafetyAnalysisFramework | `generates` | inferred | 0..* : 0..1 | AE/SAFETY domain activities |
| Activity | → | AdverseEventDefinition | `defines` | inferred | 0..* : 0..* | AE/SAFETY domain activities |
| Activity | → | ClinicalSignificanceCriteria | `thresholds` | inferred | 0..* : 0..* | LB domain activities |
| Encounter | → | DataHandlingConvention | `schedules` | derived | 1..* : 1 | always |
| Estimand (ICEs) | → | IntercurrentEvent | `handles` | 1:1 | 1..* : 1..* | always |

---

## 3. Reachability Guarantee

Every USDM class can reach every SADM class via the combined edge set (Domains A + B + C).
After adding all bridge edges, the graph is **fully connected** — no SADM class is orphaned.

| SADM Class | Shortest USDM Path | Hops |
|---|---|---|
| StudyDefinitionDocument | BTA → StudyDefinitionDocument | 1 |
| NarrativeContent | BTA → StudyDefinitionDocument → NarrativeContent | 2 |
| Objective | BTA → Objective_U → Objective_S | 2 |
| Endpoint | BTA → Objective_U → Endpoint_U → Endpoint_S | 3 |
| StudyArm | StudyArm_U → StudyArm_S | 1 |
| StudyIntervention | BTA → StudyIntervention_U → StudyIntervention_S | 2 |
| StudyEpoch | StudyEpoch_U → StudyEpoch_S | 1 |
| PopulationDefinition | AnalysisPopulation_U → PopulationDefinition | 1 |
| AnalysisPopulation | AnalysisPopulation_U → AnalysisPopulation_S | 1 |
| SubgroupAnalysis | AnalysisPopulation_U → SubgroupAnalysis | 1 |
| DataHandlingConvention | StudyEpoch_U → DataHandlingConvention | 1 |
| MissingDataStrategy | Estimand_U → MissingDataStrategy | 1 |
| IntercurrentEvent | Estimand_U → IntercurrentEvent | 1 |
| Estimand | Estimand_U → Estimand_S | 1 |
| SampleSizeDetermination | Estimand_U → SampleSizeDetermination | 1 |
| AnalysisSoftware | BTA → AnalysisSoftware | 1 |
| StatisticalHypothesis | Estimand_U → StatisticalHypothesis | 1 |
| MultiplicityAdjustment | Objective_U → MultiplicityAdjustment | 1 |
| CensoringRule | Estimand_U → CensoringRule | 1 |
| StatisticalAnalysisApproach | Estimand_U → SAA | 1 |
| SensitivityAnalysis | Estimand_U → SensitivityAnalysis | 1 |
| AssumptionCheck | Endpoint_U → AssumptionCheck | 1 |
| StratificationFactor | StudyArm_U → StratificationFactor | 1 |
| InterimAnalysisDefinition | StudyEpoch_U → InterimAnalysisDefinition | 1 |
| SafetyAnalysisFramework | Activity → SafetyAnalysisFramework | 1 |
| AdverseEventDefinition | Activity → AdverseEventDefinition | 1 |
| ClinicalSignificanceCriteria | Activity → ClinicalSignificanceCriteria | 1 |
| ProtocolDeviationHandling | EligibilityCriterionItem → ProtocolDeviationHandling | 1 |

---

## 4. Bridge Type Impact on Mapping Execution

| Bridge Type | How to Handle | Output |
|---|---|---|
| `1:1` | Copy USDM `id`, `name`, `description` directly. Extract SADM extension attributes from SAP. | One SADM instance per USDM instance |
| `split` | Create N SADM instances, each with a distinct `id`. Cross-reference both back to the single USDM UUID. Flag in `_crossReference` with `_note`. | N SADM instances, 1 USDM source |
| `merged` | Create one SADM instance. List all contributing USDM UUIDs. Cross-reference each USDM UUID to the single SADM id. | 1 SADM instance, N USDM sources |
| `reconstructed` | No USDM UUID available. Set `protocol_id: null` in `_crossReference`. Derive entirely from SAP text. | SADM instance with null protocol anchor |
| `derived` | SADM instance generated from structural properties of the USDM object (epoch boundaries → visit windows; arm type → stratification). No content copy. | SADM instance linked by inference |
| `inferred` | Relationship established by domain matching logic (cdashDomain, category, analyte name match). Document inference rule in `_crossReference._note`. | Edge with documented inference rule |

---

## 5. Cardinality Rules by Study Type

| SADM Class | EAP / Descriptive | Single-Arm | Confirmatory | Randomised Multi-Arm |
|---|---|---|---|---|
| `StatisticalHypothesis` | 0 (correct) | 0 (correct) | 1..* | 1..* |
| `MultiplicityAdjustment` | 0 | 0 | 0..* | 0..* (required if >1 primary) |
| `StratificationFactor` | 0 | 0 | 0..* | 1..* |
| `CensoringRule` | 0..* (if TTE endpoints exist) | 0..* | 0..* | 0..* |
| `SampleSizeDetermination.power` | 0 (absent is correct) | 0 (absent is correct) | 1 | 1 |
| `SensitivityAnalysis` | 0..* | 0..* | 1..* (primary must have sensitivity) | 1..* |
| `InterimAnalysisDefinition` | 0 | 0 | 0..* | 0..* |
| `SafetyAnalysisFramework` | 0..1 | 0..1 | 0..1 | 0..1 |

---

## 6. Prediction Query Pattern

The graph enables the following prediction query when a new protocol has no SAP:

```
INPUT (from USDM):
  BTA:               "Hematological malignancy"
  StudyIntervention: "Stem cell transplant"
  Endpoint:          Time-to-event, competing risks
  Activity:          ACT-030 (LB / CBC daily post-transplant)
  StudyType:         Single-arm, non-confirmatory

TRAVERSE:
  Activity --measures--> Endpoint_S
  Endpoint_S <--variableOfInterest-- Estimand_S
  Estimand_S <--drives-- SAA

PREDICT:
  SAA.methodType:              Cumulative Incidence Function
  CensoringRule.required:      true (TTE endpoint)
  StatisticalHypothesis:       0 instances (non-confirmatory)
  SensitivityAnalysis:         conditional
  SampleSizeDetermination.power: absent (EAP/descriptive)
```

The prediction is pattern-matched against the KG instance library (all mapped SAPs) to
return the most commonly observed SAA method for this combination of BTA + endpoint type
+ activity domain.

---

## 7. Activity → Endpoint Inference Rules

The Activity → Endpoint link is the primary USDM-internal gap. The following inference
rules are used to establish it:

| Activity CDASH Domain | Activity Category | Maps to Endpoint Type |
|---|---|---|
| `LB` | `LABORATORY` | Lab-based TTE endpoints (engraftment, chimerism) or continuous safety endpoints (labs) |
| `CE` / `AE` | `SAFETY` | GvHD, safety, AE-based endpoints |
| `TU` | `EFFICACY` | Tumor/disease assessment endpoints (response, progression) |
| `VS` | `VITAL_SIGNS` | Vital sign safety endpoints |
| `QS` | `QUESTIONNAIRE` | PRO / HRQoL endpoints |
| `EX` | `OTHER` (intervention) | Intervention receipt / dose-intensity endpoints |
| `MB` | `LABORATORY` | Infection / PCR-based endpoints |

Matching is further refined by analyte name overlap between `activity.name` and
`endpoint.description` (e.g. "CBC" in activity name ↔ "ANC" in endpoint definition).

---

## 8. Schema Gap Register

Gaps identified during KG construction that require schema-level resolution:

| Gap ID | Affected Class | Issue | Resolution in KG |
|---|---|---|---|
| GAP-001 | `CensoringRule` | No `appliesToSAA` attribute in v5; orphaned from analysis chain | Added `CensoringRule → SAA (governs)` edge in Domain B |
| GAP-002 | `StatisticalHypothesis` | Cardinality 1..* forced nominal entries in non-confirmatory studies | Relaxed to 0..* in v6; zero instances is correct |
| GAP-003 | `SampleSizeDetermination.power` | Cardinality 1 forced `power=0.0` for EAP studies | Relaxed to 0..1 in v6; absent is correct |
| GAP-004 | `Estimand.intercurrentEvents` | Cardinality 1..* unsuitable for proportion-at-timepoint endpoints | Nominal ICE entry required; flag as schema gap in instance |
| GAP-005 | `ClinicalSignificanceCriteria.thresholdValue` | Cardinality 1 cannot be satisfied when SAP references protocol-defined ranges | Nominal placeholder used; flag in instance `_note` |
| GAP-006 | `Activity → Endpoint` | No formal link in USDM schema between SOA activities and protocol endpoints | Added as `new` edge in Domain A and Domain C; inference rule documented above |
| GAP-007 | `SAA → Endpoint` | Only transitive via `SAA → Estimand → Endpoint` | Added direct `SAA → Endpoint (directlyAnalyzes)` in Domain B |
