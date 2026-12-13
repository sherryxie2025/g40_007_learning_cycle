"""Phase 4 observability, Phase 5 (sufficiency) and Phase 6 (validity) on the adjudicated reference.

Run after unsealing:  python3 analysis/phase5_6.py
Reads: data/reference/dev_*.csv, ../verification/adjudication/amended/heldout_*_AMENDED.csv,
       ../verification/adjudication/adjudicated_reference.xlsx is NOT needed (CSV only, stdlib).
Writes: outputs/analysis/*.csv, outputs/analysis/summary.json, outputs/reference_log/event_log.sqlite
"""
import csv
import json
import random
import re
import sqlite3
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.dates import parse_date  # noqa: E402
from src.indicators import run_all  # noqa: E402

# Held-out reference: the sealed files with the three post-unsealing amendments (docs/amendments.md, 2026-12-13).
SEALED = ROOT.parent / "verification" / "adjudication" / "amended"
OUT = ROOT / "outputs" / "analysis"
OUT.mkdir(parents=True, exist_ok=True)
STEPS = {"obs_develop_validate": "develop_validate", "obs_approve": "review", "obs_deploy_or_start": "deploy_start",
         "obs_evaluation_end": "evaluation_end", "obs_publish": "disseminate", "obs_post_evaluation": "reassess"}
RNG = random.Random(5620)


def rcsv(p):
    return list(csv.DictReader(open(p, encoding="utf-8")))


ref = rcsv(ROOT / "data/reference/dev_reference.csv") + rcsv(SEALED / "heldout_reference_AMENDED.csv")
der = rcsv(ROOT / "data/reference/dev_derived_indicators.csv") + rcsv(SEALED / "heldout_derived_indicators_AMENDED.csv")
R = {(r["paper_id"], r["step"]): r for r in ref}
DER = {r["paper_id"]: r for r in der}
PIDS = sorted({r["paper_id"] for r in ref})
assert len(PIDS) == 29


def status(v):
    v = (v or "").strip()
    return "D" if parse_date(v) else ("-" if v in ("-", "–", "") else "u")


# ------------------------------------------------------------ reference event log in the locked schema
db = ROOT / "outputs" / "reference_log" / "event_log.sqlite"
db.parent.mkdir(parents=True, exist_ok=True)
db.unlink(missing_ok=True)
con = sqlite3.connect(db)
con.executescript((ROOT / "schema" / "learning_cycle_schema.sql").read_text())


def add_event(pid, et, rank, v, src, kind, basis, outcome=None):
    st = status(v)
    d = parse_date(v) if st == "D" else None
    eid = f"{pid}:{et}:{rank}"
    con.execute("INSERT INTO event VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (eid, pid, et, rank, st, d.point.isoformat() if d else None, d.lo.isoformat() if d else None,
                 d.hi.isoformat() if d else None, d.precision if d else None, outcome, src, kind, basis, None))
    con.execute("INSERT INTO event_object VALUES (?,?,?)", (eid, f"{pid}:eval", "evaluation"))


for pid in PIDS:
    con.execute("INSERT INTO object VALUES (?,?,?,?,?,?)", (f"{pid}:eval", pid, "evaluation", pid, DER[pid].get("registry"),
                                                           json.dumps({"role": "primary"})))
    for step, et in STEPS.items():
        r = R[(pid, step)]
        kind = None
        if et == "reassess":
            m = re.search(r"kind=([a-z/+ ]+)", (r.get("notes") or "") + " " + (r.get("adjudication_basis") or ""))
            kind = (m.group(1).strip() if m else "continue") if status(r["adjudicated_value"]) != "-" else None
            if R[(pid, "S1_sustained")]["adjudicated_value"] == "yes" and kind and not re.match(r"revise|continue", kind):
                kind = "continue"
        add_event(pid, et, 1, r["adjudicated_value"], "reference", "reference", "adjudicated", kind)
    rs = (DER[pid].get("reg_start") or "").split(" ")[0]
    if DER[pid].get("reg_submitted"):
        add_event(pid, "register", 1, DER[pid]["reg_submitted"], DER[pid]["registry"], "registry", "First Submitted")
        add_event(pid, "deploy_start", 2, rs, DER[pid]["registry"], "registry", "registry start")
con.commit()
ref_ind = run_all(con)


def share(rows):
    n = len(rows)
    k = sum(1 for r in rows if r.get("value") not in (None, "", "unknown"))
    return k, n


# ------------------------------------------------------------ Phase 5 expression table
pipe_con = sqlite3.connect(ROOT / "outputs/runs/locked_run1/event_log.sqlite")
pipe_ind = run_all(pipe_con)
expr = []
for name in ["T1", "T2", "T3", "T4", "C1", "R1", "S1"]:
    rk, rn = share(ref_ind.get(name, [])) if name != "R1" else (None, None)
    pk, pn = share(pipe_ind[name])
    expr.append({"indicator": name, "query_runs_unmodified": "yes",
                 "reference_cycles_with_value": f"{rk}/{rn}" if rk is not None else "n/a (design tier not part of the verification tab)",
                 "pipeline_run1_cycles_with_value": f"{pk}/{pn}"})
with (OUT / "expression_table.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(expr[0]))
    w.writeheader()
    w.writerows(expr)

# ------------------------------------------------------------ observability (reference)
obs = []
for step, et in STEPS.items():
    st = Counter(status(R[(p, step)]["adjudicated_value"]) for p in PIDS)
    obs.append({"event": et, "present_D_or_u": st["D"] + st["u"], "dated_D": st["D"], "no_evidence": st["-"], "n": 29,
                "share_present": round((st["D"] + st["u"]) / 29, 3), "share_dated": round(st["D"] / 29, 3)})
with (OUT / "observability_reference.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(obs[0]))
    w.writeheader()
    w.writerows(obs)

# ------------------------------------------------------------ Phase 5 representation
n_events = sum(o["present_D_or_u"] for o in obs)
ext_pipeline = Counter()
for k in (1, 2, 3):
    for f in (ROOT / f"outputs/runs/locked_run{k}/extractions").glob("*.json"):
        ext_pipeline[k] += len(json.load(open(f))["extraction"]["extensions"])

# ------------------------------------------------------------ Phase 6 validity
def ct_record(pid):
    nct = DER[pid].get("registry")
    if not nct:
        return None
    p = ROOT / "data" / "raw" / pid / f"ctgov_{nct}.json"
    return json.load(open(p)) if p.exists() else None


FDA_RE = re.compile(r"\bK\d{6}\b|\bDEN\d{6}\b|De Novo|510\(k\)", re.I)
rows6 = []
for pid in PIDS:
    rec = ct_record(pid)
    st = (rec or {}).get("protocolSection", {}).get("statusModule", {}).get("overallStatus") if rec else None
    text = " ".join((R[(pid, s)].get("adjudication_basis") or "") + " " + (R[(pid, s)].get("adjudication_source") or "") +
                    " " + (R[(pid, s)].get("notes") or "") for s in ("obs_approve", "obs_post_evaluation"))
    t3 = DER[pid].get("T3")
    rows6.append({"paper_id": pid, "registry": DER[pid].get("registry") or "", "registry_status": st or "no registry",
                  "O1_trial_completed": None if not st else int(st == "COMPLETED"),
                  "O2_results_posted_on_registry": None if not rec else int(bool(rec.get("hasResults"))),
                  "O3_FDA_record_for_tool": int(bool(FDA_RE.search(text))),
                  "T3": float(t3) if t3 not in (None, "", "None") else None,
                  "C1": R[(pid, "C1_loop_closed")]["adjudicated_value"], "S1": R[(pid, "S1_sustained")]["adjudicated_value"]})
with (OUT / "validity_data.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows6[0]))
    w.writeheader()
    w.writerows(rows6)


def boot(fn, data, n=5000):
    vals = []
    for _ in range(n):
        s = [RNG.choice(data) for _ in data]
        try:
            v = fn(s)
        except (ZeroDivisionError, statistics.StatisticsError):
            continue
        if v is not None:
            vals.append(v)
    vals.sort()
    return [round(vals[int(0.025 * len(vals))], 3), round(vals[int(0.975 * len(vals)) - 1], 3)] if vals else None


def median_diff(rows, x, y):
    a = [r[x] for r in rows if r[y] == 1 and r[x] is not None]
    b = [r[x] for r in rows if r[y] == 0 and r[x] is not None]
    if not a or not b:
        return None
    return statistics.median(a) - statistics.median(b)


def risk_diff(rows, x, y):
    a = [r for r in rows if r[x] == "yes" and r[y] is not None]
    b = [r for r in rows if r[x] != "yes" and r[y] is not None]
    if not a or not b:
        return None
    return sum(r[y] for r in a) / len(a) - sum(r[y] for r in b) / len(b)


tests = []
for label, fn, x, y, pred in [
        ("H1a: T3 (days) by trial completed (completed - not)", median_diff, "T3", "O1_trial_completed", "negative (shorter T3 with completed cycles)"),
        ("H1b: T3 (days) by results posted on registry (posted - not)", median_diff, "T3", "O2_results_posted_on_registry", "negative"),
        ("H2: C1=yes vs not, share of trials completed (risk difference)", risk_diff, "C1", "O1_trial_completed", "positive"),
        ("H3: S1=yes vs not, share with an FDA record for the tool (risk difference)", risk_diff, "S1", "O3_FDA_record_for_tool", "positive")]:
    data = [r for r in rows6 if r[y] is not None and (r[x] is not None)]
    est = fn(data, x, y)
    n1 = sum(1 for r in data if (r[y] == 1 if fn is median_diff else r[x] == "yes"))
    tests.append({"hypothesis": label, "predicted_direction": pred, "n": len(data), "n_group1": n1,
                  "estimate": None if est is None else round(est, 3), "bootstrap_95CI": boot(lambda s: fn(s, x, y), data)})
with (OUT / "validity_tests.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(tests[0]))
    w.writeheader()
    w.writerows(tests)

summary = {"observability": obs, "expression": expr,
           "representation": {"reference_events_present": n_events, "extension_queue_items_manual": 6,
                              "extension_queue_items_pipeline_runs": dict(ext_pipeline)},
           "validity_tests": tests,
           "outcome_counts": {k: dict(Counter(r[k] for r in rows6)) for k in
                              ("registry_status", "O1_trial_completed", "O2_results_posted_on_registry", "O3_FDA_record_for_tool", "C1", "S1")}}
(OUT / "summary.json").write_text(json.dumps(summary, indent=2, default=str))
print(json.dumps(summary, indent=2, default=str))
