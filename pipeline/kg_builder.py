"""
USDM–SADM Knowledge Graph Builder
Reads PROT_001_usdm_4.0_combined.json + SAP_001_sadm.json
Produces kg_data.json consumed by kg_viewer.html
"""

import json
import re
import uuid
from collections import defaultdict
from pathlib import Path


# ---------------------------------------------------------------------------
# Schema constants — closed vocabulary (§5.1 node groups, §3 edge labels)
# Any value outside these sets raises a ValueError at build time.
# ---------------------------------------------------------------------------

NODE_GROUPS = {
    # Spec §5.1
    "BTA", "Intervention", "Objective", "Endpoint", "Activity",
    "Estimand", "ICE", "Population", "SAA", "CensoringRule",
    "MissingDataStrategy", "SafetyAnalysisFramework",
    # Additional structural classes present in USDM/SADM data
    "Encounter", "StudyArm", "StudyEpoch",
    "SensitivityAnalysis", "StatisticalHypothesis", "SampleSizeDetermination",
    "DataHandlingConvention", "StratificationFactor", "MultiplicityAdjustment",
    "AdverseEventDefinition", "ClinicalSignificanceCriteria",
    "ProtocolDeviationHandling", "AssumptionCheck", "AnalysisSoftware",
    "InterimAnalysis", "PopulationDefinition", "SubgroupAnalysis",
    "StudyDefinitionDocument", "SupplementaryAnalysis", "EligibilityCriterion",
}

# Edge labels drawn from spec §3 Domain A/B/C tables, supplemented by
# structural wiring edges required for graph connectivity.
EDGE_LABELS = {
    # Domain A — intra-USDM (spec §3)
    "scopes",           # BTA → Objective
    "treatedWith",      # BTA → Intervention
    "measuredBy",       # Objective → Endpoint
    "variableOfInterest",  # Estimand → Endpoint
    "appliesTo",        # Estimand → Population (and MDS → Estimand/Endpoint/Pop)
    "handles",          # Estimand → ICE
    "measures",         # Activity → Endpoint (inferred, dashed)
    "defines",          # EligibilityCriterion → Population (structural)
    # Domain B — intra-SADM (spec §3)
    "drives",           # Estimand → SAA  [also used as bridge]
    "governs",          # SAA → CensoringRule  (spec: "governed by" SAA→CR)
    "appliesToEstimand",  # CensoringRule → Estimand
    "mirrors",          # SensitivityAnalysis → SAA
    "formalizes",       # PopulationDefinition → Population
    "owns",             # SafetyAnalysisFramework → AdverseEventDefinition
    "affects",          # ProtocolDeviationHandling → Population
    "estimates",        # SAA → Estimand
    "usesPopulation",   # SAA → Population
    "directlyAnalyzes", # SAA → Endpoint (GAP-007)
    "variableOfInterest",  # Estimand → Endpoint (SADM)
    "thresholdsFor",    # ClinicalSignificanceCriteria → Endpoint
    "includes",         # SafetyAnalysisFramework → ClinicalSignificanceCriteria
    "implements",       # AnalysisSoftware → SAA
    "poweredFor",       # SampleSizeDetermination → Estimand
    "validates",        # AssumptionCheck → SAA
    "supplementsAnalysisOf",  # SupplementaryAnalysis → Estimand
    "restrictsTo",      # SubgroupAnalysis → Population
    "testedBy",         # StatisticalHypothesis → Estimand
    # Domain C — bridge (spec §3)
    "maps_to",          # protocol entity → SAP entity
    "anchors",          # Activity/BTA → SafetyAnalysisFramework/AnalysisSoftware
    "generates",        # Activity → SafetyAnalysisFramework
    "spawns",           # USDM Population → PopulationDefinition
    "populatesCriteria",  # EligibilityCriterion → SADM Population
    "informs",          # EligibilityCriterion → ProtocolDeviationHandling
    # Structural wiring bridges (reachability — not named in spec but load-bearing)
    "definesWindowsFor",   # Epoch → DataHandlingConvention
    "powersDetermination", # Estimand → SampleSizeDetermination
    "requires",            # Estimand (USDM) → CensoringRule
    "requiresHandling",    # Estimand (USDM) → MissingDataStrategy
    "requiresRobustnessTest",  # Estimand (USDM) → SensitivityAnalysis
    "requiresCheck",       # Estimand (USDM) → AssumptionCheck
    "supplementedBy",      # Estimand (USDM) → SupplementaryAnalysis
    "contextualizes",      # BTA → StudyDefinitionDocument (study-level)
}


# ---------------------------------------------------------------------------
# Colour palette (from requirements §5.3)
# ---------------------------------------------------------------------------
PALETTE = {
    "BTA":                    {"background": "#1a6694", "border": "#145278"},
    "Intervention":           {"background": "#1a6694", "border": "#145278"},
    "Objective":              {"background": "#2c3e50", "border": "#1a252f"},
    "Endpoint":               {"background": "#c0392b", "border": "#922b21"},
    "Activity":               {"background": "#d35400", "border": "#a04000"},
    "Estimand":               {"background": "#2980b9", "border": "#1f618d"},
    "ICE":                    {"background": "#e67e22", "border": "#ca6f1e"},
    "Population":             {"background": "#8e44ad", "border": "#6c3483"},
    "SAA":                    {"background": "#16a085", "border": "#117a65"},
    "CensoringRule":          {"background": "#7f8c8d", "border": "#616a6b"},
    "MissingDataStrategy":    {"background": "#27ae60", "border": "#1e8449"},
    "SafetyAnalysisFramework":{"background": "#e74c3c", "border": "#c0392b"},
    "Encounter":              {"background": "#9b59b6", "border": "#7d3c98"},
    "SensitivityAnalysis":    {"background": "#2ecc71", "border": "#27ae60"},
    "StatisticalHypothesis":  {"background": "#f39c12", "border": "#d68910"},
    "SampleSizeDetermination":{"background": "#1abc9c", "border": "#17a589"},
    "DataHandlingConvention": {"background": "#5dade2", "border": "#2e86c1"},
    "StratificationFactor":   {"background": "#a569bd", "border": "#7d3c98"},
    "MultiplicityAdjustment": {"background": "#f1948a", "border": "#c0392b"},
    "AdverseEventDefinition": {"background": "#e74c3c", "border": "#c0392b"},
    "ClinicalSignificanceCriteria": {"background": "#45b39d", "border": "#117a65"},
    "ProtocolDeviationHandling": {"background": "#a9cce3", "border": "#2e86c1"},
    "AssumptionCheck":        {"background": "#f9e79f", "border": "#d4ac0d"},
    "AnalysisSoftware":       {"background": "#85c1e9", "border": "#2980b9"},
    "InterimAnalysis":        {"background": "#f0b27a", "border": "#e67e22"},
    "PopulationDefinition":   {"background": "#c39bd3", "border": "#7d3c98"},
    "SubgroupAnalysis":       {"background": "#a2d9ce", "border": "#1abc9c"},
    "StudyDefinitionDocument":{"background": "#34495e", "border": "#1c2833"},
    "SupplementaryAnalysis":  {"background": "#f7dc6f", "border": "#d4ac0d"},
    "EligibilityCriterion":   {"background": "#aed6f1", "border": "#2980b9"},
    "StudyArm":               {"background": "#b7950b", "border": "#9a7d0a"},
    "StudyEpoch":             {"background": "#1f618d", "border": "#154360"},
}

FONT_COLOR = "#ffffff"
FONT_COLOR_DARK = "#2c3e50"
DARK_BG_GROUPS = {
    "AssumptionCheck", "ClinicalSignificanceCriteria", "SubgroupAnalysis",
    "PopulationDefinition", "StratificationFactor", "MultiplicityAdjustment",
    "AnalysisSoftware", "InterimAnalysis", "SupplementaryAnalysis", "EligibilityCriterion",
}


def node_style(group):
    if group not in NODE_GROUPS:
        raise ValueError(f"Unknown node group: {group!r}. Add to NODE_GROUPS.")
    colors = PALETTE.get(group, {"background": "#95a5a6", "border": "#7f8c8d"})
    fc = FONT_COLOR_DARK if group in DARK_BG_GROUPS else FONT_COLOR
    return {
        "color": {"background": colors["background"], "border": colors["border"]},
        "font": {"color": fc, "size": 11},
        "shape": "box",
        "borderWidth": 2,
        "shadow": True,
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def short_id():
    return str(uuid.uuid4())[:8]


def safe_str(v, max_len=80):
    if v is None:
        return ""
    s = str(v)
    return s[:max_len] + ("…" if len(s) > max_len else "")


def get_ext_attr(ext_list, url_fragment):
    """Extract valueString from extensionAttributes by URL fragment."""
    for ea in ext_list or []:
        url = ea.get("url", "")
        if url_fragment in url:
            return ea.get("valueString", "")
    return ""


def tokenize(text):
    if not text:
        return set()
    tokens = re.findall(r"[a-z]{3,}", text.lower())
    stopwords = {"the", "and", "for", "with", "from", "that", "this",
                 "will", "are", "was", "has", "not", "all", "any",
                 "each", "per", "time", "day", "days", "date"}
    return set(t for t in tokens if t not in stopwords)


def tokenize_est_name(text):
    """Tokenize estimand names — strip structural prefixes that dilute Jaccard."""
    if not text:
        return set()
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    stopwords = {"the", "and", "for", "with", "from", "or", "of", "in", "a", "an",
                 "primary", "secondary", "safety", "estimand", "analysis", "study"}
    return {t for t in tokens if t not in stopwords and len(t) > 1}


def jaccard(a, b):
    ta, tb = tokenize(a), tokenize(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def jaccard_est(a, b):
    """Jaccard for estimand name matching (uses tighter stopword set)."""
    ta, tb = tokenize_est_name(a), tokenize_est_name(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def containment(short_text, long_text):
    """Fraction of short_text tokens present in long_text. 1.0 = fully contained."""
    ts, tl = tokenize(short_text), tokenize(long_text)
    if not ts:
        return 0.0
    return len(ts & tl) / len(ts)


def decode_code(code_obj):
    if isinstance(code_obj, dict):
        return code_obj.get("decode", code_obj.get("code", ""))
    return str(code_obj) if code_obj else ""


def tooltip_html(instance):
    lines = []
    for k, v in instance.items():
        if k.startswith("_") or k == "instanceType":
            continue
        if isinstance(v, dict):
            v = decode_code(v) or json.dumps(v)[:80]
        elif isinstance(v, list):
            v = f"[{len(v)} items]"
        if v:
            lines.append(f"<b>{k}:</b> {safe_str(str(v), 120)}")
    return "<br>".join(lines[:20])


# ---------------------------------------------------------------------------
# USDM extraction
# ---------------------------------------------------------------------------

def extract_usdm(usdm_data):
    study = usdm_data.get("study", usdm_data)
    versions = study.get("versions", [])
    if not versions:
        raise ValueError("No versions in USDM JSON")
    version = versions[0]
    design = version.get("studyDesigns", [{}])[0]

    btas = version.get("businessTherapeuticAreas", [])
    interventions = version.get("studyInterventions", [])
    objectives = design.get("objectives", [])
    estimands = design.get("estimands", [])
    populations = design.get("analysisPopulations", [])
    activities = design.get("activities", [])
    encounters = design.get("encounters", [])
    arms = design.get("arms", [])
    epochs = design.get("epochs", [])
    study_cells = design.get("studyCells", [])
    study_phase = design.get("studyPhase", {})
    study_type = design.get("studyType", {})

    endpoints = []
    for obj in objectives:
        for ep in obj.get("endpoints", []):
            ep = dict(ep)
            ep["_objective_id"] = obj.get("id")
            endpoints.append(ep)

    eligibility_items = version.get("eligibilityCriterionItems", [])

    return {
        "design_id": design.get("id"),
        "study_id": study.get("id", "STUDY_001"),
        "study_name": study.get("name", ""),
        "study_phase": decode_code(study_phase),
        "study_type": decode_code(study_type),
        "btas": btas,
        "interventions": interventions,
        "objectives": objectives,
        "endpoints": endpoints,
        "estimands": estimands,
        "populations": populations,
        "activities": activities,
        "encounters": encounters,
        "arms": arms,
        "epochs": epochs,
        "study_cells": study_cells,
        "eligibility_items": eligibility_items,
    }


# ---------------------------------------------------------------------------
# Activity → Endpoint inference (Domain A, §6)
# ---------------------------------------------------------------------------
DOMAIN_ENDPOINT_MAP = {
    ("LB", "LABORATORY"):        "lab",
    ("LB", "SPECIMEN_COLLECTION"): "chimerism",
    ("CE", "SAFETY"):            "gvhd",
    ("AE", "SAFETY"):            "safety",
    ("TU", "EFFICACY"):          "efficacy",
    ("EX", "OTHER"):             "exposure",
    ("VS", "VITAL_SIGNS"):       "safety",
    ("QS", "QUESTIONNAIRE"):     "pqol",
    ("MB", "LABORATORY"):        "infection",
}

ENDPOINT_CATEGORY_HINTS = {
    "lab":       ["engraftment", "neutrophil", "platelet", "anc", "cbc", "chimerism",
                  "donor", "blood", "marrow", "bilirubin", "lab"],
    "chimerism": ["chimerism", "donor"],
    "gvhd":      ["gvhd", "graft", "chronic", "acute"],
    "safety":    ["safety", "adverse", "ae", "sae", "toxicity", "infection"],
    "efficacy":  ["relapse", "survival", "mortality", "dfs", "nrm", "disease",
                  "response", "progression"],
    "exposure":  [],
    "pqol":      ["qol", "hrqol", "pro", "questionnaire"],
    "infection": ["infection", "pcr", "viral", "bacterial"],
}


def infer_activity_endpoint_links(activities, endpoints):
    """Return list of {activity_id, endpoint_id, inference_rule}"""
    links = []
    for act in activities:
        ext = act.get("extensionAttributes", [])
        cdash = get_ext_attr(ext, "cdashDomain")
        category = get_ext_attr(ext, "category")
        cdash_u = (cdash or "").upper().strip()
        cat_u = (category or "").upper().strip()

        if cdash_u == "EX":
            continue

        hint = DOMAIN_ENDPOINT_MAP.get((cdash_u, cat_u))
        if not hint:
            for (d, c), h in DOMAIN_ENDPOINT_MAP.items():
                if d == cdash_u:
                    hint = h
                    break

        if not hint:
            continue

        hint_keywords = ENDPOINT_CATEGORY_HINTS.get(hint, [])
        act_name = act.get("name", "")

        for ep in endpoints:
            ep_text = (ep.get("description", "") + " " + ep.get("name", "")).lower()
            category_match = any(kw in ep_text for kw in hint_keywords)
            jac = jaccard(act_name, ep_text)
            if category_match or jac > 0.2:
                rule = f"{cdash_u}/{cat_u} + token_match(j={jac:.2f})"
                links.append({
                    "activity_id": act["id"],
                    "endpoint_id": ep["id"],
                    "inference_rule": rule,
                })

    seen = set()
    deduped = []
    for lnk in links:
        k = (lnk["activity_id"], lnk["endpoint_id"])
        if k not in seen:
            seen.add(k)
            deduped.append(lnk)
    return deduped


# ---------------------------------------------------------------------------
# ID resolution helpers
# ---------------------------------------------------------------------------

def build_usdm_name_index(usdm):
    """Build {sadm_class -> {normalised_name -> usdm_uuid}}"""
    idx = defaultdict(dict)

    for ep in usdm["endpoints"]:
        name = (ep.get("description", "") or ep.get("name", "")).lower().strip()
        idx["Endpoint"][name] = ep["id"]
        short = ep.get("name", "").lower().strip()
        if short:
            idx["Endpoint"][short] = ep["id"]

    for obj in usdm["objectives"]:
        name = (obj.get("text", "") or obj.get("name", "")).lower().strip()
        idx["Objective"][name] = obj["id"]

    for est in usdm["estimands"]:
        name = (est.get("name", "") or "").lower().strip()
        idx["Estimand"][name] = est["id"]

    for pop in usdm["populations"]:
        name = (pop.get("name", "") or "").lower().strip()
        idx["AnalysisPopulation"][name] = pop["id"]

    for arm in usdm["arms"]:
        name = (arm.get("name", "") or "").lower().strip()
        idx["StudyArm"][name] = arm["id"]

    for epoch in usdm["epochs"]:
        name = (epoch.get("name", "") or "").lower().strip()
        idx["StudyEpoch"][name] = epoch["id"]

    for inv in usdm["interventions"]:
        name = (inv.get("name", "") or "").lower().strip()
        idx["StudyIntervention"][name] = inv["id"]

    return idx


def slug_to_keywords(slug):
    parts = re.split(r"[_\-\s]+", slug.lower())
    stopwords = {"est", "saa", "cr", "ap", "ep", "id", "the", "and", "for", "of"}
    return set(p for p in parts if p and p not in stopwords and len(p) > 2)


def build_sadm_id_resolver(sadm_instances, id_field="id", name_field="name"):
    valid_ids = {inst[id_field] for inst in sadm_instances if inst.get(id_field)}
    name_map = {}
    for inst in sadm_instances:
        actual_id = inst.get(id_field)
        if not actual_id:
            continue
        name_map[actual_id] = (inst.get(name_field) or "").lower()

    def resolve(ref_id):
        if ref_id in valid_ids:
            return ref_id
        ref_kws = slug_to_keywords(ref_id)
        if not ref_kws:
            return None
        best_id, best_score = None, 0
        for actual_id, name in name_map.items():
            overlap = len(ref_kws & tokenize(name))
            if overlap > best_score:
                best_score = overlap
                best_id = actual_id
        return best_id if best_score >= 1 else None

    return resolve


def best_usdm_match(sadm_name, usdm_class_idx, threshold=0.3):
    if not sadm_name:
        return None
    sadm_lower = sadm_name.lower().strip()
    if sadm_lower in usdm_class_idx:
        return usdm_class_idx[sadm_lower]
    best_id, best_score = None, 0.0
    for usdm_name, uid in usdm_class_idx.items():
        j = jaccard(sadm_name, usdm_name)
        if j > best_score:
            best_score = j
            best_id = uid
    if best_score >= threshold:
        return best_id
    return None


# ---------------------------------------------------------------------------
# KG Node + Edge builders
# ---------------------------------------------------------------------------

class KGBuilder:
    def __init__(self, study_id):
        self.study_id = study_id
        self.current_sap = None
        self.nodes = {}
        self.edges = []
        self._edge_seen = set()

    def set_sap(self, sap_tag):
        self.current_sap = sap_tag

    def add_node(self, node_id, label, group, domain, properties=None, tooltip=None):
        if node_id in self.nodes:
            return
        style = node_style(group)  # raises if group not in NODE_GROUPS
        node = {
            "id": node_id,
            "label": label,
            "group": group,
            "domain": domain,
            "study_id": self.study_id,
            "tooltip": tooltip or "",
            "properties": properties or {},
            **style,
        }
        if self.current_sap:
            node["sap_id"] = self.current_sap
        self.nodes[node_id] = node

    def add_edge(self, from_id, to_id, label, domain, bridge_type=None,
                 dashes=False, inference_rule=None):
        if label not in EDGE_LABELS:
            raise ValueError(f"Unknown edge label: {label!r}. Add to EDGE_LABELS.")
        key = (from_id, to_id, label)
        if key in self._edge_seen:
            return
        self._edge_seen.add(key)
        edge = {
            "id": f"e_{short_id()}",
            "from": from_id,
            "to": to_id,
            "label": label,
            "domain": domain,
            "study_id": self.study_id,
            "dashes": dashes,
        }
        if bridge_type:
            edge["bridge_type"] = bridge_type
        if inference_rule:
            edge["inference_rule"] = inference_rule
        self.edges.append(edge)

    def to_dict(self):
        return {
            "nodes": list(self.nodes.values()),
            "edges": self.edges,
            "study_id": self.study_id,
            "palette": PALETTE,
        }


# ---------------------------------------------------------------------------
# Domain A — intra-USDM nodes + edges
# ---------------------------------------------------------------------------

def build_usdm_domain(kg, usdm, activity_ep_links):

    # BTA nodes
    bta_ids = []
    for bta in usdm["btas"]:
        bid = bta.get("id", f"bta_{short_id()}")
        decode = bta.get("decode", "BTA")
        kg.add_node(bid, f"BTA\n{decode}", "BTA", "usdm",
                    properties=bta, tooltip=tooltip_html(bta))
        bta_ids.append(bid)

    # StudyIntervention nodes
    inv_ids = {}
    for inv in usdm["interventions"]:
        iid = inv.get("id", f"inv_{short_id()}")
        name = inv.get("name", "Intervention")
        kg.add_node(iid, f"Intervention\n{safe_str(name, 30)}", "Intervention", "usdm",
                    properties=inv, tooltip=tooltip_html(inv))
        inv_ids[iid] = iid
        for bid in bta_ids:
            kg.add_edge(bid, iid, "treatedWith", "usdm")

    # StudyArm nodes
    arm_ids = {}
    for arm in usdm["arms"]:
        aid = arm.get("id", f"arm_{short_id()}")
        name = arm.get("name", "Arm")
        kg.add_node(aid, f"Arm\n{safe_str(name, 30)}", "StudyArm", "usdm",
                    properties=arm, tooltip=tooltip_html(arm))
        arm_ids[arm.get("name", "")] = aid

    # StudyEpoch nodes
    epoch_ids = {}
    for ep in usdm["epochs"]:
        eid = ep.get("id", f"epoch_{short_id()}")
        name = ep.get("name", "Epoch")
        kg.add_node(eid, f"Epoch\n{safe_str(name, 30)}", "StudyEpoch", "usdm",
                    properties=ep, tooltip=tooltip_html(ep))
        epoch_ids[ep.get("name", "")] = eid

    # Encounter nodes
    enc_ids = {}
    for enc in usdm["encounters"]:
        encid = enc.get("id", f"enc_{short_id()}")
        name = enc.get("name", "Encounter")
        kg.add_node(encid, f"Encounter\n{safe_str(name, 30)}", "Encounter", "usdm",
                    properties=enc, tooltip=tooltip_html(enc))
        enc_ids[encid] = encid

    # Objective nodes
    obj_ids = {}
    for obj in usdm["objectives"]:
        oid = obj.get("id", f"obj_{short_id()}")
        text = safe_str(obj.get("text", obj.get("name", "Objective")), 40)
        kg.add_node(oid, f"Objective\n{text}", "Objective", "usdm",
                    properties=obj, tooltip=tooltip_html(obj))
        obj_ids[oid] = oid
        for bid in bta_ids:
            kg.add_edge(bid, oid, "scopes", "usdm")  # spec §3: BTA → Objective

    # Endpoint nodes (USDM)
    ep_ids = {}
    for ep in usdm["endpoints"]:
        epid = ep.get("id", f"ep_{short_id()}")
        desc = safe_str(ep.get("description", ep.get("name", "Endpoint")), 40)
        kg.add_node(epid, f"Endpoint\n{desc}", "Endpoint", "usdm",
                    properties=ep, tooltip=tooltip_html(ep))
        ep_ids[epid] = epid
        obj_parent = ep.get("_objective_id")
        if obj_parent and obj_parent in obj_ids:
            kg.add_edge(obj_parent, epid, "measuredBy", "usdm")  # spec §3: Objective → Endpoint

    # AnalysisPopulation nodes (USDM)
    pop_ids = {}
    for pop in usdm["populations"]:
        pid = pop.get("id", f"pop_{short_id()}")
        name = safe_str(pop.get("name", "Population"), 30)
        kg.add_node(pid, f"Population\n{name}", "Population", "usdm",
                    properties=pop, tooltip=tooltip_html(pop))
        pop_ids[pid] = pid

    # Estimand nodes (USDM)
    usdm_est_ids = {}
    for est in usdm["estimands"]:
        estid = est.get("id", f"est_{short_id()}")
        ices = est.get("intercurrentEvents", [])
        name = safe_str(est.get("name", "Estimand"), 35)
        kg.add_node(estid, f"Estimand\n{name}", "Estimand", "usdm",
                    properties=est, tooltip=tooltip_html(est))
        usdm_est_ids[estid] = estid

        ap = est.get("analysisPopulation", {})
        ap_id = ap.get("id") if isinstance(ap, dict) else None
        if ap_id and ap_id in pop_ids:
            kg.add_edge(estid, ap_id, "appliesTo", "usdm")  # spec §3

        voi = est.get("variableOfInterest", {})
        voi_id = voi.get("id") if isinstance(voi, dict) else None
        if voi_id and voi_id in ep_ids:
            kg.add_edge(estid, voi_id, "variableOfInterest", "usdm")  # spec §3

        for ice in ices:
            ice_id = ice.get("id", f"ice_{short_id()}")
            ice_name = safe_str(ice.get("name", "ICE"), 35)
            kg.add_node(ice_id, f"ICE\n{ice_name}", "ICE", "usdm",
                        properties=ice, tooltip=tooltip_html(ice))
            kg.add_edge(estid, ice_id, "handles", "usdm")  # spec §3

    # Activity nodes (USDM)
    act_nodes = {}
    for act in usdm["activities"]:
        actid = act.get("id", f"act_{short_id()}")
        ext = act.get("extensionAttributes", [])
        cdash = get_ext_attr(ext, "cdashDomain")
        cat = get_ext_attr(ext, "category")
        name = safe_str(act.get("name", "Activity"), 35)
        label_extra = f"[{cdash}/{cat}]" if cdash else ""
        kg.add_node(actid, f"Activity\n{name}\n{label_extra}", "Activity", "usdm",
                    properties={**act, "cdashDomain": cdash, "category": cat},
                    tooltip=tooltip_html({**act, "cdashDomain": cdash, "category": cat}))
        act_nodes[actid] = actid

    # EligibilityCriterionItem nodes
    elig_ids = {}
    for item in usdm.get("eligibility_items", []):
        eid = item.get("id", f"elig_{short_id()}")
        cat = item.get("category", "")
        text = safe_str(item.get("text", "Criterion"), 40)
        kg.add_node(eid, f"Eligibility\n[{cat}]\n{text}", "EligibilityCriterion", "usdm",
                    properties=item, tooltip=tooltip_html(item))
        elig_ids[eid] = eid
        for pid in pop_ids:
            kg.add_edge(eid, pid, "defines", "usdm")
            break  # connect once to first population

    # Activity → Endpoint inferred edges (spec §6)
    linked_acts = set()
    for lnk in activity_ep_links:
        act_id = lnk["activity_id"]
        ep_id = lnk["endpoint_id"]
        if act_id in act_nodes and ep_id in ep_ids:
            kg.add_edge(act_id, ep_id, "measures", "usdm",
                        dashes=True, inference_rule=lnk["inference_rule"])
            linked_acts.add(act_id)

    # Fallback: Activities with no endpoint link → BTA (structural reachability)
    for act_id in act_nodes:
        if act_id not in linked_acts and bta_ids:
            kg.add_edge(bta_ids[0], act_id, "scopes", "usdm")

    # Encounters → BTA (structural reachability; USDM data has no enc cross-refs)
    for enc_id in enc_ids:
        if bta_ids:
            kg.add_edge(bta_ids[0], enc_id, "scopes", "usdm")

    # StudyArm → StudyEpoch via studyCells
    arm_id_set = set(arm_ids.values())
    epoch_id_set = set(epoch_ids.values())
    for cell in (usdm.get("study_cells") or []):
        arm_id = cell.get("armId")
        epoch_id = cell.get("epochId")
        if arm_id in arm_id_set and epoch_id in epoch_id_set:
            kg.add_edge(arm_id, epoch_id, "scopes", "usdm")

    return {
        "bta_ids": bta_ids,
        "inv_ids": inv_ids,
        "obj_ids": obj_ids,
        "ep_ids": ep_ids,
        "pop_ids": pop_ids,
        "usdm_est_ids": usdm_est_ids,
        "arm_ids": arm_ids,
        "epoch_ids": epoch_ids,
        "enc_ids": enc_ids,
        "act_nodes": act_nodes,
        "elig_ids": elig_ids,
    }


# ---------------------------------------------------------------------------
# Domain B — intra-SADM nodes + edges
# ---------------------------------------------------------------------------

def build_sadm_domain(kg, sadm, usdm_name_idx, usdm_ids):
    sid = kg.study_id

    # ---------- StudyDefinitionDocument ----------
    sap_doc = sadm.get("sapDocument", {})
    if not sap_doc:
        sap_doc = {"id": "doc_001", "name": "SAP Document"}
    doc_id = sap_doc.get("id", "doc_001")
    kg.add_node(doc_id, f"SAP Doc\n{safe_str(sap_doc.get('name','SAP'),30)}",
                "StudyDefinitionDocument", "sadm", properties=sap_doc, tooltip=tooltip_html(sap_doc))

    # ---------- Objectives (SADM) ----------
    sadm_obj_ids = {}
    for obj in sadm.get("objectives", []):
        oid = obj.get("id", f"sobj_{short_id()}")
        text = safe_str(obj.get("text", obj.get("name", "Obj")), 35)
        kg.add_node(oid, f"Objective\n{text}", "Objective", "sadm",
                    properties=obj, tooltip=tooltip_html(obj))
        sadm_obj_ids[oid] = oid

    # ---------- Endpoints (SADM) ----------
    sadm_ep_ids = {}
    for ep in sadm.get("endpoints", []):
        epid = ep.get("id", f"sep_{short_id()}")
        name = safe_str(ep.get("name", "Endpoint"), 35)
        kg.add_node(epid, f"Endpoint\n{name}", "Endpoint", "sadm",
                    properties=ep, tooltip=tooltip_html(ep))
        sadm_ep_ids[epid] = epid
        # Support both objectiveIds (array) and objectiveId (scalar)
        obj_refs = list(ep.get("objectiveIds") or [])
        if ep.get("objectiveId"):
            obj_refs.append(ep["objectiveId"])
        for obj_id in obj_refs:
            if obj_id in sadm_obj_ids:
                kg.add_edge(obj_id, epid, "measuredBy", "sadm")

    # Also wire via obj.endpointIds (reverse direction in data)
    for obj in sadm.get("objectives", []):
        obj_id = obj.get("id")
        if obj_id not in sadm_obj_ids:
            continue
        for epid in (obj.get("endpointIds") or []):
            if epid in sadm_ep_ids:
                kg.add_edge(obj_id, epid, "measuredBy", "sadm")

    # ---------- StudyArms (SADM) ----------
    sadm_arm_ids = {}
    for arm in sadm.get("studyArms", []):
        aid = arm.get("id", f"sarm_{short_id()}")
        name = safe_str(arm.get("name", "Arm"), 30)
        kg.add_node(aid, f"Arm\n{name}", "StudyArm", "sadm",
                    properties=arm, tooltip=tooltip_html(arm))
        sadm_arm_ids[aid] = aid

    # ---------- StudyEpochs (SADM) ----------
    sadm_epoch_ids = {}
    for ep in sadm.get("studyEpochs", []):
        eid = ep.get("id", f"sepoch_{short_id()}")
        name = safe_str(ep.get("name", "Epoch"), 30)
        kg.add_node(eid, f"Epoch\n{name}", "StudyEpoch", "sadm",
                    properties=ep, tooltip=tooltip_html(ep))
        sadm_epoch_ids[eid] = eid

    # ---------- StudyInterventions (SADM) ----------
    sadm_inv_ids = {}
    for inv in sadm.get("studyInterventions", []):
        iid = inv.get("id", f"sinv_{short_id()}")
        name = safe_str(inv.get("name", "Intervention"), 30)
        kg.add_node(iid, f"Intervention\n{name}", "Intervention", "sadm",
                    properties=inv, tooltip=tooltip_html(inv))
        sadm_inv_ids[iid] = iid

    # ---------- AnalysisPopulations (SADM) ----------
    sadm_pop_ids = {}
    for pop in sadm.get("analysisPopulations", []):
        pid = pop.get("id", f"spop_{short_id()}")
        name = safe_str(pop.get("name", "Population"), 30)
        pop_type = decode_code(pop.get("populationType", {}))
        kg.add_node(pid, f"Population\n{name}\n{pop_type}", "Population", "sadm",
                    properties=pop, tooltip=tooltip_html(pop))
        sadm_pop_ids[pid] = pid

    # ---------- PopulationDefinitions (SADM) ----------
    for pd in sadm.get("populationDefinitions", []):
        pdid = pd.get("id", f"pd_{short_id()}")
        name = safe_str(pd.get("name", "PopDef"), 35)
        kg.add_node(pdid, f"PopDef\n{name}", "PopulationDefinition", "sadm",
                    properties=pd, tooltip=tooltip_html(pd))
        linked = False
        for apid in (pd.get("formalizesPopulationIds") or []):
            if apid in sadm_pop_ids:
                kg.add_edge(pdid, apid, "formalizes", "sadm")  # spec §3 Domain B
                linked = True
        if not linked:
            pd_name = (pd.get("name") or "").lower()
            for spop in sadm.get("analysisPopulations", []):
                if jaccard(pd_name, (spop.get("name") or "").lower()) >= 0.4:
                    if spop["id"] in sadm_pop_ids:
                        kg.add_edge(pdid, spop["id"], "formalizes", "sadm")
                        break

    # ---------- StratificationFactors (SADM) ----------
    strat_ids = {}
    for sf in sadm.get("stratificationFactors", []):
        sfid = sf.get("id", f"sf_{short_id()}")
        name = safe_str(sf.get("factorName") or sf.get("name", "StratFactor"), 35)
        kg.add_node(sfid, f"Stratification\n{name}", "StratificationFactor", "sadm",
                    properties=sf, tooltip=tooltip_html(sf))
        strat_ids[sfid] = sfid
        linked = False
        apid = sf.get("appliesToPopulationId")
        if apid and apid in sadm_pop_ids:
            kg.add_edge(sfid, apid, "appliesTo", "sadm")
            linked = True
        if not linked:
            # fallback: connect to SAP doc
            kg.add_edge(doc_id, sfid, "includes", "sadm")

    # Stale-ID resolvers
    est_resolver = build_sadm_id_resolver(sadm.get("estimands", []))
    saa_resolver = build_sadm_id_resolver(sadm.get("statisticalAnalysisApproaches", []))

    # ---------- Estimands (SADM) ----------
    sadm_est_ids = {}
    for est in sadm.get("estimands", []):
        estid = est.get("id", f"sest_{short_id()}")
        name = safe_str(est.get("name", "Estimand"), 35)
        measure = decode_code(est.get("summaryMeasure", {}))
        kg.add_node(estid, f"Estimand\n{name}\n{safe_str(measure,25)}", "Estimand", "sadm",
                    properties=est, tooltip=tooltip_html(est))
        sadm_est_ids[estid] = estid

        voi_id = est.get("variableOfInterestId")
        if voi_id and voi_id in sadm_ep_ids:
            kg.add_edge(estid, voi_id, "variableOfInterest", "sadm")

        ap_id = est.get("analysisPopulationId")
        if ap_id and ap_id in sadm_pop_ids:
            kg.add_edge(estid, ap_id, "appliesTo", "sadm")

        for ice_idx, ice in enumerate(est.get("intercurrentEvents", [])):
            # Use compound ID: parent estimand + position, not the shared NCI code
            ice_id = f"{estid}_ice_{ice_idx}"
            ice_name = safe_str(ice.get("name", "ICE"), 35)
            strategy = decode_code(ice.get("strategy", {}))
            kg.add_node(ice_id, f"ICE\n{ice_name}\n{strategy}", "ICE", "sadm",
                        properties=ice, tooltip=tooltip_html(ice))
            kg.add_edge(estid, ice_id, "handles", "sadm")

    # Name index for SAA → Estimand name resolution
    sadm_est_name_idx = {}
    for est in sadm.get("estimands", []):
        n = (est.get("name") or "").lower().strip()
        if n:
            sadm_est_name_idx[n] = est["id"]
        voi_name = (est.get("variableOfInterestName") or "").lower().strip()
        if voi_name:
            sadm_est_name_idx[voi_name] = est["id"]

    def resolve_saa_to_estimand(ref_name):
        if not ref_name:
            return None
        low = ref_name.lower().strip()
        if low in sadm_est_name_idx:
            return sadm_est_name_idx[low]
        best_id, best_score = None, 0.0
        for ename, eid in sadm_est_name_idx.items():
            j = jaccard(low, ename)
            if j > best_score:
                best_score, best_id = j, eid
        return best_id if best_score >= 0.3 else None

    # ---------- SAA ----------
    saa_ids = {}
    for saa in sadm.get("statisticalAnalysisApproaches", []):
        saaid = saa.get("id", f"saa_{short_id()}")
        method = decode_code(saa.get("methodType", {}))
        name = safe_str(saa.get("name", method or "SAA"), 35)
        kg.add_node(saaid, f"SAA\n{name}\n{safe_str(method,25)}", "SAA", "sadm",
                    properties={**saa, "methodType": method}, tooltip=tooltip_html(saa))
        saa_ids[saaid] = saaid

        linked_ests = []
        for est_ref in (saa.get("appliesToEstimandIds") or []):
            est_id = est_resolver(est_ref)
            if est_id and est_id in sadm_est_ids:
                kg.add_edge(saaid, est_id, "estimates", "sadm")
                linked_ests.append(est_id)
        if not linked_ests:
            for est_name in (saa.get("appliesToEstimandNames") or []):
                est_id = resolve_saa_to_estimand(est_name)
                if est_id and est_id in sadm_est_ids:
                    kg.add_edge(saaid, est_id, "estimates", "sadm")

        pop_id = saa.get("appliesToPopulationId")
        if pop_id and pop_id in sadm_pop_ids:
            kg.add_edge(saaid, pop_id, "usesPopulation", "sadm")
        elif not pop_id:
            pop_name = (saa.get("appliesToPopulationName") or "").lower()
            if pop_name:
                for spop in sadm.get("analysisPopulations", []):
                    if jaccard(pop_name, (spop.get("name") or "").lower()) >= 0.4:
                        if spop["id"] in sadm_pop_ids:
                            kg.add_edge(saaid, spop["id"], "usesPopulation", "sadm")
                            break

    # ---------- Censoring Rules ----------
    cr_ids = {}
    for cr in sadm.get("censoringRules", []):
        crid = cr.get("id", f"cr_{short_id()}")
        name = safe_str(cr.get("name", cr.get("id", "CensoringRule")), 35)
        kg.add_node(crid, f"CensoringRule\n{name}", "CensoringRule", "sadm",
                    properties=cr, tooltip=tooltip_html(cr))
        cr_ids[crid] = crid

        for est_ref in (cr.get("appliesToEstimandIds") or []):
            est_id = est_resolver(est_ref)
            if est_id and est_id in sadm_est_ids:
                kg.add_edge(crid, est_id, "appliesToEstimand", "sadm")  # spec §3 Domain B

        # CensoringRule → SAA (governs) — spec §3 Domain B
        saa_ref = cr.get("appliesToSAAId")
        saa_id = saa_resolver(saa_ref) if saa_ref else None
        if saa_id and saa_id in saa_ids:
            kg.add_edge(crid, saa_id, "governs", "sadm")

    # ---------- Missing Data Strategies ----------
    mds_ids = {}
    for mds in sadm.get("missingDataStrategies", []):
        mdsid = mds.get("id", f"mds_{short_id()}")
        name = safe_str(decode_code(mds.get("strategyType", {})) or "MissingData", 35)
        kg.add_node(mdsid, f"MissingData\n{name}", "MissingDataStrategy", "sadm",
                    properties=mds, tooltip=tooltip_html(mds))
        mds_ids[mdsid] = mdsid

        pop_linked = set()
        for apid in (mds.get("appliesToPopulationIds") or []):
            if apid in sadm_pop_ids:
                kg.add_edge(mdsid, apid, "appliesTo", "sadm")
                pop_linked.add(apid)
        for pname in (mds.get("appliesToPopulationNames") or []):
            for spop in sadm.get("analysisPopulations", []):
                if spop["id"] not in pop_linked and jaccard(pname, spop.get("name","")) >= 0.4:
                    if spop["id"] in sadm_pop_ids:
                        kg.add_edge(mdsid, spop["id"], "appliesTo", "sadm")
                        pop_linked.add(spop["id"])

        ep_linked = set()
        for epid in (mds.get("appliesToEndpointIds") or []):
            if epid in sadm_ep_ids:
                kg.add_edge(mdsid, epid, "appliesTo", "sadm")
                ep_linked.add(epid)
        for epname in (mds.get("appliesToEndpointNames") or []):
            for sep in sadm.get("endpoints", []):
                if sep["id"] not in ep_linked and jaccard(epname, sep.get("name","")) >= 0.35:
                    if sep["id"] in sadm_ep_ids:
                        kg.add_edge(mdsid, sep["id"], "appliesTo", "sadm")
                        break

        for estid in (mds.get("appliesToEstimandIds") or []):
            eid = est_resolver(estid)
            if eid and eid in sadm_est_ids:
                kg.add_edge(mdsid, eid, "appliesTo", "sadm")
        for estname in (mds.get("appliesToEstimandNames") or []):
            eid = resolve_saa_to_estimand(estname)
            if eid and eid in sadm_est_ids:
                kg.add_edge(mdsid, eid, "appliesTo", "sadm")

    # ---------- Statistical Hypotheses ----------
    hyp_ids = {}
    for hyp in sadm.get("statisticalHypotheses", []):
        hypid = hyp.get("id", f"hyp_{short_id()}")
        name = safe_str(
            hyp.get("nullHypothesisStatement") or hyp.get("name", "Hypothesis"), 35)
        kg.add_node(hypid, f"Hypothesis\n{name}", "StatisticalHypothesis", "sadm",
                    properties=hyp, tooltip=tooltip_html(hyp))
        hyp_ids[hypid] = hypid
        linked = False
        for estid in (hyp.get("appliesToEstimandIds") or []):
            if estid in sadm_est_ids:
                kg.add_edge(hypid, estid, "testedBy", "sadm")
                linked = True
        if not linked:
            for estname in (hyp.get("appliesToEstimandNames") or []):
                eid = resolve_saa_to_estimand(estname)
                if eid and eid in sadm_est_ids:
                    kg.add_edge(hypid, eid, "testedBy", "sadm")
                    linked = True
                    break
        if not linked:
            # fallback: connect to SAP doc for structural reachability
            kg.add_edge(doc_id, hypid, "includes", "sadm")

    # ---------- Sensitivity Analyses ----------
    sa_ids = {}
    for sa in sadm.get("sensitivityAnalyses", []):
        said = sa.get("id", f"sa_{short_id()}")
        name = safe_str(sa.get("name", "SensitivityAnalysis"), 35)
        kg.add_node(said, f"SensitivityAn.\n{name}", "SensitivityAnalysis", "sadm",
                    properties=sa, tooltip=tooltip_html(sa))
        sa_ids[said] = said
        for saaid in (sa.get("mirrorsSAAIds") or []):
            if saaid in saa_ids:
                kg.add_edge(said, saaid, "mirrors", "sadm")  # spec §3 Domain B
        if sa.get("mirrorsSAAId") and sa["mirrorsSAAId"] in saa_ids:
            kg.add_edge(said, sa["mirrorsSAAId"], "mirrors", "sadm")

    # ---------- Supplementary Analyses ----------
    for sup in sadm.get("supplementaryAnalyses", []):
        supid = sup.get("id", f"sup_{short_id()}")
        name = safe_str(sup.get("name", "SupplementaryAnalysis"), 35)
        kg.add_node(supid, f"Supplementary\n{name}", "SupplementaryAnalysis", "sadm",
                    properties=sup, tooltip=tooltip_html(sup))
        for est_id in (sup.get("appliesToEstimandIds") or []):
            eid = est_resolver(est_id)
            if eid and eid in sadm_est_ids:
                kg.add_edge(supid, eid, "supplementsAnalysisOf", "sadm")

    # ---------- Assumption Checks ----------
    for ac in sadm.get("assumptionChecks", []):
        acid = ac.get("id", f"ac_{short_id()}")
        name = safe_str(ac.get("name", "AssumptionCheck"), 35)
        kg.add_node(acid, f"AssumptionCheck\n{name}", "AssumptionCheck", "sadm",
                    properties=ac, tooltip=tooltip_html(ac))
        for saaid in (ac.get("appliesToSAAIds") or []):
            if saaid in saa_ids:
                kg.add_edge(acid, saaid, "validates", "sadm")

    # ---------- Sample Size Determination ----------
    ssd = sadm.get("sampleSizeDetermination")
    ssd_id = None
    if ssd:
        ssd_id = ssd.get("id", "ssd_001")
        n = ssd.get("estimatedTotalSample", "")
        kg.add_node(ssd_id, f"SampleSize\nn={n}", "SampleSizeDetermination", "sadm",
                    properties=ssd, tooltip=tooltip_html(ssd))
        for estid in (ssd.get("poweredForEstimandIds") or []):
            if estid in sadm_est_ids:
                kg.add_edge(ssd_id, estid, "poweredFor", "sadm")

    # ---------- Data Handling Convention ----------
    dhc = sadm.get("dataHandlingConvention")
    dhc_id = None
    if dhc:
        dhc_id = dhc.get("id", "dhc_001")
        kg.add_node(dhc_id, "DataHandling\nConvention", "DataHandlingConvention", "sadm",
                    properties=dhc, tooltip=tooltip_html(dhc))
        for estid in sadm_est_ids:
            kg.add_edge(dhc_id, estid, "governs", "sadm")

    # ---------- Safety Analysis Framework ----------
    saf = sadm.get("safetyAnalysisFramework")
    saf_id = None
    if saf:
        saf_id = saf.get("id", "saf_001")
        kg.add_node(saf_id, "Safety\nFramework", "SafetyAnalysisFramework", "sadm",
                    properties=saf, tooltip=tooltip_html(saf))
        for aed in saf.get("adverseEventDefinitions", []):
            aedid = aed.get("id", f"aed_{short_id()}")
            aed_name = safe_str(aed.get("name", "AEDef"), 35)
            kg.add_node(aedid, f"AEDef\n{aed_name}", "AdverseEventDefinition", "sadm",
                        properties=aed, tooltip=tooltip_html(aed))
            kg.add_edge(saf_id, aedid, "owns", "sadm")  # spec §3 Domain B

    # ---------- Analysis Software ----------
    for sw in sadm.get("analysisSoftware", []):
        swid = sw.get("id", f"sw_{short_id()}")
        name = safe_str(sw.get("name", "AnalysisSoftware"), 30)
        kg.add_node(swid, f"Software\n{name}", "AnalysisSoftware", "sadm",
                    properties=sw, tooltip=tooltip_html(sw))
        for saaid in saa_ids:
            kg.add_edge(swid, saaid, "implements", "sadm")

    # ---------- Protocol Deviation Handling ----------
    pdh = sadm.get("protocolDeviationHandling")
    if pdh:
        pdhid = pdh.get("id", "pdh_001")
        kg.add_node(pdhid, "Protocol\nDeviations", "ProtocolDeviationHandling", "sadm",
                    properties=pdh, tooltip=tooltip_html(pdh))
        for apid in sadm_pop_ids:
            kg.add_edge(pdhid, apid, "affects", "sadm")  # spec §3 Domain B

    # ---------- Clinical Significance Criteria ----------
    for csc in sadm.get("clinicalSignificanceCriteria", []):
        cscid = csc.get("id", f"csc_{short_id()}")
        param = decode_code(csc.get("parameter", {}))
        name = safe_str(csc.get("name") or param or "CSC", 35)
        kg.add_node(cscid, f"ClinSig\n{name}", "ClinicalSignificanceCriteria", "sadm",
                    properties={**csc, "parameter": param}, tooltip=tooltip_html(csc))
        epid = csc.get("thresholdsForEndpointId")
        if epid and epid in sadm_ep_ids:
            kg.add_edge(cscid, epid, "thresholdsFor", "sadm")
        else:
            ep_name = (csc.get("thresholdsForEndpointName") or "").lower()
            if ep_name:
                for sep in sadm.get("endpoints", []):
                    if jaccard(ep_name, sep.get("name", "")) >= 0.3 and sep["id"] in sadm_ep_ids:
                        kg.add_edge(cscid, sep["id"], "thresholdsFor", "sadm")
                        break
        if saf_id:
            kg.add_edge(saf_id, cscid, "includes", "sadm")

    # ---------- Multiplicity Adjustments ----------
    for ma in sadm.get("multiplicityAdjustments", []):
        maid = ma.get("id", f"ma_{short_id()}")
        name = safe_str(
            decode_code(ma.get("adjustmentMethod", {})) or ma.get("name", "Multiplicity"), 35)
        kg.add_node(maid, f"Multiplicity\n{name}", "MultiplicityAdjustment", "sadm",
                    properties=ma, tooltip=tooltip_html(ma))
        linked = False
        # MA chains: MA → Hypothesis → Estimand
        for hypname in (ma.get("appliesToHypothesisNames") or []):
            for hid, _ in hyp_ids.items():
                hyp_node = kg.nodes.get(hid, {})
                hyp_stmt = (hyp_node.get("properties", {}).get("nullHypothesisStatement") or "")
                if jaccard(hypname, hyp_stmt) >= 0.25:
                    kg.add_edge(maid, hid, "governs", "sadm")
                    linked = True
                    break
        if not linked:
            # fallback: connect to SAP doc
            kg.add_edge(doc_id, maid, "includes", "sadm")

    # ---------- Subgroup Analyses ----------
    for sg in sadm.get("subgroupAnalyses", []):
        sgid = sg.get("id", f"sg_{short_id()}")
        name = safe_str(
            sg.get("subgroupName") or sg.get("name", "Subgroup"), 35)
        kg.add_node(sgid, f"Subgroup\n{name}", "SubgroupAnalysis", "sadm",
                    properties=sg, tooltip=tooltip_html(sg))
        linked = False
        apid = sg.get("appliesToPopulationId")
        if apid and apid in sadm_pop_ids:
            kg.add_edge(sgid, apid, "restrictsTo", "sadm")
            linked = True
        if not linked:
            pop_name = (sg.get("appliesToPopulationName") or "").lower()
            if pop_name:
                for spop in sadm.get("analysisPopulations", []):
                    if spop["id"] in sadm_pop_ids and jaccard(pop_name, (spop.get("name") or "").lower()) >= 0.3:
                        kg.add_edge(sgid, spop["id"], "restrictsTo", "sadm")
                        linked = True
                        break
        if not linked:
            # fallback: connect to SAP doc
            kg.add_edge(doc_id, sgid, "includes", "sadm")

    # ---------- Interim Analysis Definitions ----------
    for iad in sadm.get("interimAnalysisDefinitions", []):
        iadid = iad.get("id", f"iad_{short_id()}")
        name = safe_str(iad.get("name", "InterimAnalysis"), 35)
        kg.add_node(iadid, f"Interim\n{name}", "InterimAnalysis", "sadm",
                    properties=iad, tooltip=tooltip_html(iad))

    # ---------- SAA → Endpoint (GAP-007, directlyAnalyzes) ----------
    sadm_est_to_ep = {}
    for est in sadm.get("estimands", []):
        estid = est.get("id")
        voi_id = est.get("variableOfInterestId")
        if estid and voi_id:
            sadm_est_to_ep[estid] = voi_id

    for saa in sadm.get("statisticalAnalysisApproaches", []):
        saaid = saa.get("id")
        if not saaid:
            continue
        resolved_est_ids = set(saa.get("appliesToEstimandIds") or [])
        for est_name in (saa.get("appliesToEstimandNames") or []):
            eid = resolve_saa_to_estimand(est_name)
            if eid:
                resolved_est_ids.add(eid)
        for eid in resolved_est_ids:
            ep_id = sadm_est_to_ep.get(eid)
            if ep_id and ep_id in sadm_ep_ids:
                kg.add_edge(saaid, ep_id, "directlyAnalyzes", "sadm")

    return {
        "doc_id": doc_id,
        "sadm_obj_ids": sadm_obj_ids,
        "sadm_ep_ids": sadm_ep_ids,
        "sadm_pop_ids": sadm_pop_ids,
        "sadm_est_ids": sadm_est_ids,
        "sadm_arm_ids": sadm_arm_ids,
        "sadm_epoch_ids": sadm_epoch_ids,
        "sadm_inv_ids": sadm_inv_ids,
        "saa_ids": saa_ids,
        "cr_ids": cr_ids,
        "mds_ids": mds_ids,
        "saf_id": saf_id,
        "ssd_id": ssd_id,
        "dhc_id": dhc_id,
        "strat_ids": strat_ids,
        "resolve_saa_to_estimand": resolve_saa_to_estimand,
    }


# ---------------------------------------------------------------------------
# Domain C — USDM → SADM bridge edges
# ---------------------------------------------------------------------------

def build_bridge_domain(kg, usdm, sadm, usdm_ids, sadm_ids, usdm_name_idx):
    resolve_saa_to_estimand = sadm_ids["resolve_saa_to_estimand"]

    # BTA → StudyDefinitionDocument (study-level context anchor)
    for bid in usdm_ids["bta_ids"]:
        if sadm_ids["doc_id"]:
            kg.add_edge(bid, sadm_ids["doc_id"], "contextualizes", "bridge",
                        bridge_type="study-level")

    # BTA → SADM Objectives that have no USDM counterpart (study-level anchor)
    # Required because Objective threshold is 0.5 — misaligned-text objectives get
    # no maps_to edge and would be orphaned without this fallback.
    for bid in usdm_ids["bta_ids"]:
        for sobj_id in sadm_ids["sadm_obj_ids"]:
            kg.add_edge(bid, sobj_id, "scopes", "bridge", bridge_type="study-level")

    # StudyIntervention USDM → SADM
    for uid in usdm_ids["inv_ids"]:
        usdm_inv = next((i for i in usdm["interventions"] if i.get("id") == uid), None)
        if not usdm_inv:
            continue
        usdm_name = (usdm_inv.get("name") or "").lower()
        for sid_inv in sadm_ids["sadm_inv_ids"]:
            sadm_inv = next((i for i in sadm.get("studyInterventions", []) if i.get("id") == sid_inv), None)
            if not sadm_inv:
                continue
            j = jaccard(usdm_name, (sadm_inv.get("name") or "").lower())
            bt = "1:1" if j >= 0.5 else "merged"
            kg.add_edge(uid, sid_inv, "maps_to", "bridge", bridge_type=bt)

    # StudyArm USDM → SADM
    for uarm_name, uarm_id in usdm_ids["arm_ids"].items():
        for sarm_id in sadm_ids["sadm_arm_ids"]:
            sadm_arm = next((a for a in sadm.get("studyArms", []) if a.get("id") == sarm_id), None)
            if not sadm_arm:
                continue
            j = jaccard(uarm_name, sadm_arm.get("name", ""))
            if j >= 0.3 or not uarm_name:
                kg.add_edge(uarm_id, sarm_id, "maps_to", "bridge", bridge_type="1:1")

    # StudyEpoch USDM → SADM
    for uepoch_name, uepoch_id in usdm_ids["epoch_ids"].items():
        for sepoch_id in sadm_ids["sadm_epoch_ids"]:
            sadm_epoch = next((e for e in sadm.get("studyEpochs", []) if e.get("id") == sepoch_id), None)
            if not sadm_epoch:
                continue
            j = jaccard(uepoch_name, sadm_epoch.get("name", ""))
            bt = "1:1" if j >= 0.4 else "merged"
            if j >= 0.25 or not uepoch_name:
                kg.add_edge(uepoch_id, sepoch_id, "maps_to", "bridge", bridge_type=bt)

    # Objective USDM → SADM
    # Threshold 0.5 — USDM and SADM use very different wording; only 1 true pair
    # (safety objective) scores 0.80. Primary/secondary objectives score ~0.0–0.12.
    for uobj_id in usdm_ids["obj_ids"]:
        uobj = next((o for o in usdm["objectives"] if o.get("id") == uobj_id), None)
        if not uobj:
            continue
        uobj_text = (uobj.get("text") or uobj.get("name") or "")
        for sobj_id in sadm_ids["sadm_obj_ids"]:
            sobj = next((o for o in sadm.get("objectives", []) if o.get("id") == sobj_id), None)
            if not sobj:
                continue
            sobj_text = (sobj.get("text") or sobj.get("name") or "")
            j = jaccard(uobj_text, sobj_text)
            if j >= 0.5:
                kg.add_edge(uobj_id, sobj_id, "maps_to", "bridge", bridge_type="1:1")

    # Endpoint USDM → SADM
    # USDM endpoint descriptions are long (~80 tokens); SADM endpoint names are short
    # (~3–6 tokens). Jaccard is diluted by the long USDM text. Use containment instead:
    # if the short SADM name tokens are ≥75% contained in the long USDM description,
    # it is a match. This correctly matches all 8 pairs (containment=1.0) and skips
    # SADM-only endpoints (their names contain tokens not in any USDM description).
    for uep in usdm["endpoints"]:
        uep_id = uep.get("id")
        uep_desc = (uep.get("description") or uep.get("name") or "")
        for sep in sadm.get("endpoints", []):
            sep_id = sep.get("id")
            if sep_id not in sadm_ids["sadm_ep_ids"]:
                continue
            sep_name = (sep.get("name") or sep.get("description") or "")
            c = containment(sep_name, uep_desc)
            if c >= 0.75:
                cr = sep.get("_crossReference", {}) or {}
                bt = cr.get("bridge_type") or ("1:1" if c >= 0.95 else "split")
                kg.add_edge(uep_id, sep_id, "maps_to", "bridge", bridge_type=bt)

    # AnalysisPopulation USDM → SADM
    # Name Jaccard alone is weak (max 0.25). Use two signals:
    #   1. Name containment ≥ 0.5 (USDM "Transplanted Population" → SADM "Transplanted Patients")
    #   2. populationType keyword match as tiebreaker
    for upop in usdm["populations"]:
        upop_id = upop.get("id")
        upop_name = (upop.get("name") or "")
        upop_type = decode_code(upop.get("populationType", {})).lower()
        for spop_id in sadm_ids["sadm_pop_ids"]:
            spop = next((p for p in sadm.get("analysisPopulations", []) if p.get("id") == spop_id), None)
            if not spop:
                continue
            spop_name = (spop.get("name") or "")
            spop_type = decode_code(spop.get("populationType", {})).lower()
            j_name = jaccard(upop_name, spop_name)
            c_name = containment(spop_name, upop_name)
            j_type = jaccard(upop_type, spop_type) if upop_type and spop_type else 0.0
            # Match if: name containment ≥ 0.5, OR name j ≥ 0.3, OR type match ≥ 0.5
            if c_name >= 0.5 or j_name >= 0.3 or j_type >= 0.5:
                kg.add_edge(upop_id, spop_id, "maps_to", "bridge", bridge_type="1:1")

    # Estimand USDM → SADM (precise deduplication)
    # Two-signal rule:
    #   Strong name match (j >= 0.65, stopwords stripped): direct 1:1
    #   Moderate name match (0.35–0.65) confirmed by ICE Jaccard >= 0.7: 1:1
    #   Below 0.35 or ICE doesn't confirm: skip — SADM-only estimands get no maps_to
    # Thresholds calibrated against this dataset: true pairs score ≥0.65 or ICE≥0.875;
    # false cross-matches score ≤0.5 name and ≤0.375 ICE.
    for uest in usdm["estimands"]:
        uest_id = uest.get("id")
        uest_name = (uest.get("name") or "")
        uest_ices = " ".join(ice.get("name", "") for ice in uest.get("intercurrentEvents", []))
        for sest in sadm.get("estimands", []):
            sest_id = sest.get("id")
            if sest_id not in sadm_ids["sadm_est_ids"]:
                continue
            sest_name = (sest.get("name") or "")
            j_name = jaccard_est(uest_name, sest_name)
            if j_name >= 0.65:
                bt = "1:1"
            elif j_name >= 0.35:
                sest_ices = " ".join(ice.get("name", "") for ice in sest.get("intercurrentEvents", []))
                j_ice = jaccard(uest_ices, sest_ices) if uest_ices and sest_ices else 0.0
                if j_ice >= 0.7:
                    bt = "1:1"
                else:
                    continue
            else:
                continue
            kg.add_edge(uest_id, sest_id, "maps_to", "bridge", bridge_type=bt)

    # Estimand (USDM) → SAA (drives — spec §3 Domain C)
    # Use uest_name only (not + ICE text) to avoid diluting Jaccard denominator.
    for uest in usdm["estimands"]:
        uest_id = uest.get("id")
        uest_name = (uest.get("name") or "").lower()
        for saa in sadm.get("statisticalAnalysisApproaches", []):
            saa_id = saa.get("id")
            linked = False
            for est_name in (saa.get("appliesToEstimandNames") or []):
                if jaccard(uest_name, est_name.lower()) >= 0.25:
                    kg.add_edge(uest_id, saa_id, "drives", "bridge", bridge_type="derived")
                    linked = True
                    break
            if not linked:
                for est_ref_id in (saa.get("appliesToEstimandIds") or []):
                    sest = next((e for e in sadm.get("estimands", []) if e.get("id") == est_ref_id), None)
                    if sest and jaccard(uest_name, (sest.get("name") or "").lower()) >= 0.25:
                        kg.add_edge(uest_id, saa_id, "drives", "bridge", bridge_type="derived")
                        break

    # Activity → SafetyAnalysisFramework (anchors — spec §3 Domain C)
    if sadm_ids["saf_id"]:
        for act_id in usdm_ids["act_nodes"]:
            act = next((a for a in usdm["activities"] if a.get("id") == act_id), None)
            if not act:
                continue
            ext = act.get("extensionAttributes", [])
            cdash = get_ext_attr(ext, "cdashDomain").upper()
            cat = get_ext_attr(ext, "category").upper()
            if cdash in ("AE", "CE") or "SAFETY" in cat:
                kg.add_edge(act_id, sadm_ids["saf_id"], "generates", "bridge",
                            bridge_type="inferred")

    # BTA → AnalysisSoftware (anchors — spec §3 Domain C)
    for sw in sadm.get("analysisSoftware", []):
        swid = sw.get("id", f"sw_{short_id()}")
        if swid in kg.nodes:
            for bid in usdm_ids["bta_ids"]:
                kg.add_edge(bid, swid, "anchors", "bridge", bridge_type="study-level")

    # Epoch → DataHandlingConvention (structural wiring)
    dhc_id = sadm_ids.get("dhc_id")
    if dhc_id and dhc_id in kg.nodes:
        for uepoch_id in usdm_ids["epoch_ids"].values():
            kg.add_edge(uepoch_id, dhc_id, "definesWindowsFor", "bridge", bridge_type="derived")

    # USDM Estimand → SampleSizeDetermination (primary only)
    ssd_id = sadm_ids.get("ssd_id")
    if ssd_id and ssd_id in kg.nodes:
        for uest in usdm["estimands"]:
            kg.add_edge(uest["id"], ssd_id, "powersDetermination", "bridge", bridge_type="derived")
            break

    # USDM Estimand → MissingDataStrategy (requiresHandling)
    for mds in sadm.get("missingDataStrategies", []):
        mdsid = mds.get("id")
        if mdsid and mdsid in kg.nodes:
            for uest in usdm["estimands"]:
                kg.add_edge(uest["id"], mdsid, "requiresHandling", "bridge", bridge_type="derived")

    # USDM Estimand → SensitivityAnalysis (requiresRobustnessTest, primary only)
    for sa in sadm.get("sensitivityAnalyses", []):
        said = sa.get("id")
        if said and said in kg.nodes:
            for uest in usdm["estimands"]:
                kg.add_edge(uest["id"], said, "requiresRobustnessTest", "bridge", bridge_type="derived")
                break

    # USDM Population → PopulationDefinition (spawns)
    for pd in sadm.get("populationDefinitions", []):
        pdid = pd.get("id")
        if not pdid or pdid not in kg.nodes:
            continue
        pd_name = (pd.get("name") or "").lower()
        best_j, best_upop = 0.0, None
        for upop in usdm["populations"]:
            j = jaccard(pd_name, (upop.get("name") or "").lower())
            if j > best_j:
                best_j, best_upop = j, upop
        if not best_upop and usdm["populations"]:
            best_upop = usdm["populations"][0]
        if best_upop:
            kg.add_edge(best_upop["id"], pdid, "spawns", "bridge", bridge_type="derived")

    # EligibilityCriterion → SADM Population (populatesCriteria)
    for elig_id in usdm_ids.get("elig_ids", {}):
        for spop_id in sadm_ids["sadm_pop_ids"]:
            kg.add_edge(elig_id, spop_id, "populatesCriteria", "bridge", bridge_type="derived")

    # EligibilityCriterion → ProtocolDeviationHandling (informs)
    pdh = sadm.get("protocolDeviationHandling")
    if pdh:
        pdhid = pdh.get("id")
        if pdhid and pdhid in kg.nodes:
            for eid in list(usdm_ids.get("elig_ids", {}).keys())[:1]:
                kg.add_edge(eid, pdhid, "informs", "bridge", bridge_type="derived")
            if not usdm_ids.get("elig_ids"):
                for upop in usdm["populations"]:
                    kg.add_edge(upop["id"], pdhid, "informs", "bridge", bridge_type="derived")
                    break

    # USDM Estimand → AssumptionCheck (requiresCheck)
    for ac in sadm.get("assumptionChecks", []):
        acid = ac.get("id")
        if not acid or acid not in kg.nodes:
            continue
        for uest in usdm["estimands"]:
            kg.add_edge(uest["id"], acid, "requiresCheck", "bridge", bridge_type="derived")
            break

    # USDM Estimand → SupplementaryAnalysis (supplementedBy)
    for sup in sadm.get("supplementaryAnalyses", []):
        supid = sup.get("id")
        if not supid or supid not in kg.nodes:
            continue
        for uest in usdm["estimands"]:
            kg.add_edge(uest["id"], supid, "supplementedBy", "bridge", bridge_type="derived")
            break

    # USDM Estimand → CensoringRule (requires — TTE endpoints)
    # Path: USDM est → best-matching SADM est → CR set
    _cr_est_resolver = build_sadm_id_resolver(sadm.get("estimands", []))
    sadm_est_to_cr = {}
    for cr in sadm.get("censoringRules", []):
        crid = cr.get("id")
        if not crid:
            continue
        for ref in (cr.get("appliesToEstimandIds") or []):
            resolved = _cr_est_resolver(ref)
            if resolved:
                sadm_est_to_cr.setdefault(resolved, []).append(crid)

    for uest in usdm["estimands"]:
        uest_id = uest.get("id")
        uest_name = (uest.get("name") or "").lower()
        ice_text = " ".join(ice.get("name", "") for ice in uest.get("intercurrentEvents", []))
        uest_combined = uest_name + " " + ice_text
        best_sest_id, best_j = None, 0.0
        for sest in sadm.get("estimands", []):
            j = jaccard(uest_combined, (sest.get("name") or "").lower())
            if j > best_j:
                best_j, best_sest_id = j, sest.get("id")
        if best_sest_id and best_j >= 0.15 and best_sest_id in sadm_est_to_cr:
            for crid in sadm_est_to_cr[best_sest_id]:
                if crid in kg.nodes:
                    kg.add_edge(uest_id, crid, "requires", "bridge", bridge_type="derived")

    # ICE USDM → SADM (maps_to bridge — scoped to matched estimand pairs)
    # For each USDM estimand that has a maps_to SADM estimand, match their ICEs by
    # name Jaccard ≥ 0.5. Scoping prevents cross-estimand false matches.
    # Build SADM estimand → [(compound_node_id, ice_dict)] lookup using the same
    # compound-ID scheme as build_sadm_domain: f"{estid}_ice_{idx}"
    sadm_est_ice_map = {}
    for sest in sadm.get("estimands", []):
        seid = sest.get("id")
        if not seid:
            continue
        sadm_est_ice_map[seid] = [
            (f"{seid}_ice_{i}", ice)
            for i, ice in enumerate(sest.get("intercurrentEvents", []))
        ]

    # Collect estimand pairs from existing maps_to edges
    est_pairs = [
        (e["from"], e["to"]) for e in kg.edges
        if e["label"] == "maps_to" and e["domain"] == "bridge"
        and kg.nodes[e["from"]]["group"] == "Estimand"
        and kg.nodes[e["to"]]["group"] == "Estimand"
    ]
    # Deduplicate ICE pairs across estimand pairs — same USDM ICE may match through
    # multiple estimand pairs (e.g. Platelet matches both est_002 and est_003)
    ice_matched = set()  # (uice_id, sice_node_id) already added
    for uest_id, sest_id in est_pairs:
        uest = next((e for e in usdm["estimands"] if e.get("id") == uest_id), None)
        if not uest:
            continue
        for uice in uest.get("intercurrentEvents", []):
            uice_id = uice.get("id")
            if not uice_id or uice_id not in kg.nodes:
                continue
            uice_name = (uice.get("name") or "")
            best_node_id, best_j = None, 0.0
            for sice_node_id, sice in sadm_est_ice_map.get(sest_id, []):
                j = jaccard(uice_name, (sice.get("name") or ""))
                if j > best_j:
                    best_j, best_node_id = j, sice_node_id
            if best_node_id and best_j >= 0.5 and best_node_id in kg.nodes:
                pair_key = (uice_id, best_node_id)
                if pair_key in ice_matched:
                    continue
                ice_matched.add(pair_key)
                bt = "1:1" if best_j >= 0.8 else "split"
                kg.add_edge(uice_id, best_node_id, "maps_to", "bridge", bridge_type=bt)

    # Fallback: CensoringRules with no requires edge → closest USDM estimand
    linked_crs = {e["to"] for e in kg.edges if e["label"] == "requires" and e["domain"] == "bridge"}
    uest_list = [(u.get("id"), (u.get("name") or "").lower()) for u in usdm["estimands"]]
    for cr in sadm.get("censoringRules", []):
        crid = cr.get("id")
        if not crid or crid in linked_crs or crid not in kg.nodes:
            continue
        cr_name = (cr.get("name") or cr.get("id") or "").lower()
        best_uid = max(uest_list, key=lambda x: jaccard(cr_name, x[1]), default=(None, ""))[0]
        if not best_uid and uest_list:
            best_uid = uest_list[0][0]
        if best_uid:
            kg.add_edge(best_uid, crid, "requires", "bridge", bridge_type="reconstructed")


# ---------------------------------------------------------------------------
# ID prefixing — prevents entity ID collisions across SADMs
# ---------------------------------------------------------------------------

_ENTITY_KEYS = [
    "estimands", "statisticalAnalysisApproaches", "analysisPopulations",
    "endpoints", "objectives", "censoringRules", "missingDataStrategies",
    "sensitivityAnalyses", "stratificationFactors", "supplementaryAnalyses",
    "assumptionChecks", "statisticalHypotheses", "multiplicityAdjustments",
    "subgroupAnalyses", "interimAnalysisDefinitions", "analysisSoftware",
    "populationDefinitions", "studyArms", "studyEpochs", "studyInterventions",
]

_SCALAR_REF_FIELDS = [
    "variableOfInterestId", "analysisPopulationId", "appliesToPopulationId",
    "appliesToSAAId", "mirrorsSAAId", "thresholdsForEndpointId",
    "objectiveId", "formalizesPopulationId",
]

_LIST_REF_FIELDS = [
    "appliesToEstimandIds", "appliesToSAAIds", "appliesToPopulationIds",
    "appliesToEndpointIds", "mirrorsSAAIds", "poweredForEstimandIds",
    "formalizesPopulationIds", "objectiveIds", "endpointIds",
]


def _prefix_sadm(sadm: dict, prefix: str) -> dict:
    """Return a deep copy of sadm with all entity IDs and cross-references prefixed."""
    import copy
    sadm = copy.deepcopy(sadm)

    # Collect all entity IDs that exist so we only prefix known refs
    known_ids = set()
    for key in _ENTITY_KEYS:
        for item in sadm.get(key, []):
            if isinstance(item, dict) and item.get("id"):
                known_ids.add(item["id"])
    # Also singleton objects
    for singleton in ["sampleSizeDetermination", "dataHandlingConvention",
                      "safetyAnalysisFramework", "protocolDeviationHandling", "sapDocument"]:
        obj = sadm.get(singleton)
        if isinstance(obj, dict) and obj.get("id"):
            known_ids.add(obj["id"])

    def pfx(id_val):
        if id_val and id_val in known_ids:
            return f"{prefix}_{id_val}"
        return id_val

    def rewrite_item(item):
        if not isinstance(item, dict):
            return
        if item.get("id") in known_ids:
            item["id"] = f"{prefix}_{item['id']}"
        for field in _SCALAR_REF_FIELDS:
            if item.get(field):
                item[field] = pfx(item[field])
        for field in _LIST_REF_FIELDS:
            if item.get(field):
                item[field] = [pfx(r) for r in item[field]]
        # Nested intercurrentEvents inside estimands
        for ice in item.get("intercurrentEvents", []):
            if isinstance(ice, dict) and ice.get("id") in known_ids:
                ice["id"] = f"{prefix}_{ice['id']}"
        # Nested adverseEventDefinitions inside safetyAnalysisFramework
        for aed in item.get("adverseEventDefinitions", []):
            if isinstance(aed, dict) and aed.get("id") in known_ids:
                aed["id"] = f"{prefix}_{aed['id']}"

    for key in _ENTITY_KEYS:
        for item in sadm.get(key, []):
            rewrite_item(item)

    for singleton in ["sampleSizeDetermination", "dataHandlingConvention",
                      "safetyAnalysisFramework", "protocolDeviationHandling", "sapDocument"]:
        obj = sadm.get(singleton)
        if isinstance(obj, dict):
            rewrite_item(obj)

    return sadm


# ---------------------------------------------------------------------------
# Main build functions
# ---------------------------------------------------------------------------

def build_kg(usdm_path: str, sadm_path: str, study_id: str = "STUDY_001") -> dict:
    """Build KG from one USDM + one SADM (backward-compatible single-SAP entry point)."""
    with open(usdm_path) as f:
        usdm_data = json.load(f)
    with open(sadm_path) as f:
        sadm_data = json.load(f)

    usdm = extract_usdm(usdm_data)
    usdm_name_idx = build_usdm_name_index(usdm)

    kg = KGBuilder(study_id)

    activity_ep_links = infer_activity_endpoint_links(usdm["activities"], usdm["endpoints"])

    usdm_ids = build_usdm_domain(kg, usdm, activity_ep_links)
    sadm_ids = build_sadm_domain(kg, sadm_data, usdm_name_idx, usdm_ids)
    build_bridge_domain(kg, usdm, sadm_data, usdm_ids, sadm_ids, usdm_name_idx)

    result = kg.to_dict()
    result["meta"] = {
        "study_id": study_id,
        "usdm_file": str(usdm_path),
        "sadm_file": str(sadm_path),
        "node_count": len(result["nodes"]),
        "edge_count": len(result["edges"]),
        "activity_endpoint_links": len(activity_ep_links),
    }
    return result


def build_kg_multi(usdm_path: str, sadm_paths: list, study_id: str = "STUDY_001") -> dict:
    """Build KG from one USDM + multiple SADMs.

    Each SADM's entity IDs are prefixed with its SAP tag (e.g. SAP_001_est_001)
    to prevent collisions. The USDM domain is built once; bridge edges are built
    for each SADM independently.
    """
    with open(usdm_path) as f:
        usdm_data = json.load(f)

    usdm = extract_usdm(usdm_data)
    usdm_name_idx = build_usdm_name_index(usdm)
    activity_ep_links = infer_activity_endpoint_links(usdm["activities"], usdm["endpoints"])

    kg = KGBuilder(study_id)

    # Build USDM domain once (shared across all SAPs)
    usdm_ids = build_usdm_domain(kg, usdm, activity_ep_links)

    sadm_file_metas = []
    for sadm_path in sadm_paths:
        # Derive SAP tag from filename: SAP_001_sadm.json → SAP_001
        sap_tag = Path(sadm_path).stem.split("_sadm")[0]  # e.g. "SAP_001"

        with open(sadm_path) as f:
            raw_sadm = json.load(f)

        sadm_data = _prefix_sadm(raw_sadm, sap_tag)

        kg.set_sap(sap_tag)
        sadm_ids = build_sadm_domain(kg, sadm_data, usdm_name_idx, usdm_ids)
        build_bridge_domain(kg, usdm, sadm_data, usdm_ids, sadm_ids, usdm_name_idx)
        sadm_file_metas.append(str(sadm_path))

    kg.set_sap(None)

    result = kg.to_dict()
    result["meta"] = {
        "study_id": study_id,
        "usdm_file": str(usdm_path),
        "sadm_files": sadm_file_metas,
        "node_count": len(result["nodes"]),
        "edge_count": len(result["edges"]),
        "activity_endpoint_links": len(activity_ep_links),
    }
    return result


if __name__ == "__main__":
    import sys
    base = Path(__file__).parent.parent
    usdm_path = base / "Data" / "PROT_001_usdm_4.0_combined.json"
    sadm_paths = [
        base / "Data" / "SAP_001_sadm.json",
        base / "Data" / "SAP_002_sadm.json",
        base / "Data" / "SAP_003_sadm.json",
    ]
    out_path = base / "pipeline" / "kg_data.json"

    print("Building multi-SAP KG...")
    kg = build_kg_multi(str(usdm_path), [str(p) for p in sadm_paths])
    with open(out_path, "w") as f:
        json.dump(kg, f, indent=2)
    print(f"Done. Nodes: {kg['meta']['node_count']}  Edges: {kg['meta']['edge_count']}")
    print(f"Output: {out_path}")
