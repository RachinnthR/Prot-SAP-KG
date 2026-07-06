# USDM–SADM Knowledge Graph Pipeline — Engineering & ML Requirements

**Version:** 1.0  
**Date:** 2026-07-04  
**Audience:** Engineering and ML teams  
**Purpose:** End-to-end requirements for building an automated pipeline that constructs a USDM–SADM Knowledge Graph from protocol and SAP source documents, enabling SAP content prediction for new protocols.

---

## 1. Overview and Goal

The pipeline receives two structured inputs per study — a protocol USDM JSON and an SAP SADM mapping JSON — and produces a populated Knowledge Graph (KG). Across multiple studies, the KG accumulates patterns. Given a new protocol USDM JSON **without** an SAP, the system must predict: which statistical methods (SAA) are required, what censoring rules apply, which intercurrent event strategies are appropriate, and what analysis populations should be defined.

The three source-of-truth files that govern this pipeline are:

| File | Role |
|---|---|
| `USDM_SAP_extension_v6.yaml` | Schema specification: all classes, attributes, cardinalities, and types. Defines what is structurally valid. |
| `USDM_to_SAPDM_Mapping.md` | Field-level translation rules: which USDM field maps to which SADM field, cardinality by study type, bridge type handling, and intra-domain relationship definitions. |
| `SADM_Fitting_Pipeline.md` | Procedural extraction guide: five-phase process for extracting SADM instances from a SAP document, including Activity→Endpoint inference rules and KG wiring format. |

The SADM mapping JSON (`SAP_001_sadm_mapping.json`) is the **output** of the pipeline for a single study, not an input. Its nested USDM-mirrored structure is the target format every study must produce.

---

## 2. Input Specifications

### 2.1 Protocol Input — USDM JSON

- Format: CDISC USDM 4.0 JSON
- Entry point: `study.versions[0].studyDesigns[0]`
- Required fields at pipeline ingestion:
  - `study.versions[0].businessTherapeuticAreas[].decode` — indication
  - `study.versions[0].studyInterventions[]` — name, interventionType
  - `studyDesigns[0].objectives[]` — each with nested `endpoints[]`
  - `studyDesigns[0].estimands[]` — each with `variableOfInterest`, `intercurrentEvents[]`, `summaryMeasure`, `analysisPopulation`
  - `studyDesigns[0].analysisPopulations[]`
  - `studyDesigns[0].activities[]` — each with `extensionAttributes` carrying `cdashDomain` and `category`
  - `studyDesigns[0].arms[]`, `epochs[]`
- Optional but used if present:
  - `studyDesigns[0].encounters[]` — for SOA timeline context
  - `studyDesigns[0].studyCells[]` — for epoch-arm assignment
- The USDM JSON is **read-only**. The pipeline must not modify it.

### 2.2 SAP Input — SADM Mapping JSON

- Format: structured JSON following the schema in `USDM_SAP_extension_v6.yaml`
- Structure: USDM-mirrored nested hierarchy (see Section 4)
- Entry point: `study.versions[0].studyDesigns[0]`
- Must contain all three clusters: `populationCluster`, `analysisCluster`, `dataCluster`
- Cross-references within the JSON use string IDs, not embedded objects (e.g., `appliesToEstimand: ["est_001"]`)
- The `_crossReference` block maps every SADM instance ID to its USDM UUID, bridge type, and notes
- The `_meta` block declares schema version, source files, and known schema gaps

### 2.3 Schema Input — YAML

- Format: YAML, parsed at pipeline startup
- Used to: validate field presence against cardinality, validate data types, enumerate all valid class names
- Cardinality notation: `1` (exactly one), `0..1` (optional scalar), `1..*` (one or more), `0..*` (zero or more)
- Must be loaded before any validation step runs

---

## 3. Three-Domain Relationship Model

All edges in the KG belong to exactly one of three domains. This is the core structural contract.

### Domain A — Within USDM

Relationships that exist entirely within the protocol JSON. These are either native USDM relationships or inferred from structural properties.

| Relationship | Source | Target | Type | Notes |
|---|---|---|---|---|
| scopes | BTA | Objective | native | via `businessTherapeuticAreas` |
| treats with | BTA | StudyIntervention | native | |
| measured by | Objective | Endpoint | native | via `objectives[].endpoints[]` |
| variable of interest | Estimand | Endpoint | native | via `estimands[].variableOfInterest` |
| applied to | Estimand | AnalysisPopulation | native | via `estimands[].analysisPopulation` |
| handles | Estimand | IntercurrentEvent | native | via `estimands[].intercurrentEvents[]` |
| measures | Activity | Endpoint | **inferred** | not native in USDM — derived via cdashDomain/category rules (see Section 6) |
| conducted in | Activity | Encounter | inferred | via SOA timeline |

### Domain B — Within SADM

Relationships that exist entirely within the SAP/SADM JSON.

| Relationship | Source | Target | Notes |
|---|---|---|---|
| drives | Estimand | SAA | core prediction link |
| governed by | SAA | CensoringRule | TTE endpoints only |
| applies to | CensoringRule | Estimand | mandatory (1..*) |
| direct to | CensoringRule | SAA | optional shortcut |
| mirrors | SensitivityAnalysis | SAA | |
| applies to | MissingDataStrategy | Estimand | |
| applies to | MissingDataStrategy | Endpoint | |
| applies to | MissingDataStrategy | AnalysisPopulation | |
| tested for | AssumptionCheck | SAA | |
| formalises | StatisticalHypothesis | Estimand | confirmatory studies only |
| owns | SafetyAnalysisFramework | AdverseEventDefinition | |
| affects | ProtocolDeviationHandling | AnalysisPopulation | |
| subset of | AnalysisPopulation | PopulationDefinition | |

### Domain C — USDM → SADM Bridge

Cross-domain relationships that connect protocol anchors to SAP statistical classes. These are the prediction-enabling edges.

| Relationship | USDM Source | SADM Target | Bridge Type |
|---|---|---|---|
| maps to | Objective | Objective | 1:1 |
| maps to | Endpoint | Endpoint | 1:1 or split |
| maps to | Estimand | Estimand | 1:1 or reconstructed |
| maps to | AnalysisPopulation | AnalysisPopulation | 1:1 or merged |
| maps to | StudyArm | StudyArm | 1:1 |
| maps to | StudyEpoch | StudyEpoch | 1:1 or collapsed |
| maps to | StudyIntervention | StudyIntervention | 1:1 or merged |
| drives | Estimand (USDM) | SAA | derived from summaryMeasure |
| anchors | Activity | SafetyAnalysisFramework | via AE/SAFETY domain |
| anchors | StudyIntervention | ExposureCalculationRule | derived |
| anchors | StudyArm | StratificationFactor | randomised studies only |
| anchors | BTA | SafetyAnalysisFramework | via indication type |

**Bridge types** (must be stored on every cross-reference entry):
- `1:1` — direct one-to-one correspondence
- `split` — one USDM instance maps to multiple SADM instances
- `merged` — multiple USDM instances collapsed into one SADM instance
- `collapsed` — USDM instances folded into a broader SADM instance
- `reconstructed` — no USDM UUID exists; instance derived from SAP text only (`protocol_id: null`)
- `derived` — inferred from structural or domain properties, not explicit text
- `inferred` — inferred from domain matching rules

---

## 4. SADM JSON Output Format

Every study processed by the pipeline must produce a SADM mapping JSON conforming to this structure. This is the authoritative node and edge store for that study's KG contribution.

```
{
  "_meta": { schema_version, mapping_date, protocol_usdm_source, schema_gaps[] },
  "_crossReference": { studyId, studyDesignId, Objective[], Endpoint[], ... coverageGaps{} },
  "study": {
    "versions": [{
      "studyDesigns": [{
        "id": "<usdm studyDesignId>",
        "name": "...",
        "sapDocument": { ...StudyDefinitionDocument, versionHistory[], notes[] },
        "objectives": [ { ...Objective, endpoints: [...Endpoint] } ],
        "estimands": [ { ...Estimand, intercurrentEvents: [...IntercurrentEvent] } ],
        "arms": [...StudyArm],
        "epochs": [...StudyEpoch],
        "interventions": [...StudyIntervention],
        "populationCluster": {
          "populationDefinitions": [...],
          "analysisPopulations": [...],
          "stratificationFactors": [...],
          "subgroupAnalyses": [...],
          "protocolDeviationHandling": {...}
        },
        "analysisCluster": {
          "statisticalAnalysisApproaches": [...],
          "censoringRules": [...],
          "statisticalHypotheses": [...],
          "multiplicityAdjustments": [...],
          "sensitivityAnalyses": [...],
          "supplementaryAnalyses": [...],
          "assumptionChecks": [...],
          "interimAnalyses": [...],
          "sampleSizeDetermination": {...},
          "analysisSoftware": [...]
        },
        "dataCluster": {
          "dataHandlingConvention": {...},
          "missingDataStrategies": [...],
          "safetyAnalysisFramework": { ...SafetyAnalysisFramework, adverseEventDefinitions: [...] },
          "clinicalSignificanceCriteria": [...],
          "exposureCalculationRule": {...}
        }
      }]
    }]
  }
}
```

### 4.1 Cross-Reference Format

Every SADM class that maps from a USDM class must have a corresponding entry in `_crossReference`:

```
"Endpoint": [
  {
    "sadm_id": "ep_001",
    "protocol_id": "<usdm uuid or null>",
    "protocol_name": "...",
    "bridge_type": "1:1 | split | merged | reconstructed | ...",
    "_note": "optional explanation"
  }
]
```

`protocol_id: null` is valid and expected for reconstructed instances.

### 4.2 Schema Gap Register

Any instance that violates schema cardinality due to study-type mismatch must be recorded in `_meta.schema_gaps[]` with a plain-text explanation. Do not silently create nominal placeholder values without flagging them.

---

## 5. KG Node and Edge Specification

### 5.1 Node Schema

Every node in the KG must carry:

| Field | Required | Description |
|---|---|---|
| `id` | yes | Globally unique. Format: `<sadm_id>` or `<usdm_uuid>` for USDM-only nodes |
| `label` | yes | Short display string. 2–3 lines max. Group tag on first line. |
| `group` | yes | One of: `BTA`, `Intervention`, `Objective`, `Endpoint`, `Activity`, `Estimand`, `ICE`, `Population`, `SAA`, `CensoringRule`, `MissingDataStrategy`, `SensitivityAnalysis`, `SafetyAnalysisFramework` |
| `domain` | yes | One of: `usdm`, `sadm`, `bridge` |
| `study_id` | yes | Source study identifier — required for multi-study KG |
| `tooltip` | yes | Full field values for hover display |
| `properties` | yes | All instance fields from the SADM JSON or USDM JSON |

### 5.2 Edge Schema

Every edge must carry:

| Field | Required | Description |
|---|---|---|
| `id` | yes | Globally unique |
| `from` | yes | Source node id |
| `to` | yes | Target node id |
| `label` | yes | Relationship name (e.g., `measures`, `drives`, `handles`) |
| `domain` | yes | `usdm`, `sadm`, or `bridge` |
| `bridge_type` | if domain=bridge | One of the bridge types in Section 3 |
| `study_id` | yes | Source study |
| `dashes` | no | `true` for inferred edges (e.g., Activity→Endpoint) |

### 5.3 Group Colour Palette

The following colours are standardised across all views. Do not change them between studies.

| Group | Background | Border |
|---|---|---|
| BTA / Intervention | `#1a6694` | `#145278` |
| Objective | `#2c3e50` | `#1a252f` |
| Endpoint | `#c0392b` | `#922b21` |
| Activity | `#d35400` | `#a04000` |
| Estimand | `#2980b9` | `#1f618d` |
| ICE | `#e67e22` | `#ca6f1e` |
| Population | `#8e44ad` | `#6c3483` |
| SAA | `#16a085` | `#117a65` |
| CensoringRule | `#7f8c8d` | `#616a6b` |
| MissingDataStrategy | `#27ae60` | `#1e8449` |
| SafetyAnalysisFramework | `#e74c3c` | `#c0392b` |

---

## 6. Activity → Endpoint Inference Rules

The USDM does not contain a direct link between SOA activities and protocol endpoints. This link must be inferred by the pipeline using the following rules applied to each activity's `cdashDomain` and `category` extension attributes.

### 6.1 Primary Inference Rules

| cdashDomain | category | Inferred endpoint types |
|---|---|---|
| `LB` | `LABORATORY` | Time-to-event engraftment endpoints (ANC/platelet) if activity name contains CBC or platelet keywords |
| `LB` | `SPECIMEN_COLLECTION` | Chimerism endpoints if activity name contains chimerism/donor keywords |
| `CE` | `SAFETY` | GvHD endpoints (acute and chronic) based on activity name keywords |
| `AE` | `SAFETY` | Safety/tolerability endpoint |
| `TU` | `EFFICACY` | Disease assessment endpoints (relapse, DFS, NRM) |
| `EX` | `OTHER` | Treatment/intervention exposure — links to ExposureCalculationRule, not Endpoint |

### 6.2 Secondary Refinement

After domain/category matching, apply token overlap between the activity name and endpoint name to resolve ambiguity:

- Tokenise both strings, remove stopwords
- If Jaccard similarity > 0.2, create the edge
- If multiple endpoints match the same activity, create all edges and mark them `inferred`

### 6.3 Edge Metadata

Activity→Endpoint edges must be stored with:
- `domain: "usdm"`
- `dashes: true` (visual indicator that the edge is inferred, not native)
- `inference_rule: "<cdashDomain>/<category> + token_match"`

### 6.4 No-Match Handling

If no endpoint can be inferred for an activity, do not create an edge. Log the activity ID and domain in a pipeline coverage report. Do not create placeholder edges.

---

## 7. Validation Requirements

### 7.1 Schema Validation

Before persisting any SADM JSON, the pipeline must validate every instance against the YAML schema:

- Every field with cardinality `1` must be non-null
- Every field with cardinality `1..*` must be a non-empty array
- Every field with cardinality `0..1` must be null or a scalar
- Every field with cardinality `0..*` must be an array (empty is valid)
- Cross-reference IDs must resolve to an existing instance within the same study JSON

Violations that cannot be resolved (e.g., study type genuinely has no power calculation) must be recorded as schema gaps, not silently corrected.

### 7.2 Reachability Validation

After building the KG for a study, run a directed graph BFS from every USDM node. Every SADM node must be reachable within 4 hops. Any unreachable SADM node must be flagged as an orphan and reported. Orphans must not be silently dropped.

### 7.3 Cross-Reference Completeness

For every SADM class that has a USDM counterpart (Objective, Endpoint, Estimand, AnalysisPopulation, StudyArm, StudyEpoch, StudyIntervention), every instance must have a `_crossReference` entry. Instances with `protocol_id: null` are valid but must carry a `bridge_type` of `reconstructed` and a `_note` explaining the source.

### 7.4 Cardinality by Study Type

The following cardinality overrides apply depending on study classification. The pipeline must detect study type from USDM signals and apply them:

| Study Type | Detection Signal | Cardinality Override |
|---|---|---|
| EAP / Descriptive | No randomisation, no formal hypothesis section, `StudyPhase.decode` contains "Expanded Access" | `StatisticalHypothesis: []`, `SampleSizeDetermination.power: null`, `StratificationFactor: []` |
| Single-Arm | `arms[].length === 1` | `StratificationFactor: []`, `MultiplicityAdjustment: []` |
| Confirmatory RCT | `arms[].length > 1` AND `StatisticalHypothesis` present | All cardinalities per schema |

---

## 8. Multi-Study KG Requirements

The pipeline must support accumulating a KG across multiple studies. The following requirements apply when more than one study has been processed.

### 8.1 Node Deduplication

USDM anchor nodes that represent the same real-world concept across studies should be deduplicated or clustered:

- BTA nodes with identical `decode` values are the same node
- StudyIntervention nodes with identical `name` (after normalisation) are candidate duplicates — require a confidence score ≥ 0.85 to merge
- All other nodes are study-scoped and must not be automatically merged

### 8.2 Pattern Accumulation

For every `(BTA, summaryMeasure, SAA.methodType)` triple observed across studies, the KG must store a frequency count. This is the primary prediction signal.

For every `(endpointType, summaryMeasure)` pair, store the distribution of SAA method types observed.

For every `(summaryMeasure)` value, store whether CensoringRules were present in all studies, some, or none — this predicts whether censoring is required for a new estimand.

### 8.3 Study Provenance

Every node and edge in the multi-study KG must retain `study_id` so patterns can be traced back to source studies. No node or edge may lose its study provenance through deduplication or merging.

---

## 9. Prediction Query Interface Requirements

The KG must expose a query interface that accepts a partial USDM description and returns predicted SADM content. This is the primary output of the ML component.

### 9.1 Inputs to Prediction Query

```
{
  "bta": "Hematological malignancy",
  "intervention_type": "Biological",
  "endpoint_type": "Primary | Secondary | Safety",
  "summary_measure": "Cumulative Incidence | Kaplan-Meier | Proportion | ...",
  "cdash_domain": "LB | CE | AE | TU | ..."
}
```

### 9.2 Required Prediction Outputs

| Output Field | Description |
|---|---|
| `predicted_saa_method` | Most likely SAA methodType with confidence score |
| `censoring_required` | Boolean with confidence score — true if TTE endpoints present |
| `competing_risks_handling` | Most likely method (Fine-Gray vs Standard KM vs none) |
| `ice_strategies` | Distribution of ICE strategy types expected for this endpoint type |
| `population_type` | Most likely AnalysisPopulation.populationType |
| `statistical_hypothesis_required` | Boolean — false for EAP/descriptive, true for confirmatory |
| `supporting_studies` | List of study IDs that contributed to this prediction |

### 9.3 Confidence Scoring

Every prediction must carry a confidence score (0.0–1.0) based on the number of supporting studies and consistency of the pattern. Predictions based on a single study must have confidence ≤ 0.5. The threshold for a "high-confidence" prediction is ≥ 0.75 with ≥ 3 supporting studies.

---

## 10. Visualisation Requirements

The KG viewer is a standalone HTML file (vis.js) that reads from a pre-built KG JSON export. It must meet the following requirements.

### 10.1 Layout

- Physics-based initial layout using forceAtlas2 solver
- Auto-stabilises and freezes on load (physics disabled after stabilization)
- Nodes are draggable after stabilization
- No continuous animation after stabilization

### 10.2 Filtering

- Filter by domain: USDM only / SADM only / Bridge / All
- Filter by study (multi-study mode): show one study or all
- Filter by group: toggle individual node groups on/off
- Hiding a node must also hide all edges connected only to that node

### 10.3 Tooltips

Every node tooltip must display at minimum:
- Class name and instance ID
- All non-null field values from the source instance
- Study ID and bridge type (if applicable)

### 10.4 Selection Behaviour

Clicking a node must:
- Highlight the node and all directly connected edges and neighbours
- Display the full instance detail in a side panel
- Show all cross-reference information for bridge nodes

### 10.5 Legend

A persistent colour-coded legend must be visible at all times identifying each node group.

---

## 11. Pipeline Phase Summary

The following phases map directly to `SADM_Fitting_Pipeline.md`. Engineering must implement each as a discrete, independently testable stage.

| Phase | Name | Input | Output |
|---|---|---|---|
| 1 | Protocol Anchor Reuse | USDM JSON | SADM anchor instances with USDM fields inherited |
| 2 | KG-Driven Class Prediction | Study type classification | Prediction manifest: expected classes and cardinalities |
| 3 | Section-Routed Extraction | SAP document + prediction manifest | SADM instances for Buckets A/B (document + design classes) |
| 4 | Endpoint-Fanned Extraction | Endpoints + estimands | SADM instances for Buckets C/D (per-endpoint analysis classes) |
| 5 | Graph Wiring | All SADM instances | `_newEdges` block, cardinality validation report, final SADM JSON |

Each phase must produce a log of: instances created, IDs assigned, bridge types recorded, and any schema gaps encountered.

---

## 12. File Roles Summary

| File | Who reads it | When | Purpose |
|---|---|---|---|
| `USDM_SAP_extension_v6.yaml` | Pipeline (all phases), validation layer | At startup and before every write | Authoritative schema: class definitions, field names, data types, cardinalities |
| `USDM_to_SAPDM_Mapping.md` | Pipeline engineers, extraction logic | During Phase 1 and 3 implementation | Field-level translation rules, bridge type definitions, cardinality by study type |
| `SADM_Fitting_Pipeline.md` | Pipeline engineers | During all phase implementations | Procedural extraction logic, Activity→Endpoint inference, KG wiring format |
| `SAP_001_sadm_mapping.json` | Reference implementation, ML training | After pipeline runs | Example of a correctly structured SADM JSON output — ground truth for one study |
| `USDM_SADM_KG.html` | Product / review | On demand | Visual reference implementation — shows correct node groups, edge types, and interaction behaviour |
