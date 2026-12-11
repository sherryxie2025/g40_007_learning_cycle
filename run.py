"""Reproduce the G40_007 learning cycle end to end.

    python3 run.py            # from the snapshot in data/raw (offline, deterministic)
    python3 run.py --fetch    # re-download the public records first (src/fetch.py)

Outputs are written to outputs/. Standard library only (Python >= 3.9).
"""
import csv
import sys
from pathlib import Path

from src import fetch
from src.build_log import build, export_tables
from src.compare import compare, write_csv
from src.extract import extract_all, load_config
from src.indicators import run_all
from src.report import write_summary

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "outputs"


def _write(rows, path):
    if not rows:
        return
    cols = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def main(argv):
    cfg = load_config()
    if "--fetch" in argv:
        fetch.fetch_all(cfg)
    problems = fetch.verify_manifest()
    if problems:
        print("WARNING raw files differ from data/raw/MANIFEST.csv:", *problems, sep="\n  ")
    OUT.mkdir(exist_ok=True)
    ex = extract_all(cfg)
    con = build(ex, OUT / "event_log.sqlite")
    export_tables(con, OUT / "event_log")
    results = run_all(con)
    _write([r for k in ("T1", "T2", "T3", "T4") for r in results[k]], OUT / "indicators_intervals.csv")
    _write([r for k in ("C1", "R1", "S1") for r in results[k]], OUT / "indicators_categorical.csv")
    _write(results["OBS"], OUT / "observability.csv")
    _write(ex.search_log, OUT / "search_log.csv")
    rows = compare(con, results, cfg["case_id"])
    write_csv(rows, OUT / "comparison.csv")
    write_summary(cfg, results, rows, OUT / "summary.md")
    print(f"done: {len(ex.events)} event candidates, {len(ex.objects)} objects -> {OUT}")
    for k in ("T1", "T2", "T3", "T4"):
        r = results[k][0]
        print(f"  {k}: {r['value']}  precision [{r['precision_lo']}, {r['precision_hi']}]"
              f"  envelope [{r['envelope_lo']}, {r['envelope_hi']}]  {r['note']}")
    for k in ("C1", "R1", "S1"):
        print(f"  {k}: {results[k][0]['value']}")


if __name__ == "__main__":
    main(sys.argv[1:])
