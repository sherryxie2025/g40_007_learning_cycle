"""Phase 4 metrics (PDF p.15): pipeline vs adjudicated reference, and run-to-run agreement.

  python3 -m pipeline.compare --runs outputs/runs/dev_iter1 --ref data/reference/dev_reference.csv \
         --ref-ind data/reference/dev_derived_indicators.csv --out outputs/compare/dev_iter1

Thresholds (fixed 2026-12-12, docs/amendments.md): recall >= 0.85; T1-T4 within 30 d in >= 80% of cycles;
run-to-run agreement >= inter-coder agreement (kappa 0.70 on status; 87.2% of dates within 30 d).
"""
import argparse
import csv
import itertools
import json
import re
import sqlite3
from collections import Counter
from pathlib import Path

from src.dates import parse_date

STEPS = {"obs_develop_validate": "develop_validate", "obs_approve": "review", "obs_deploy_or_start": "deploy_start",
         "obs_evaluation_end": "evaluation_end", "obs_publish": "disseminate", "obs_post_evaluation": "reassess"}
INTERVALS = {"T1": "T1", "T2": "T2", "T3": "T3", "T4": "T4_submitted"}
HUMAN = {"kappa_status": 0.70, "dates_within_30d": 0.872}


def status_of(v):
    v = (v or "").strip()
    if v in ("u", "-", "–"):
        return "-" if v == "–" else v
    return "D" if parse_date(v) else ("-" if not v else "u")


def mid(v):
    d = parse_date(v) if v else None
    return d.point if d else None


def cohen(pairs):
    pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
    n = len(pairs)
    if not n:
        return None
    po = sum(a == b for a, b in pairs) / n
    ca, cb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / n / n
    return None if pe == 1 else round((po - pe) / (1 - pe), 3)


def fleiss(rows):
    """rows: list of lists of category labels (same number of raters per row)."""
    rows = [r for r in rows if all(x is not None for x in r)]
    if not rows:
        return None
    m = len(rows[0])
    cats = sorted({x for r in rows for x in r})
    P = [(sum(c * c for c in Counter(r).values()) - m) / (m * (m - 1)) for r in rows]
    pbar = sum(P) / len(P)
    pj = [sum(Counter(r)[c] for r in rows) / (len(rows) * m) for c in cats]
    pe = sum(p * p for p in pj)
    return None if pe == 1 else round((pbar - pe) / (1 - pe), 3)


def load_run(run):
    con = sqlite3.connect(Path(run) / "event_log.sqlite")
    ev = {}
    for cid, et, st, dp in con.execute(
            "SELECT cycle_id, event_type, status, date_point FROM event WHERE candidate_rank = 1"):
        ev[(cid, et)] = (st, dp)
    ind = {}
    with open(Path(run) / "indicators.csv") as f:
        for r in csv.DictReader(f):
            ind[(r["cycle_id"], r["indicator"])] = r["value"]
    return ev, ind


def load_ref(ref, ref_ind):
    rv = {(r["paper_id"], r["step"]): r["adjudicated_value"] for r in csv.DictReader(open(ref, encoding="utf-8"))}
    ri = {}
    for r in csv.DictReader(open(ref_ind, encoding="utf-8")):
        for k, col in INTERVALS.items():
            v = r.get(col)
            ri[(r["paper_id"], k)] = int(float(v)) if v not in (None, "", "None") and re.fullmatch(r"-?\d+(\.\d+)?", str(v)) else None
    return rv, ri


def vs_reference(run, rv, ri):
    ev, ind = load_run(run)
    pids = sorted({p for p, _ in rv})
    rows, pairs, recall_n, recall_hit, dates_n, dates_ok, direction = [], [], 0, 0, 0, 0, Counter()
    per_type = {}
    for pid in pids:
        for step, et in STEPS.items():
            rvv = rv.get((pid, step))
            rs = status_of(rvv)
            ps, pdp = ev.get((pid, et), ("-", None))
            pairs.append((rs, ps))
            t = per_type.setdefault(et, Counter())
            if rs in ("D", "u"):
                recall_n += 1
                t["ref_observable"] += 1
                if ps in ("D", "u"):
                    recall_hit += 1
                    t["found"] += 1
            if rs == "-" and ps in ("D", "u"):
                direction["pipeline found, reference '-'"] += 1
            if rs in ("D", "u") and ps == "-":
                direction["reference found, pipeline '-'"] += 1
            if rs == "D" and ps == "u":
                direction["reference dated, pipeline undated"] += 1
            if rs == "u" and ps == "D":
                direction["pipeline dated, reference undated"] += 1
            diff = None
            if rs == "D" and ps == "D" and pdp:
                a, b = mid(rvv), mid(pdp)
                diff = (b - a).days
                dates_n += 1
                dates_ok += abs(diff) <= 30
            rows.append([pid, step, rvv, ps, pdp, diff])
        for k in ("C1", "S1"):
            rows.append([pid, k + ("_loop_closed" if k == "C1" else "_sustained"), rv.get((pid, k + ("_loop_closed" if k == "C1" else "_sustained"))), ind.get((pid, k)), None, None])
    iv = {}
    for k in INTERVALS:
        n_ref = ok = both = 0
        for pid in pids:
            r = ri.get((pid, k))
            p = ind.get((pid, k))
            p = int(float(p)) if p not in (None, "", "None") else None
            if r is not None:
                n_ref += 1
                if p is not None:
                    both += 1
                    ok += abs(p - r) <= 30
            rows.append([pid, k, r, None, p, None if (r is None or p is None) else p - r])
        iv[k] = {"reference_computable": n_ref, "pipeline_computable_too": both, "within_30d": ok}
    tot_ref = sum(v["reference_computable"] for v in iv.values())
    tot_ok = sum(v["within_30d"] for v in iv.values())
    c1s1 = [(rv.get((p, s)), ind.get((p, k))) for p in pids for k, s in (("C1", "C1_loop_closed"), ("S1", "S1_sustained"))]
    return rows, {
        "event_recall": round(recall_hit / recall_n, 3) if recall_n else None, "recall_n": recall_n,
        "recall_by_event_type": {k: f"{v['found']}/{v['ref_observable']}" for k, v in per_type.items()},
        "status_agreement": round(sum(a == b for a, b in pairs) / len(pairs), 3), "status_kappa": cohen(pairs),
        "dates_both_D": dates_n, "dates_within_30d": round(dates_ok / dates_n, 3) if dates_n else None,
        "intervals": iv, "interval_cycles_within_30d": f"{tot_ok}/{tot_ref}",
        "interval_share_within_30d": round(tot_ok / tot_ref, 3) if tot_ref else None,
        "C1_S1_agreement": f"{sum(a == b for a, b in c1s1)}/{len(c1s1)}",
        "direction_of_disagreement": dict(direction)}


def run_to_run(runs):
    loaded = [load_run(r) for r in runs]
    keys = sorted(set().union(*[set(e) for e, _ in loaded]))
    keys = [k for k in keys if k[1] in STEPS.values()]
    stat_rows = [[e.get(k, ("-", None))[0] for e, _ in loaded] for k in keys]
    date_pairs = ok = 0
    for k in keys:
        ds = [e.get(k, ("-", None)) for e, _ in loaded]
        for (s1, d1), (s2, d2) in itertools.combinations(ds, 2):
            if s1 == "D" and s2 == "D" and d1 and d2:
                date_pairs += 1
                ok += abs((mid(d1) - mid(d2)).days) <= 30
    ivk = sorted({(c, i) for _, ind in loaded for (c, i) in ind if i in INTERVALS})
    iv_pairs = iv_ok = 0
    for key in ivk:
        vals = [ind.get(key) for _, ind in loaded]
        for a, b in itertools.combinations(vals, 2):
            if a not in (None, "", "None") and b not in (None, "", "None"):
                iv_pairs += 1
                iv_ok += abs(float(a) - float(b)) <= 30
    pair_kappas = [cohen(list(zip([r[i] for r in stat_rows], [r[j] for r in stat_rows])))
                   for i, j in itertools.combinations(range(len(runs)), 2)]
    return {"runs": [str(r) for r in runs], "fleiss_kappa_status": fleiss(stat_rows),
            "pairwise_cohen_kappa_status": pair_kappas,
            "status_all_runs_identical": f"{sum(len(set(r)) == 1 for r in stat_rows)}/{len(stat_rows)}",
            "date_pairs_within_30d": f"{ok}/{date_pairs}", "date_share_within_30d": round(ok / date_pairs, 3) if date_pairs else None,
            "interval_pairs_within_30d": f"{iv_ok}/{iv_pairs}",
            "human_baseline": HUMAN}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--ref", required=True)
    ap.add_argument("--ref-ind", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rv, ri = load_ref(a.ref, a.ref_ind)
    summary = {}
    for run in a.runs:
        rows, s = vs_reference(run, rv, ri)
        name = Path(run).name
        summary[name] = s
        with (out / f"diff_{name}.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["paper_id", "item", "reference", "pipeline_status_or_value", "pipeline_date_or_value", "diff_days"])
            w.writerows(rows)
    if len(a.runs) > 1:
        summary["run_to_run"] = run_to_run(a.runs)
    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=str))
    print(json.dumps(summary, indent=2, default=str))


if __name__ == "__main__":
    main()
