"""Phase 3 dev/held-out split (PDF p.13): 10 development rows by seeded draw, stratified by first-pass confidence.

Seed and allocation rule are fixed here before any pipeline output exists:
  seed = 5620; proportional allocation by first-pass `confidence`, largest-remainder rounding to 10 rows.
Input: the read-only corpus file. Output: config/dev_heldout_split.json.
"""
import json, random, sys, zipfile, re
from pathlib import Path
from xml.etree import ElementTree as ET

SEED = 5620
N_DEV = 10
ROOT = Path(__file__).resolve().parents[1]
CORPUS = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "Final_Project_export" / "AI_deployment_corpus_test.xlsx"
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def read_xlsx_rows(path):
    """Minimal stdlib xlsx reader (first sheet)."""
    z = zipfile.ZipFile(path)
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
            shared.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))
    sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    rows = []
    for r in sheet.iter("{%s}row" % NS["m"]):
        vals = {}
        for c in r.findall("m:c", NS):
            col = re.match(r"[A-Z]+", c.get("r")).group(0)
            v = c.find("m:v", NS)
            if v is None:
                is_ = c.find("m:is", NS)
                val = "".join(t.text or "" for t in is_.iter("{%s}t" % NS["m"])) if is_ is not None else None
            else:
                val = shared[int(v.text)] if c.get("t") == "s" else v.text
            vals[col] = val
        rows.append(vals)
    header = rows[0]
    cols = sorted(header, key=lambda s: (len(s), s))
    return [{header[c]: r.get(c) for c in cols} for r in rows[1:]]


def main():
    rows = [r for r in read_xlsx_rows(CORPUS) if r.get("country") == "USA"]
    assert len(rows) == 29, len(rows)
    strata = {}
    for r in rows:
        strata.setdefault(r["confidence"], []).append(r["paper_id"])
    quotas = {k: N_DEV * len(v) / len(rows) for k, v in strata.items()}
    alloc = {k: int(q) for k, q in quotas.items()}
    for k in sorted(quotas, key=lambda k: quotas[k] - alloc[k], reverse=True)[: N_DEV - sum(alloc.values())]:
        alloc[k] += 1
    rng = random.Random(SEED)
    dev = []
    for k in sorted(strata):
        dev += rng.sample(sorted(strata[k]), alloc[k])
    dev = sorted(dev)
    held = sorted(r["paper_id"] for r in rows if r["paper_id"] not in dev)
    out = {"seed": SEED, "rule": "proportional by first-pass confidence, largest remainder",
           "strata_sizes": {k: len(v) for k, v in strata.items()}, "allocation": alloc,
           "dev": dev, "held_out": held}
    (ROOT / "config" / "dev_heldout_split.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
