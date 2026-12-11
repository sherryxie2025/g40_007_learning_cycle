"""Compare the computed cycle with the expert reference and the first pass.

The reference is the verification tab (data/reference/G40_007_verification_tab.csv),
where two reviewers coded every step. Where the two reviewers agree, their
value is the reference; where they disagree, both are reported and the
row is flagged 'reviewers disagree'.

Each difference is classified with the rules in docs/codebook.md §5. The
'definition' class is only assigned when an alternative definition, computed
from the same event log, reproduces the other side's number.
"""
import csv
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOL = 30  # days

STEP_TO_EVENT = {
    "obs_develop_validate": "develop_validate", "obs_approve": "review",
    "obs_deploy_or_start": "deploy_start", "obs_evaluation_end": "evaluation_end",
    "obs_publish": "disseminate", "obs_post_evaluation": "reassess",
}
INTERVAL_ENDS = {"T1": ("develop_validate", "deploy_start"), "T2": ("deploy_start", "evaluation_end"),
                 "T3": ("evaluation_end", "disseminate")}


def _num(x):
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return None


def load_reference(case_id):
    tab = list(csv.DictReader((ROOT / "data/reference" / f"{case_id}_verification_tab.csv").read_text().splitlines()))
    first = {r["field"]: r["value"] for r in
             csv.DictReader((ROOT / "data/first_pass" / f"{case_id}_first_pass.csv").read_text().splitlines())}
    return {r["step"]: r for r in tab}, first


def ref_consensus(row):
    a, b = row["reviewer1_value"], row["reviewer2_value"]
    if a == b:
        return a, ""
    return None, f"reviewers disagree ({a} vs {b})"


def _event(con, cycle, etype, rank=1):
    return con.execute("SELECT * FROM event WHERE cycle_id=? AND event_type=? AND candidate_rank=?",
                       (cycle, etype, rank)).fetchone()


def _days(a, b):
    import datetime as dt
    return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days


def alternative_definitions(con, cycle):
    """Values the same event log gives under definitions other than the locked ones."""
    con.row_factory = sqlite3.Row
    alt = {}
    rev, start = _event(con, cycle, "review"), _event(con, cycle, "deploy_start")
    if rev and start and rev["status"] == start["status"] == "D":
        alt.setdefault("T2", []).append(("old T2: approval -> start", _days(rev["date_point"], start["date_point"])))
    regs = con.execute("SELECT * FROM event WHERE cycle_id=? AND event_type='register' AND status='D'",
                       (cycle,)).fetchall()
    for r in regs:
        if start and start["status"] == "D":
            d = _days(start["date_point"], r["date_point"])
            alt.setdefault("T4", []).append(
                (f"registration ({r['date_basis']}) minus paper-stated start", d))
    return alt


def classify_interval(name, pipe, ref, ref_note, pipe_status, alts):
    if pipe is None and ref is None:
        return "agree", "both not computable"
    if pipe is None:
        return "observability", f"pipeline cannot compute ({pipe_status}); reference value has no dated public anchor"
    if ref is None:
        return ("observability" if not ref_note else "coder_disagreement",
                ref_note or "reference has no value")
    if abs(pipe - ref) <= TOL:
        return "agree", f"|diff| = {abs(pipe - ref)} d"
    close = sorted((abs(v - ref), label, v) for label, v in alts.get(name, []) if abs(v - ref) <= TOL)
    if close:
        _, label, v = close[0]
        return "definition", f"reference reproduced by {label} = {v} d"
    return "computational_error", "no stated definition reproduces the reference from public records"


def compare(con: sqlite3.Connection, results: dict, case_id: str):
    con.row_factory = sqlite3.Row
    ref, first = load_reference(case_id)
    alts = alternative_definitions(con, case_id)
    rows = []

    # ---- events
    for step, etype in STEP_TO_EVENT.items():
        r = ref[step]
        e = _event(con, case_id, etype)
        pipe_status = e["status"] if e else "-"
        pipe_date = e["date_point"] if e else None
        ref_status, note = ref_consensus(r)
        ref_date = r["your_date_basis"] if ref_status == "D" else None
        if ref_status is None:
            cls = "coder_disagreement"
        elif pipe_status != ref_status:
            cls = "more_evidence" if pipe_status == "D" else "observability"
            note = f"status {pipe_status} vs {ref_status}"
        elif pipe_status != "D":
            cls, note = "agree", f"both {pipe_status}: not dated in public records"
        else:
            from .dates import parse_date
            rd = parse_date(ref_date)
            diff = _days(rd.point.isoformat(), pipe_date)
            if abs(diff) <= TOL:
                cls, note = "agree", f"|diff| = {abs(diff)} d"
            else:
                cands = con.execute("SELECT date_point, source_id, candidate_rank FROM event "
                                    "WHERE cycle_id=? AND event_type=? AND status='D'",
                                    (case_id, etype)).fetchall()
                hit = [c for c in cands if abs(_days(rd.point.isoformat(), c["date_point"])) <= TOL]
                if hit:
                    cls = "definition"
                    note = (f"reference anchors on {hit[0]['source_id']} (pipeline candidate rank "
                            f"{hit[0]['candidate_rank']}); pipeline rule picks the earliest record, "
                            f"{pipe_date}")
                else:
                    cls, note = "computational_error", f"diff {diff} d, no pipeline candidate matches"
        fp = first.get(step, "")
        fp_cls = "agree" if fp == ref_status else (
            "observability" if fp == "D" and ref_status in ("u", "-") else "different")
        rows.append(dict(item=etype, kind="event", pipeline=f"{pipe_status} {pipe_date or ''}".strip(),
                         reference=f"{ref_status or '?'} {ref_date or ''}".strip(),
                         reviewer1=r["reviewer1_value"], reviewer2=r["reviewer2_value"],
                         first_pass=fp, pipeline_vs_reference=cls, first_pass_vs_reference=fp_cls,
                         explanation=note))

    # ---- intervals
    ref_rows = {"T1": ref.get("T1_dev_to_deploy_d"), "T3": ref.get("T3_end_to_publish_d"),
                "T4": ref.get("T4_registration_lag_d")}
    for name in ("T1", "T2", "T3", "T4"):
        res = results[name][0]
        pipe = res["value"]
        ref_note = ""
        if name == "T2":
            # The tab only holds the old definition (approval -> start). The reference value
            # under the locked definition is derived from the reviewers' own adjudicated dates.
            s = ref["obs_deploy_or_start"]["your_date_basis"]
            e = ref["obs_evaluation_end"]["your_date_basis"]
            ref_val = _days(s, e)
            ref_note = f"derived from reviewers' dates {s} -> {e}; tab row is old T2 = {ref['T2_approval_to_start_d']['reviewer1_value']}"
            r1 = r2 = ref["T2_approval_to_start_d"]["reviewer1_value"] + " (old def.)"
        else:
            row = ref_rows[name]
            r1, r2 = row["reviewer1_value"], row["reviewer2_value"]
            v, ref_note = ref_consensus(row)
            ref_val = _num(v)
            if name == "T1" and not r1 and not r2:
                ref_note = "reviewers left T1 blank (develop date not found)"
        cls, note = classify_interval(name, pipe, ref_val, ref_note if ref_val is None else "",
                                      res["end_status"], alts)
        if ref_val is None and name == "T4":
            # Reviewers disagree; test each reviewer value against the alternative definitions.
            expl = []
            for rv in (_num(r1), _num(r2)):
                c, n = classify_interval(name, pipe, rv, "", res["end_status"], alts)
                expl.append(f"{rv}: {c} ({n})")
            note = ref_note + "; " + " | ".join(expl)
            cls = "definition" if all(" definition " in f" {x} " for x in expl) else cls
        fp = _num(first.get({"T1": "T1_dev_to_deploy_d", "T2": "T2_eval_start_to_eval_end_d",
                             "T3": "T3_end_to_publish_d", "T4": "T4_registration_lag_d"}[name]))
        if fp is None:
            fp_cls = "agree" if ref_val is None else "different"
        elif ref_val is None and name == "T1":
            fp_cls = "observability"
        elif ref_val is not None and abs(fp - ref_val) <= TOL:
            fp_cls = "agree"
        else:
            fp_cls = "definition" if any(abs(fp - v) <= TOL for _, v in alts.get(name, [])) else "computational_error"
        unc = ""
        if pipe is not None:
            unc = (f"precision [{res['precision_lo']}, {res['precision_hi']}]; "
                   f"source envelope [{res['envelope_lo']}, {res['envelope_hi']}]")
        rows.append(dict(item=name, kind="interval_days",
                         pipeline="" if pipe is None else f"{pipe} ({unc})",
                         reference="" if ref_val is None else str(ref_val),
                         reviewer1=r1, reviewer2=r2, first_pass="" if fp is None else fp,
                         pipeline_vs_reference=cls, first_pass_vs_reference=fp_cls,
                         explanation=note + ("" if not ref_note or ref_note in note else f"; {ref_note}")))

    # ---- categorical indicators
    c1, s1, r1 = results["C1"][0], results["S1"][0], results["R1"][0]
    for name, pipe, step in (("C1", c1["value"], "C1_loop_closed"), ("S1", s1["value"], "S1_sustained")):
        rv, note = ref_consensus(ref[step])
        if pipe == rv:
            cls = "agree"
        elif rv == "unknown" and pipe in ("yes", "no"):
            cls, note = "more_evidence", f"pipeline evidence: {s1['note'] if name == 'S1' else c1['note']}"
        else:
            cls = "different"
        fp = first.get(step, "")
        rows.append(dict(item=name, kind="categorical", pipeline=pipe, reference=rv,
                         reviewer1=ref[step]["reviewer1_value"], reviewer2=ref[step]["reviewer2_value"],
                         first_pass=fp, pipeline_vs_reference=cls,
                         first_pass_vs_reference="agree" if fp == rv else "different",
                         explanation=note or (c1["note"] if name == "C1" else s1["note"])))
    fp_r1 = first.get("R1_design", "")
    rows.append(dict(item="R1", kind="categorical", pipeline=r1["value"], reference="(not coded in tab)",
                     reviewer1="", reviewer2="", first_pass=fp_r1,
                     pipeline_vs_reference="not_in_reference",
                     first_pass_vs_reference="agree" if fp_r1.upper().startswith(r1["value"]) else "different",
                     explanation=f"registry design fields: {r1['note']}"))
    return rows


def write_csv(rows, path: Path):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
