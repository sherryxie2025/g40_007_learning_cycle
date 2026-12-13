"""LLM extraction (events 1-4, 6, design) + deterministic events (5 disseminate, registry start, registration),
then source precedence -> rows for the three locked tables (object, event, event_object)."""
import json
from pathlib import Path

from src.dates import parse_date
from .llm import call_json

ROOT = Path(__file__).resolve().parents[1]
PROMPT = (ROOT / "prompts" / "extract.md").read_text()

EV = {"type": "object", "additionalProperties": False,
      "required": ["status", "date", "source", "basis", "quote"],
      "properties": {"status": {"type": "string", "enum": ["D", "u", "-"]},
                     "date": {"type": ["string", "null"]},
                     "source": {"type": "string"}, "basis": {"type": "string"}, "quote": {"type": "string"}}}


def _ev(extra):
    e = json.loads(json.dumps(EV))
    e["properties"].update(extra)
    e["required"] += list(extra)
    return e


SCHEMA = {"type": "object", "additionalProperties": False,
          "required": ["develop_validate", "review", "deploy_start", "evaluation_end", "reassess",
                       "design_tier", "extensions", "notes"],
          "properties": {
              "develop_validate": EV,
              "review": _ev({"outcome": {"type": ["string", "null"], "enum": ["approved", "sent back", "denied", "exempt", None]}}),
              "deploy_start": EV,
              "evaluation_end": EV,
              "reassess": _ev({"kind": {"type": ["string", "null"], "enum": ["revise", "continue", "retire", None]},
                               "scope": {"type": ["string", "null"]}}),
              "design_tier": {"type": "string", "enum": ["RCT", "cluster RCT", "stepped-wedge", "pre/post or other non-randomised", "none"]},
              "extensions": {"type": "array", "items": {"type": "string"}},
              "notes": {"type": "string"}}}


def bundle_text(b):
    pm = b.get("pubmed") or {}
    lines = [f"PAPER {b['paper_id']}: {b['title']}", f"Tool (corpus): {b['tool']}",
             f"PubMed {pm.get('pmid')} | {pm.get('journal')} | first online {pm.get('article_date_electronic')} | "
             f"history {pm.get('history')}", f"ABSTRACT: {pm.get('abstract', '(none)')}",
             f"FULL TEXT: {b['fulltext_note']}"]
    lines += [f"  - {s}" for s in b["fulltext_snippets"]]
    lines.append("REGISTRY RECORDS:")
    for r in b["registries"]:
        lines.append(f"  - {r['nct']} ({r['role']}): {r['brief_title']} | start {r['start']} ({r['start_type']}) | primary completion "
                     f"{r['primary_completion']} ({r['primary_completion_type']}) | completion {r['completion']} | status "
                     f"{r['overall_status']} | first submitted {r['first_submitted']} | sponsor {r['sponsor']} | "
                     f"design {r['allocation']}/{r['intervention_model']} | interventions {r['interventions']}")
        lines += [f"      registry text: {s}" for s in r.get("description_snippets", [])]
    if not b["registries"]:
        lines.append("  (no registry record found)")
    lines.append(f"FOLLOW-ON REGISTRY CANDIDATES (ClinicalTrials.gov search {b['search_terms']}; may be unrelated):")
    lines += [f"  - {s['nct']}: {s['title']} | start {s['start']} ({s['start_type']}) | {s['status']} | {s['sponsor']}"
              for s in b["followon_registry_candidates"]] or ["  (none)"]
    lines.append("FDA 510(k) CANDIDATES (openFDA device_name search; may be unrelated):")
    lines += [f"  - {r['k_number']} {r['device_name']} | {r['applicant']} | received {r['date_received']} | decision "
              f"{r['decision_date']} {r['decision']}" for r in b["fda_510k_candidates"]] or ["  (none)"]
    lines.append("LATER PAPERS MENTIONING THE TOOL (Europe PMC; may be unrelated):")
    lines += [f"  - PMID {r['pmid']} ({r['first_publication_date']}): {r['title']} :: {r['abstract_start']}"
              for r in b["later_paper_candidates"]] or ["  (none)"]
    return "\n".join(lines)


def extract(bundle, cfg, run_tag):
    prompt = PROMPT + "\n\n=== EVIDENCE BUNDLE ===\n" + bundle_text(bundle)
    out, usage = call_json(cfg["extract_model"], prompt, SCHEMA, "learning_cycle", effort=cfg["reasoning_effort"],
                           tag=f"{run_tag}:{bundle['paper_id']}")
    return out, usage


# ------------------------------------------------------------------------------ to table rows
def _date_cols(status, date):
    if status != "D" or not date:
        return None, None, None, None
    d = parse_date(date)
    if d is None:
        return None, None, None, None
    return d.point.isoformat(), d.lo.isoformat(), d.hi.isoformat(), d.precision


def _norm_ct(date):
    return date if date and parse_date(date) else None


def to_rows(pid, b, x):
    """Return (objects, events, links). candidate_rank 1 = chosen by precedence; others kept as uncertainty."""
    objects, events, links = [], [], []
    obj = lambda oid, typ, label, ext=None, attrs=None: objects.append(
        dict(object_id=f"{pid}:{oid}", cycle_id=pid, object_type=typ, label=label, external_id=ext,
             attributes=json.dumps(attrs or {})))
    regs = b["registries"]
    primary = regs[0] if regs else None
    pm = b.get("pubmed") or {}
    obj("tool", "artifact", b["tool"])
    obj("eval", "evaluation", b["title"][:200], primary["nct"] if primary else None,
        {"role": "primary", "design_tier": x["design_tier"],
         "allocation": primary.get("allocation") if primary else None,
         "intervention_model": primary.get("intervention_model") if primary else None})
    if pm:
        obj("pub", "publication", pm.get("title", "")[:200], pm.get("doi"))

    def add(etype, rank, status, date, source_id, kind, basis, evidence, outcome=None, link=("eval", "evaluation")):
        p, lo, hi, prec = _date_cols(status, date)
        if status == "D" and p is None:          # unparsable date -> keep as undated
            status = "u"
        eid = f"{pid}:{etype}:{rank}"
        events.append(dict(event_id=eid, cycle_id=pid, event_type=etype, candidate_rank=rank, status=status,
                           date_point=p, date_lo=lo, date_hi=hi, precision=prec, outcome=outcome,
                           source_id=source_id, source_kind=kind, date_basis=basis, evidence=evidence))
        links.append(dict(event_id=eid, object_id=f"{pid}:{link[0]}", qualifier=link[1]))

    kind_of = lambda s: "registry" if "registry" in s.lower() or "NCT" in s else ("fda" if "FDA" in s or s.startswith("K") else "paper")
    for etype, link in [("develop_validate", ("tool", "artifact")), ("review", ("eval", "evaluation")),
                        ("deploy_start", ("eval", "evaluation")), ("evaluation_end", ("eval", "evaluation")),
                        ("reassess", ("tool", "artifact"))]:
        e = x[etype]
        outcome = e.get("outcome") if etype == "review" else (
            (e.get("kind") or "") + ((" | scope: " + e["scope"]) if e.get("scope") else "") if etype == "reassess" else None)
        add(etype, 1, e["status"], e["date"], e["source"], kind_of(e["source"]), e["basis"], e["quote"], outcome or None, link)

    # Registry candidates (rank 2): kept for uncertainty and used by T4 (registry start vs registration).
    if primary:
        st = _norm_ct(primary.get("start"))
        add("deploy_start", 2, "D" if st else "-", st, primary["nct"], "registry",
            f"registry start date ({primary.get('start_type')})", "")
        pc = _norm_ct(primary.get("primary_completion"))
        add("evaluation_end", 2, "D" if pc else "-", pc, primary["nct"], "registry",
            f"registry primary completion ({primary.get('primary_completion_type')})", "")
        fs = _norm_ct(primary.get("first_submitted"))
        add("register", 1, "D" if fs else "-", fs, primary["nct"], "registry", "registry First Submitted", "")
        fp = _norm_ct(primary.get("first_posted"))
        add("register", 2, "D" if fp else "-", fp, primary["nct"], "registry", "registry First Posted", "")

    # Disseminate (event 5): deterministic. Precedence: PubMed electronic (first online) date > Crossref
    # published-online > PubMed Entrez date > journal issue date. All available candidates are kept (rank order = precedence).
    if pm:
        cands = []
        if pm.get("article_date_electronic"):
            cands.append((pm["article_date_electronic"], f"PubMed {pm['pmid']}", "first online publication (PubMed ArticleDate Electronic)"))
        co = pm.get("crossref_online")
        if co:
            cands.append((co[0], f"Crossref {pm.get('doi')}", f"Crossref {co[1]}"))
        if (pm.get("history") or {}).get("entrez"):
            cands.append((pm["history"]["entrez"], f"PubMed {pm['pmid']}", "PubMed Entrez date (first appearance online in PubMed)"))
        if pm.get("journal_issue_date"):
            cands.append((pm["journal_issue_date"], f"PubMed {pm['pmid']}", "journal issue date"))
        for rank, (d, src, basis) in enumerate(cands, 1):
            add("disseminate", rank, "D", d, src, "paper", basis, "", link=("pub", "publication"))
        if not cands:
            add("disseminate", 1, "u", None, f"PubMed {pm['pmid']}", "paper", "paper published; no date in PubMed/Crossref", "")
    else:
        add("disseminate", 1, "-", None, "none", "paper", "primary paper not found in PubMed", "")
    return objects, events, links
