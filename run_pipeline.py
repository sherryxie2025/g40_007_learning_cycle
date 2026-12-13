"""29-row learning-cycle pipeline: retrieve -> LLM extract -> source precedence -> 3 tables -> indicator queries.

  python3 run_pipeline.py --rows dev --label dev_iter1        # tune on the 10 dev rows only
  python3 run_pipeline.py --rows all --label locked_run1       # after the lock tag; repeat for run2, run3
Outputs: outputs/runs/<label>/ (event_log.sqlite, events.csv, indicators.csv, extractions/*.json, run_meta.json).
"""
import argparse
import csv
import json
import sqlite3
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from pipeline import retrieve
from pipeline.extract import extract, to_rows
from src.indicators import run_all

ROOT = Path(__file__).resolve().parent
CFG = json.loads((ROOT / "config" / "pipeline.json").read_text())
SPLIT = json.loads((ROOT / "config" / "dev_heldout_split.json").read_text())
PAPERS = {p["paper_id"]: p for p in json.loads((ROOT / "config" / "papers.json").read_text())}
BUNDLES = ROOT / "data" / "bundles"


def get_bundle(pid, refresh=False):
    f = BUNDLES / f"{pid}.json"
    if f.exists() and not refresh:
        return json.loads(f.read_text())
    BUNDLES.mkdir(parents=True, exist_ok=True)
    b = retrieve.build_bundle(PAPERS[pid], CFG)
    f.write_text(json.dumps(b, indent=2, ensure_ascii=False))
    return b


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", choices=["dev", "held_out", "all"], required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--retrieve-only", action="store_true")
    ap.add_argument("--refresh", action="store_true", help="re-download sources")
    a = ap.parse_args()
    ids = SPLIT["dev"] if a.rows == "dev" else SPLIT["held_out"] if a.rows == "held_out" else sorted(PAPERS)
    with ThreadPoolExecutor(3) as ex:
        bundles = dict(zip(ids, ex.map(lambda p: get_bundle(p, a.refresh), ids)))
    print(f"bundles ready: {len(bundles)}")
    if a.retrieve_only:
        return
    out = ROOT / "outputs" / "runs" / a.label
    (out / "extractions").mkdir(parents=True, exist_ok=True)

    def work(pid):
        x, usage = extract(bundles[pid], CFG, a.label)
        (out / "extractions" / f"{pid}.json").write_text(json.dumps({"extraction": x, "usage": usage}, indent=2, ensure_ascii=False))
        return pid, x
    with ThreadPoolExecutor(CFG["workers"]) as ex:
        results = dict(ex.map(work, ids))

    db = out / "event_log.sqlite"
    db.unlink(missing_ok=True)
    con = sqlite3.connect(db)
    con.executescript((ROOT / "schema" / "learning_cycle_schema.sql").read_text())
    allev = []
    for pid in ids:
        objs, evs, links = to_rows(pid, bundles[pid], results[pid])
        for table, rows in (("object", objs), ("event", evs), ("event_object", links)):
            for r in rows:
                con.execute(f"INSERT INTO {table} ({','.join(r)}) VALUES ({','.join('?' * len(r))})", list(r.values()))
        allev += evs
    con.commit()
    ind = run_all(con)
    with (out / "events.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(allev[0]))
        w.writeheader()
        w.writerows(allev)
    with (out / "indicators.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["cycle_id", "indicator", "value", "note"])
        for name, rows in ind.items():
            if name == "OBS":
                continue
            for r in rows:
                w.writerow([r["cycle_id"], name, r.get("value"), r.get("note")])
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.strip())
    (out / "run_meta.json").write_text(json.dumps({
        "label": a.label, "rows": a.rows, "n": len(ids), "utc": datetime.now(timezone.utc).isoformat(),
        "git_commit": commit, "working_tree_dirty": dirty, "config": CFG}, indent=2))
    print(f"done: {out}")


if __name__ == "__main__":
    main()
