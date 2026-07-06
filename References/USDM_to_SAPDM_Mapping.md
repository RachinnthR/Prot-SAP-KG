# USDM to SAPDM Ontology Mapping — v7

Maps CDISC USDM 4.0 protocol objects to SAPDM v6 extension classes.
Validated against `PROT_001_usdm_4.0_combined.json` and the omidubicel SAP instance.

This document now incorporates all three edge domains from the KG Mapping Schema:
intra-USDM relationships, intra-SADM relationships, and USDM-to-SADM bridge edges.
It supersedes v6 and aligns with `KG_Mapping_Schema.md`.

---

## 0. Structural Overview

The mapping operates across three domains. Every USDM class reaches every SADM class
through the combined edge set — no SADM class is structurally orphaned.

```
USDM (Protocol)                         SADM (SAP)
────────────────────────────────────────────────────────────────
BusinessTherapeuticArea ──────────────► StudyDefinitionDocument
StudyIntervention        ──────────────► StudyIntervention
StudyArm                ──────────────► StudyArm / StratificationFactor
StudyEpoch              ──────────────► StudyEpoch / DataHandlingConvention
Objective               ──────────────► Objective
Endpoint                ──────────────► Endpoint → Estimand → SAA
                              ↑ Activity (measures) ─────────────► ClinicalSignificanceCriteria
                                                                  ► SafetyAnalysisFramework
Estimand                ──────────────► Estimand → CensoringRule
                                                 → StatisticalHypothesis
                                                 → MissingDataStrategy
                                                 → SensitivityAnalysis
                                                 → SampleSizeDetermination
AnalysisPopulation      ──────────────► AnalysisPopulation / PopulationDefinition
EligibilityCriterionItem ─────────────► AnalysisPopulation / ProtocolDeviationHandling
```

---

## 1. Document & Protocol Metadata

| USDM Object | → | SAPDM Class | Cardinality (USDM:SAPDM) | Condition |
| :--- | :---: | :--- | :--- | :--- |
| **BusinessTherapeuticArea** | → | **StudyDefinitionDocument** | 1..* : 1 | Always. BTA anchors the study's regulatory and therapeutic context in the SAP document. |
| **BusinessTherapeuticArea** | → | **NarrativeContent** | 1..* : 0..* | Always. Study information section of the SAP inherits indication and phase from the BTA. |
| **BusinessTherapeuticArea** | → | **AnalysisSoftware** | 1 : 1..* | Always. Every study declares analysis software; BTA is the study-level anchor for this link. |
| **Organization** (Sponsor) | → | **StudyDefinitionDocument** | 1 : 1 | Always. Sponsor identity anchors the SAP document's ownership and regulatory context. |

Cardinality on `StudyDefinitionDocument`: **1** (exactly one SAP per protocol instance).
SAP type codelist: `Standalone SAP`, `Master SAP`, `ISA-SAP`.

---

## 2. Intra-USDM Relationships (Protocol Layer)

These relationships exist within the USDM and are the structural input to the mapping.
New edges (`new`) do not exist in the USDM schema; they are added to the KG.

| From | → | To | Label | Cardinality | Source |
|---|:---:|---|---|---|---|
| **BTA** | → | **Objective** | `contextualizes` | 1..* : 0..* | inferred |
| **BTA** | → | **StudyIntervention** | `treatedWith` | 1..* : 1..* | inferred |
| **StudyIntervention** | → | **StudyCell** | `scheduledIn` | 1..* : 0..* | native |
| **StudyIntervention** | → | **Objective** | `motivates` | 1..* : 0..* | inferred |
| **StudyArm** | → | **StudyCell** | `partOf` | 1..* : 1..* | native |
| **StudyEpoch** | → | **StudyCell** | `partOf` | 1..* : 1..* | native |
| **StudyEpoch** | → | **Encounter** | `contains` | 1 : 0..* | inferred |
| **StudyCell** | → | **Encounter** | `contains` | 1 : 0..* | native |
| **Objective** | → | **Endpoint** | `measuredBy` | 1 : 1..* | native |
| **Estimand** | → | **Endpoint** | `variableOfInterest` | 1..* : 1 | native |
| **Estimand** | → | **AnalysisPopulation** | `appliesTo` | 1..* : 1 | native |
| **EligibilityCriterionItem** | → | **AnalysisPopulation** | `defines` | 1..* : 1..* | native |
| **EligibilityCriterionItem** | → | **Objective** | `scopesPopulationFor` | 0..* : 0..* | inferred |
| **Activity** | → | **Endpoint** | `measures` | 0..* : 0..* | **new** |
| **Encounter** | → | **Activity** | `schedules` | 0..* : 0..* | **new** |

### Activity → Endpoint inference rule

`Activity → Endpoint` is not a native USDM attribute. It is inferred by matching
`activity.extensionAttributes[cdashDomain]` and `category` to endpoint definitions:

| cdashDomain | category | Endpoint type targeted |
|---|---|---|
| `LB` | `LABORATORY` | TTE engraftment, chimerism, lab-based continuous endpoints |
| `CE` / `AE` | `SAFETY` | GvHD, adverse event, safety endpoints |
| `TU` | `EFFICACY` | Disease response, progression, tumor assessment endpoints |
| `VS` | `VITAL_SIGNS` | Vital sign safety endpoints |
| `QS` | `QUESTIONNAIRE` | PRO / HRQoL endpoints |
| `MB` | `LABORATORY` | Infection / PCR endpoints |

Second-pass refinement: cross-match analyte tokens in `activity.name` against
`endpoint.description` (e.g. "CBC" ↔ "ANC ≥ 0.5 × 10⁹/L", "chimerism" ↔ "donor chimerism").

---

## 3. Scientific Core & Estimand Framework (ICH E9(R1))

| USDM Object | → | SAPDM Class | Cardinality | Condition |
| :--- | :---: | :--- | :--- | :--- |
| **Objective** | → | **Objective** | 1..* : 1..* | 1:1 bridge. SAP extends with `sap_section_ref`. |
| **Objective** | → | **MultiplicityAdjustment** | 0..* : 0..* | Confirmatory studies with multiple primary endpoints only. Multiple objectives sharing a testing family drive `MultiplicityAdjustment` instances. |
| **Endpoint** | → | **Endpoint** | 1..* : 1..* | 1:1 for protocol-defined endpoints. `split` when SAP disambiguates one protocol endpoint into multiple SAP endpoints (e.g. GvHD grade II-IV → ep_009 + ep_010). |
| **Endpoint** | → | **Estimand** | 1..* : 1..* | Each endpoint yields one or more Estimands via `Estimand.variableOfInterest`. Protocol UUID recorded in `_crossReference`. |
| **Endpoint** | → | **AssumptionCheck** | 0..* : 0..* | When endpoint type implies a testable statistical assumption (TTE → proportional hazards; continuous → normality). Conditional on method. |
| **Estimand** | → | **Estimand** | 0..* : 1..* | 1:1 for protocol-defined estimands. `sap_reconstructed` when estimand exists only in SAP text with no protocol UUID (set `protocol_id: null`). |
| **Estimand** | → | **StatisticalAnalysisApproach** | 1..* : 1..* | **Core prediction link.** Every estimand drives at least one SAA. Endpoint type + BTA + Study type determine which method is predicted. |
| **Estimand** | → | **CensoringRule** | 0..* : 0..* | TTE endpoints only. One `CensoringRule` per TTE estimand. `CensoringRule.appliesToEstimand[]` is mandatory (1..*). |
| **Estimand** | → | **StatisticalHypothesis** | 0..* : 0..* | Confirmatory trials only. EAP, Phase 1, and purely descriptive studies: **0 instances** (correct). No nominal placeholder entries. |
| **Estimand** | → | **SensitivityAnalysis** | 0..* : 0..* | Where primary estimand requires robustness testing. Conditional. |
| **Estimand** | → | **MissingDataStrategy** | 1..* : 1..* | Always. Every estimand requires a declared missing data handling approach. |
| **Estimand** | → | **SampleSizeDetermination** | 0..* : 1 | Primary estimand only, confirmatory trials. `SampleSizeDetermination.power` is **0..1** — absent is correct for non-powered studies. |
| **Estimand.intercurrentEvents** | → | **IntercurrentEvent** | 1..* : 1..* | 1:1. ICEs in the protocol estimand carry forward with ICH E9(R1) strategy. |
| **StudyArm** | → | **StudyArm** | 1..* : 1..* | 1:1. |
| **StudyArm** | → | **StratificationFactor** | 0..* : 0..* | Randomised trials only. Stratification factors from the randomisation scheme. **0 instances** for single-arm studies. |

---

## 4. Populations & Subgroups

| USDM Object | → | SAPDM Class | Cardinality | Condition |
| :--- | :---: | :--- | :--- | :--- |
| **AnalysisPopulation** | → | **AnalysisPopulation** | 1..* : 1..* | 1:1. Extends with `isPrimary`, structured `inclusionCriteria`, `subsetOf` hierarchy. |
| **AnalysisPopulation** | → | **PopulationDefinition** | 1..* : 0..* | Derived. Each formal analysis population has a corresponding narrative-level definition. |
| **AnalysisPopulation** | → | **SubgroupAnalysis** | 0..* : 0..* | Conditional — pre-specified subgroups only. `SubgroupAnalysis.appliesToPopulation` links back. **0 instances** when no subgroups are protocol-defined. |
| **EligibilityCriterionItem** | → | **AnalysisPopulation** | 1..* : 1..* | I/E criteria populate `AnalysisPopulation.inclusionCriteria` and `exclusionCriteria` directly. |
| **EligibilityCriterionItem** | → | **ProtocolDeviationHandling** | 1..* : 0..1 | Violations of eligibility criteria are the principal source for `ProtocolDeviationHandling.deviationCategory`. Cardinality 0..1 on SADM side. |

---

## 5. Study Design Structure

| USDM Object | → | SAPDM Class | Cardinality | Condition |
| :--- | :---: | :--- | :--- | :--- |
| **StudyEpoch** | → | **StudyEpoch** | 1..* : 1..* | 1:1 or `merged` when SAP collapses protocol epochs (e.g. Conditioning + Post-Transplant → single SAP epoch). |
| **StudyEpoch** | → | **DataHandlingConvention** | 1..* : 1 | Epoch boundaries define observation windows for `visitWindowRule` and `studyDayCalculation`. Cardinality 1 on SADM side. |
| **StudyEpoch** | → | **InterimAnalysisDefinition** | 0..* : 0..* | When an epoch contains a pre-specified decision point or DMC look. **0 instances** when no interim is pre-specified. |
| **Encounter** | → | **DataHandlingConvention** | 1..* : 1 | Scheduled visits provide planned dates for visit window tie-breaking. |
| **StudyIntervention** | → | **StudyIntervention** | 1..* : 1..* | 1:1 or `merged` (CF + NF fractions → single SAP intervention). Extends with `dose`, `route`. |
| **StudyIntervention** | → | **NarrativeContent** | 0..* : 0..* | Concomitant medications not modelled as SADM `StudyIntervention` instances are absorbed into NarrativeContent. |

---

## 6. Safety

| USDM Object | → | SAPDM Class | Cardinality | Condition |
| :--- | :---: | :--- | :--- | :--- |
| **Activity** (AE / CE / SAFETY category) | → | **SafetyAnalysisFramework** | 0..* : 0..1 | Safety activities generate the safety analysis framework. Cardinality 0..1 on SADM side. |
| **Activity** (AE / CE / SAFETY category) | → | **AdverseEventDefinition** | 0..* : 1..* | Safety activities define individual AE/SAE/AESI types. `AdverseEventDefinition` instances owned by `SafetyAnalysisFramework`. |
| **Activity** (LB / LABORATORY category) | → | **ClinicalSignificanceCriteria** | 0..* : 0..* | Lab activities (CBC, blood chemistry, urinalysis) generate per-parameter clinical significance thresholds. |
| **extensionAttribute** (safetyDecisionPoints) | → | **InterimAnalysisDefinition** | 0..* : 0..* | Safety stopping rules map to `InterimAnalysisDefinition`. **0 instances** when no interim is pre-specified. |
| **Endpoint** (Safety type) | → | **ClinicalSignificanceCriteria** | 0..* : 0..* | Safety endpoints (labs, vitals) generate `ClinicalSignificanceCriteria` per parameter in addition to the Activity-driven path. |

---

## 7. Intra-SADM Relationships (SAP Layer)

New edges close structural gaps in the SADM schema. These do not exist as formal attributes
in `USDM_SAP_extension_v6.yaml` but are required for full KG connectivity.

| From | → | To | Label | Cardinality | Source |
|---|:---:|---|---|---|---|
| **CensoringRule** | → | **SAA** | `governs` | 0..* : 0..1 | **new** — fixes GAP-001 |
| **SAA** | → | **Endpoint** | `directlyAnalyzes` | 1..* : 1 | **new** — shortcut, fixes GAP-007 |
| **SafetyAnalysisFramework** | → | **Endpoint** | `assessedVia` | 0..1 : 0..* | **new** |
| **AdverseEventDefinition** | → | **Endpoint** | `feedsInto` | 0..* : 0..1 | **new** |
| **MissingDataStrategy** | → | **SAA** | `informs` | 0..* : 0..* | **new** |
| **StatisticalHypothesis** | → | **Estimand** | `testedBy` | 0..* : 1..* | **new** |
| **SensitivityAnalysis** | → | **SAA** | `mirrors` | 0..* : 1 | **new** |
| **AssumptionCheck** | → | **SAA** | `validates` | 0..* : 1..* | **new** |
| **SampleSizeDetermination** | → | **Estimand** | `poweredFor` | 1 : 0..* | **new** |
| **SubgroupAnalysis** | → | **AnalysisPopulation** | `restrictsTo` | 0..* : 1 | **new** |
| **ClinicalSignificanceCriteria** | → | **Endpoint** | `thresholdsFor` | 0..* : 1 | **new** |
| **MultiplicityAdjustment** | → | **StatisticalHypothesis** | `controls` | 0..* : 1..* | **new** |
| **StratificationFactor** | → | **AnalysisPopulation** | `stratifies` | 0..* : 1 | **new** |
| **InterimAnalysisDefinition** | → | **SAA** | `triggers` | 0..* : 0..* | **new** |
| **AnalysisSoftware** | → | **SAA** | `implements` | 0..* : 0..* | **new** |
| **DataHandlingConvention** | → | **Estimand** | `governs` | 1 : 0..* | **new** |
| **PopulationDefinition** | → | **AnalysisPopulation** | `formalizes` | 0..* : 0..1 | native |

---

## 8. Cardinality Reference by Study Type

| SAPDM Class | Cardinality | EAP/Descriptive | Single-Arm | Confirmatory | Randomised Multi-Arm |
|---|---|---|---|---|---|
| `StudyDefinitionDocument` | 1 | 1 | 1 | 1 | 1 |
| `DataHandlingConvention` | 1 | 1 | 1 | 1 | 1 |
| `SampleSizeDetermination` | 1 | 1 | 1 | 1 | 1 |
| `SampleSizeDetermination.power` | 0..1 | **0 (absent)** | **0 (absent)** | 1 | 1 |
| `AnalysisPopulation` | 1..* | 1..* | 1..* | 1..* | 1..* |
| `Estimand` | 1..* | 1..* | 1..* | 1..* | 1..* |
| `IntercurrentEvent` | 1..* per Estimand | 1..* | 1..* | 1..* | 1..* |
| `StatisticalAnalysisApproach` | 1..* | 1..* | 1..* | 1..* | 1..* |
| `MissingDataStrategy` | 1..* | 1..* | 1..* | 1..* | 1..* |
| `StatisticalHypothesis` | 0..* | **0** | **0** | 1..* | 1..* |
| `MultiplicityAdjustment` | 0..* | **0** | **0** | 0..* | **1..*** if >1 primary |
| `CensoringRule` | 0..* | 0..* if TTE | 0..* if TTE | 0..* if TTE | 0..* if TTE |
| `StratificationFactor` | 0..* | **0** | **0** | 0..* | 1..* |
| `SensitivityAnalysis` | 0..* | 0..* | 0..* | **1..*** for primary | **1..*** for primary |
| `SafetyAnalysisFramework` | 0..1 | 0..1 | 0..1 | 0..1 | 0..1 |
| `InterimAnalysisDefinition` | 0..* | **0** | 0..* | 0..* | 0..* |
| `SubgroupAnalysis` | 0..* | **0** (typical) | 0..* | 0..* | 0..* |
| `AssumptionCheck` | 0..* | 0..* | 0..* | 0..* | 0..* |
| `ProtocolDeviationHandling` | 0..1 | 0..1 | 0..1 | 0..1 | 0..1 |

---

## 9. Bridge Type Summary

| Bridge Type | Description | Example |
|---|---|---|
| `1:1` | Single USDM UUID → single SADM id | `ep_001 ← d3798bd8-…` |
| `split` | Single USDM UUID → 2+ SADM ids | GvHD grade II-IV → ep_009 + ep_010 |
| `merged` | 2+ USDM UUIDs → single SADM id | CF + NF fractions → int_001 |
| `reconstructed` | No USDM UUID; SADM from SAP text only | ep_014 (GRFS), ep_015 (cGRFS) |
| `derived` | SADM generated from USDM structural property | Epoch bounds → DataHandlingConvention |
| `inferred` | Relationship by domain matching, not schema | Activity → Endpoint via cdashDomain |

---

## 10. Schema Gap Register

| Gap | Affected Class | Issue | v7 Resolution |
|---|---|---|---|
| GAP-001 | `CensoringRule` | No `appliesToSAA` attribute in v5/v6 | Added `CensoringRule → SAA (governs)` intra-SADM edge |
| GAP-002 | `StatisticalHypothesis` | Cardinality 1..* forced nominal entries in EAP/descriptive studies | Cardinality 0..* in v6; zero instances is correct representation |
| GAP-003 | `SampleSizeDetermination.power` | Cardinality 1 forced `power=0.0` for non-powered studies | Cardinality 0..1 in v6; absent is correct |
| GAP-004 | `Estimand.intercurrentEvents` | Cardinality 1..* unsuitable for proportion-at-timepoint endpoints | Nominal ICE required; document in instance `_note` |
| GAP-005 | `ClinicalSignificanceCriteria.thresholdValue` | Cardinality 1 not satisfiable when SAP references protocol-defined ranges | Nominal placeholder; flag in instance `_note` |
| GAP-006 | `Activity → Endpoint` | No formal USDM link between SOA activities and protocol endpoints | Added as `new` edge; inference rules documented in Section 2 |
| GAP-007 | `SAA → Endpoint` | Only transitive via `SAA → Estimand → Endpoint` | Added `SAA → Endpoint (directlyAnalyzes)` intra-SADM edge |
