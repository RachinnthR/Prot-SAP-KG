# SADM Fitting Pipeline — v2

## SAP Extraction, Protocol Anchor Reuse, KG-Driven Relationship Resolution, and Prediction

---

## 1. Overview

The SADM fitting pipeline converts a parsed SAP document into a valid SADM instance and
wires it into the USDM–SADM knowledge graph. The pipeline has five sequential phases.

```
Phase 1 — Protocol Anchor Reuse        → Populate inherited USDM classes; build ID table
Phase 2 — KG-Driven Class Prediction   → Use protocol anchors to predict required SADM classes
Phase 3 — Section-Routed Extraction    → Extract singleton and enumerated SADM classes
Phase 4 — Endpoint-Fanned Extraction   → Extract relational classes per endpoint / estimand
Phase 5 — Graph Wiring                 → Resolve all IDs; establish new KG edges; validate
           + NarrativeContent Sweep    → Absorb unstructured remainder
```

**Inputs per protocol:**
- `output/{nct_id}.json` — parsed section summaries, keywords, ToC
- `output_md/{nct_id}.md` — full structured markdown
- `data/PROT_{id}_usdm_4.0_combined.json` — USDM protocol instance
- `USDM_SAP_extension_v6.yaml` — schema, cardinality, relationship types
- `KG_Mapping_Schema.md` — edge taxonomy and prediction rules
- `USDM_to_SAPDM_Mapping.md` — cardinality by study type

---

## 2. Phase 1 — Protocol Anchor Reuse

### 2.1 What Protocol Anchors Provide

Twelve USDM classes are direct inputs. Their identity is never re-extracted from the SAP
— the pipeline **inherits** them and only extracts the SADM extension delta.

| USDM Anchor | Fields Inherited | SADM Extension Attributes to Extract from SAP |
|---|---|---|
| `BusinessTherapeuticArea` | `decode` (indication) | — (used for KG query only) |
| `StudyIntervention` | `id`, `name`, `description` | `interventionType`, `dose`, `route` |
| `StudyArm` | `id`, `name`, `description` | — |
| `StudyEpoch` | `id`, `name`, `description` | — |
| `Objective` | `id`, `name`, `text`, `level` | `sap_section_ref` |
| `Endpoint` | `id`, `name`, `description`, `level` | `endpointType`, `isPrimaryEndpointFlag`, `sap_section_ref` |
| `Estimand` | `id`, `variableOfInterestId`, `analysisPopulationId` | `summaryMeasure`, `populationLevelSummary`, `sap_section_ref` |
| `AnalysisPopulation` | `id`, `name` | `populationType`, `inclusionCriteria`, `exclusionCriteria`, `isPrimary`, `subsetOf` |
| `Activity` | `id`, `name`, `cdashDomain`, `category` | — (used for Activity→Endpoint inference) |
| `Encounter` | `id`, `name`, `type` | — |
| `EligibilityCriterionItem` | `id`, `category`, `text` | — |
| `StudyDefinitionDocument` | — | `type`, `version`, `status`, `sapVersionDate` |

### 2.2 Activity → Endpoint Inference (New Link)

During anchor reuse, establish the `Activity → Endpoint (measures)` links that do not
exist in the USDM schema:

1. For each Activity, read `cdashDomain` and `category` from `extensionAttributes`.
2. Apply inference rules from `KG_Mapping_Schema.md §7`.
3. Refine by token overlap: match analyte tokens in `activity.name` against
   `endpoint.description` (e.g. "CBC" ↔ "ANC ≥ 0.5 × 10⁹/L").
4. Record matched pairs as `activity_endpoint_links[]` in the ID table.

These links feed the prediction query in Phase 2 and the graph wiring in Phase 5.

### 2.3 ID Table Construction

After anchor reuse, build a flat lookup map used throughout all subsequent phases:

```json
{
  "Endpoint":    { "Time to Neutrophil Engraftment": "ep_001", "Overall Survival": "ep_005" },
  "AnalysisPopulation": { "Transplanted Patients": "ap_001", "All Patients": "ap_002" },
  "StudyArm":    { "Omidubicel Transplantation": "arm_001" },
  "StudyIntervention": { "Omidubicel": "int_001" },
  "Estimand":    {},
  "StatisticalAnalysisApproach": {},
  "activity_endpoint_links": [
    { "activity_id": "ACT-030", "endpoint_id": "ep_001", "inference": "LB/LABORATORY + 'CBC' ↔ 'ANC'" }
  ]
}
```

Every extraction call in Phases 3–4 receives the current ID table as context.

---

## 3. Phase 2 — KG-Driven Class Prediction

Before extracting from the SAP, use the protocol anchors to predict which SADM classes
are required and at what cardinality. This produces a **prediction manifest** — a checklist
that drives Phase 3/4 extraction and Phase 5 validation.

### 3.1 Study-Type Classification

Classify the study from the USDM before predicting:

| Signal | Source |
|---|---|
| `studyDesign.studyType.code` | `INTERVENTIONAL` vs `OBSERVATIONAL` |
| `studyDesign.arms.length` | 1 = single-arm; >1 = multi-arm |
| `studyDesign.objectives[].level` | Presence of `Confirmatory` level = confirmatory trial |
| `studyDesign.estimands[].intercurrentEvents` | Presence of ICH E9(R1) ICEs = estimand-driven |
| `studyPhase.decode` | Phase I/EAP = non-powered; Phase II/III = powered |

### 3.2 Prediction Manifest

Apply cardinality rules from `USDM_to_SAPDM_Mapping.md §8` for the classified study type:

| SADM Class | Predicted Cardinality | Trigger |
|---|---|---|
| `StudyDefinitionDocument` | 1 | always |
| `DataHandlingConvention` | 1 | always |
| `SampleSizeDetermination` | 1 | always |
| `SampleSizeDetermination.power` | 0 or 1 | 0 if EAP/Phase I; 1 if confirmatory |
| `AnalysisPopulation` | ≥1 | from anchor count |
| `Estimand` | ≥1 | from anchor count + SAP reconstruction |
| `StatisticalAnalysisApproach` | ≥1 per Estimand | always |
| `IntercurrentEvent` | ≥1 per Estimand | always |
| `MissingDataStrategy` | ≥1 | always |
| `CensoringRule` | 1 per TTE Endpoint | TTE endpoints detected |
| `StatisticalHypothesis` | 0 | EAP/Phase I/descriptive |
| `StatisticalHypothesis` | ≥1 | confirmatory |
| `MultiplicityAdjustment` | 0 | single primary or non-confirmatory |
| `MultiplicityAdjustment` | ≥1 | multiple primary endpoints, confirmatory |
| `StratificationFactor` | 0 | single-arm |
| `StratificationFactor` | ≥1 | randomised trial |
| `SafetyAnalysisFramework` | 0..1 | SAFETY-category activities present |
| `AdverseEventDefinition` | ≥1 | SafetyAnalysisFramework predicted |
| `ClinicalSignificanceCriteria` | 0..* | LB-category activities present |
| `SensitivityAnalysis` | ≥1 per primary SAA | if confirmatory or protocol-specified |
| `InterimAnalysisDefinition` | 0 | no safetyDecisionPoints extension |
| `ProtocolDeviationHandling` | 0..1 | always check |
| `SubgroupAnalysis` | 0 | no protocol-defined subgroups |
| `SubgroupAnalysis` | ≥1 | subgroups in AnalysisPopulation |

### 3.3 SAA Method Prediction

For each predicted Estimand, predict the likely SAA method using the KG query pattern:

```
BTA (indication) + Endpoint.endpointType + Activity.cdashDomain
    → look up KG instance library
    → return most common SAA.methodType for this combination
```

Prediction is a prior, not a constraint. The extraction in Phase 4 may override it.
Document predicted vs. extracted method in `_crossReference._prediction_note`.

---

## 4. Phase 3 — Section-Routed Extraction

Route each SAP section to its target SADM class using canonical heading groups, then
extract. Use the prediction manifest to confirm expected instances.

### 4.1 Routing Buckets

**Bucket A — Direct 1:1 Section Mappings**

| Canonical SAP Section | SADM Class | Cardinality |
|---|---|---|
| Sample Size / Power Calculation | `SampleSizeDetermination` | 1 |
| Statistical Software / Computing | `AnalysisSoftware` | 1..* |
| Protocol Deviations | `ProtocolDeviationHandling` | 0..1 |
| Data Conventions / General Handling | `DataHandlingConvention` | 1 |
| Interim Analysis / Data Monitoring | `InterimAnalysisDefinition` | 0..* |
| Safety Analyses / Adverse Events | `SafetyAnalysisFramework` + `AdverseEventDefinition` | 0..1 + 0..* |
| Laboratory / Vital Signs / ECG | `ClinicalSignificanceCriteria` | 0..* |

**Bucket B — 1:Many Sections**

| Canonical SAP Section | SADM Class | Instance Separator |
|---|---|---|
| Missing Data / Imputation | `MissingDataStrategy` | Distinct strategy per endpoint type or method |
| Multiplicity / Type I Error | `MultiplicityAdjustment` | Distinct entry per testing family |
| Randomisation / Stratification | `StratificationFactor` | Distinct entry per named factor |
| Subgroup / Subpopulation Analyses | `SubgroupAnalysis` | Distinct entry per named subgroup |
| Assumption Checks | `AssumptionCheck` | Distinct entry per assumption type |

**Bucket C — Endpoint-Fanned (Phase 4)**

**Bucket D — Catch-All**

| Content Type | SADM Class |
|---|---|
| Appendices, rationale, unstructured method notes | `NarrativeContent` |

### 4.2 Extraction Mechanics

For each Bucket A / B class:
1. **Route** — use canonical `heading_groups` to locate section in `output/{nct_id}.json`.
2. **Retrieve** — pull bounded section text from `output_md/{nct_id}.md`.
3. **Extract** — run a targeted extraction call with:
   - Section text (bounded, not full doc)
   - SADM class schema from YAML (attributes + cardinality)
   - Current ID table (for relationship resolution)
   - Prediction manifest entry for this class (expected cardinality)
4. **Validate against manifest** — flag if extracted count contradicts prediction.

For Bucket B, add an explicit enumeration instruction:
> "Identify each distinct [strategy / testing family / factor / subgroup] described in
> this section and return one JSON object per instance."

### 4.3 New KG Edges Established in Phase 3

After Phase 3 extraction, wire the following new intra-SADM edges:

| Edge | Trigger |
|---|---|
| `CensoringRule → SAA (governs)` | Link each `CensoringRule` to its co-estimand `SAA` |
| `MissingDataStrategy → SAA (informs)` | Link each `MissingDataStrategy` to the SAA(s) it governs |
| `AnalysisSoftware → SAA (implements)` | Link software to all extracted SAAs |
| `DataHandlingConvention → Estimand (governs)` | Link the single DHC to all Estimands |

---

## 5. Phase 4 — Endpoint-Fanned Extraction

Driven by the endpoint list from the ID table. For each endpoint in the prediction manifest:

### 5.1 Endpoint-Type Router

Inspect `endpointType` from Phase 1:

| Endpoint type | Instantiate |
|---|---|
| Time-to-Event | `CensoringRule` (1 per endpoint) |
| Confirmatory primary/key secondary | `StatisticalHypothesis` (confirmatory trials only) |
| Any (primary) | `SensitivityAnalysis` (if confirmatory or pre-specified) |
| TTE with assumption dependency | `AssumptionCheck` (proportional hazards) |
| Continuous with normality assumption | `AssumptionCheck` (normality) |
| All | `Estimand`, `StatisticalAnalysisApproach` |

### 5.2 Multi-Section Join for Estimand

`Estimand` is the most cross-sectional class. Join text from three SAP sections per endpoint:

1. **Objectives section** — for objective linkage and summary measure
2. **Estimand/ICH E9(R1) section** — for ICE strategy descriptions
3. **Primary/Secondary Analysis section** — for population and SAA linkage

Pass all three chunks together, labelled by source section, in a single extraction call.

### 5.3 IntercurrentEvent Enumeration

Within each Estimand extraction, enumerate ICEs explicitly:
> "List each intercurrent event for this estimand. For each: name, description, strategy
> (Treatment Policy / Composite / While on Treatment / Hypothetical / Principal Stratum),
> and strategy description. Apply cardinality 1..* — if no ICEs are identifiable for a
> proportion-at-timepoint endpoint, create one nominal entry and flag `_note: schema gap`."

### 5.4 SAA Extraction with Prediction Context

For each Estimand, extract the SAA with the prediction from Phase 2 as context:
> "The predicted method for this endpoint type in this indication is [predicted_method].
> Extract the actual method described in the SAP. If different, note the deviation."

This ensures the extraction is grounded in the SAP text while documenting any divergence
from the KG-predicted prior.

### 5.5 New KG Edges Established in Phase 4

| Edge | Trigger |
|---|---|
| `CensoringRule → SAA (governs)` | One SAA per TTE estimand; link CensoringRule to it |
| `SAA → Endpoint (directlyAnalyzes)` | Wire each SAA directly to its endpoint (not only through Estimand) |
| `StatisticalHypothesis → Estimand (testedBy)` | Link hypothesis to estimand |
| `SensitivityAnalysis → SAA (mirrors)` | Link sensitivity analysis to primary SAA |
| `AssumptionCheck → SAA (validates)` | Link assumption check to the SAA it validates |
| `SampleSizeDetermination → Estimand (poweredFor)` | Link SSD to primary estimand |

---

## 6. Phase 5 — Graph Wiring, Resolution, and Validation

### 6.1 Semantic Link Resolution

Every extraction call captures `_name` fields on relationship attributes alongside null
`_ref` fields. Resolution is deterministic — no LLM call required.

```json
{
  "appliesToEstimand": [
    { "_name": "Primary Estimand", "_ref": null }
  ]
}
```

Resolution algorithm:
1. For each `_name` field with a null `_ref`
2. Determine target class from YAML `Data Type`
3. Look up `_name` in the ID table under that class
4. Assign matched ID to `_ref`
5. If no match: flag as `UNRESOLVED` for human review

### 6.2 New Edge Registration

After resolution, register all new KG edges explicitly in `_crossReference`:

```json
{
  "_newEdges": [
    { "from": "cr_001", "fromClass": "CensoringRule", "label": "governs", "to": "saa_001", "toClass": "StatisticalAnalysisApproach" },
    { "from": "saa_001", "fromClass": "StatisticalAnalysisApproach", "label": "directlyAnalyzes", "to": "ep_001", "toClass": "Endpoint" },
    { "from": "ACT-030", "fromClass": "Activity", "label": "measures", "to": "ep_001", "toClass": "Endpoint", "inferenceRule": "LB/LABORATORY + 'CBC' ↔ 'ANC'" }
  ]
}
```

### 6.3 YAML Cardinality Validation

Validate every extracted SADM instance against YAML cardinality and the prediction manifest:

| Violation | Example | Severity |
|---|---|---|
| Mandatory singleton missing | `DataHandlingConvention` not extracted | ERROR |
| Mandatory array empty | `StatisticalAnalysisApproach` has 0 instances | ERROR |
| Mandatory relationship unresolved | `Estimand.analysisPopulation` is UNRESOLVED | ERROR |
| Predicted instance absent | Manifest predicted `CensoringRule ≥ 1`; 0 extracted | WARNING |
| New edge not established | `CensoringRule` extracted but no `governs` edge registered | WARNING |
| Schema gap triggered | `Estimand.intercurrentEvents` = nominal entry | INFO |
| Optional singleton missing | `ProtocolDeviationHandling` absent | INFO |
| Optional array empty | `InterimAnalysisDefinition` = 0 | INFO |

### 6.4 NarrativeContent Sweep

After all structured classes are populated, wrap unconsumed sections as `NarrativeContent`:

```json
{
  "id": "nc_001",
  "name": "Appendix A — ADaM Dataset Specifications",
  "description": "<section text>"
}
```

Link via `notes` on the most closely related class, or leave at top level if no parent applies.

---

## 7. Phase Summary

| Phase | Input | Output | LLM Calls | New KG Edges |
|---|---|---|---|---|
| 1 — Anchor Reuse | USDM instance + targeted SAP chunks | Inherited classes + ID table + Activity→Endpoint links | ~6 | Activity→Endpoint |
| 2 — KG Prediction | ID table + study-type classification | Prediction manifest + predicted SAA methods | 0 (rule-based) | — |
| 3 — Section Routing | Bucket A/B section text + ID table | Singleton + enumerated SADM instances | ~8–10 | CR→SAA, MDS→SAA, Software→SAA, DHC→Estimand |
| 4 — Endpoint Fanning | Per-endpoint SAP chunks + ID table + prediction | Estimand, SAA, Hypothesis, Censoring, Sensitivity, Assumption | ~3–5 per endpoint | SAA→Endpoint, Hyp→Estimand, SensAn→SAA, AC→SAA, SSD→Estimand |
| 5 — Graph Wiring | Full extracted set + ID table | Resolved `_ref` fields + `_newEdges` + validation report | 0 (deterministic) | Registration pass |
| 6 — Narrative Sweep | Unconsumed sections | `NarrativeContent` instances | ~1 | — |

Total LLM calls per protocol: approximately **25–35**, each with bounded section-scoped context.

---

## 8. Key Design Principles

**Protocol anchors are the source of truth for identity.** USDM `id`, `name`, and `description`
are never re-extracted from the SAP. The SAP only provides the extension delta.

**The prediction manifest drives extraction, not sections alone.** Phase 2 uses the KG to
predict which SADM classes are required before any SAP text is read. This catches classes
that have no dedicated SAP section heading (e.g. `AnalysisSoftware` buried in a footnote).

**Section routing before LLM.** Canonical `heading_groups` routes text to the correct class
before any extraction call. The LLM is only invoked on text already known to be relevant.

**Anchor names are the join key across all phases.** Endpoint names, population names, and
arm names are captured on every relationship attribute as `_name`. Resolution is a lookup,
not inference.

**New edges are first-class outputs.** The seven new KG edges (GAP-001–GAP-007) are not
side effects — they are explicit pipeline outputs registered in `_newEdges` and validated
in Phase 5. An extracted SADM instance without its required new edges is a validation warning.

**YAML cardinality + study-type rules are the validation contract.** No hardcoded schema
logic in extraction code — all cardinality rules derive from the YAML and the study-type
classification at runtime. The prediction manifest is the bridge between the two.
