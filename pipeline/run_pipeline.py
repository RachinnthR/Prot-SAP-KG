"""
run_pipeline.py — entry point for USDM–SADM KG build
Usage:
    python pipeline/run_pipeline.py
Outputs:
    pipeline/kg_data.json        raw KG data
    pipeline/kg_viewer_bundle.html   standalone HTML with data inlined
"""

import json
import sys
from pathlib import Path

BASE = Path(__file__).parent.parent
PIPELINE = Path(__file__).parent

USDM_PATH  = BASE / "Data" / "PROT_001_usdm_4.0_combined.json"
SADM_PATHS = [
    BASE / "Data" / "SAP_001_sadm.json",
    BASE / "Data" / "SAP_002_sadm.json",
    BASE / "Data" / "SAP_003_sadm.json",
]
KG_OUT    = PIPELINE / "kg_data.json"
HTML_TMPL = PIPELINE / "kg_viewer.html"
HTML_OUT  = PIPELINE / "kg_viewer_bundle.html"


def build_and_save():
    sys.path.insert(0, str(PIPELINE))
    from kg_builder import build_kg_multi

    print(f"Reading USDM:  {USDM_PATH.relative_to(BASE)}")
    for p in SADM_PATHS:
        print(f"Reading SADM:  {p.relative_to(BASE)}")

    if not USDM_PATH.exists():
        sys.exit(f"ERROR: USDM file not found: {USDM_PATH}")
    for p in SADM_PATHS:
        if not p.exists():
            sys.exit(f"ERROR: SADM file not found: {p}")

    kg = build_kg_multi(str(USDM_PATH), [str(p) for p in SADM_PATHS], study_id="PROT_001")
    meta = kg["meta"]

    print(f"\nKG built:")
    print(f"  Nodes : {meta['node_count']}")
    print(f"  Edges : {meta['edge_count']}")
    print(f"  Activity→Endpoint inferred: {meta['activity_endpoint_links']}")

    # Save raw JSON
    with open(KG_OUT, "w") as f:
        json.dump(kg, f, indent=2)
    print(f"\nSaved: {KG_OUT.relative_to(BASE)}")

    # Build bundled HTML (data inlined so it works without a server)
    tmpl = HTML_TMPL.read_text()
    kg_js = json.dumps(kg, separators=(",", ":"))
    bundled = tmpl.replace(
        "// KG_DATA_PLACEHOLDER",
        f"const KG_DATA = {kg_js};"
    )
    HTML_OUT.write_text(bundled)
    print(f"Saved: {HTML_OUT.relative_to(BASE)}")
    print(f"\nOpen in browser:")
    print(f"  file://{HTML_OUT.resolve()}")
    return kg


if __name__ == "__main__":
    build_and_save()
