"""Rule-based extraction of learning-cycle events from the raw public records.

Each extractor reads one source file in data/raw/ and returns objects, event
candidates and links. Rules are regular expressions or registry fields; every
event keeps the verbatim snippet it was built from, so a reviewer can check
it. No LLM is used, and nothing is typed in by hand: change a rule here,
never a date.
"""
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from .dates import DateObs, parse_date

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"

REASSESS_RULES = [  # (outcome, pattern) applied to title + abstract of later records
    ("retire", r"\b(retire[ds]?|discontinu\w+|decommission\w*|withdrawn)\b"),
    ("revise", r"\b(enhanc\w+|integrat\w+|redesign\w*|prototype|user requirements|revis\w+)\b"),
    # 'sustainable'/'sustainability' alone is aspiration, not evidence of use: require a
    # statement that the tool is deployed or in use.
    ("continue", r"\b(has been deployed|is deployed|was sustained|in routine use|continued use|remains in use)\b"),
]


@dataclass
class Extraction:
    objects: Dict[str, dict] = field(default_factory=dict)
    events: List[dict] = field(default_factory=list)
    links: List[tuple] = field(default_factory=list)
    search_log: List[dict] = field(default_factory=list)

    def obj(self, object_id, cycle_id, object_type, label, external_id=None, **attrs):
        self.objects.setdefault(object_id, dict(
            object_id=object_id, cycle_id=cycle_id, object_type=object_type, label=label,
            external_id=external_id, attributes=json.dumps(attrs, sort_keys=True) if attrs else None))

    def event(self, cycle_id, event_type, src, status, date: Optional[DateObs], basis,
              evidence, outcome=None, links=()):
        n = sum(e["event_type"] == event_type and e["source_id"] == src["source_id"]
                for e in self.events) + 1
        eid = f"{cycle_id}:{event_type}:{src['source_id']}:{n}"
        self.events.append(dict(
            event_id=eid, cycle_id=cycle_id, event_type=event_type, status=status,
            date_point=date.point.isoformat() if date else None,
            date_lo=date.lo.isoformat() if date else None,
            date_hi=date.hi.isoformat() if date else None,
            precision=date.precision if date else None,
            outcome=outcome, source_id=src["source_id"], source_kind=src["kind"],
            date_basis=basis, evidence=_clip(evidence)))
        for object_id, qualifier in links:
            self.links.append((eid, object_id, qualifier))
        return eid


def _clip(text, n=400):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 1] + "…"


def _snippet(text, m, pad=120):
    return text[max(0, m.start() - pad): m.end() + pad]


# --------------------------------------------------------------------------- registry
def design_tier(design: dict) -> str:
    alloc = (design.get("designInfo") or {}).get("allocation")
    model = (design.get("designInfo") or {}).get("interventionModel", "")
    if alloc == "RANDOMIZED":
        return "RCT"
    if "SEQUENTIAL" in model:
        return "stepped-wedge"
    if design.get("studyType") == "INTERVENTIONAL":
        return "pre/post"
    return "none"


def extract_registry_primary(ex: Extraction, cfg, src):
    """The evaluated trial: start, completion, registration, design tier."""
    cyc = cfg["case_id"]
    p = json.loads((RAW / src["file"]).read_text())["protocolSection"]
    nct = p["identificationModule"]["nctId"]
    st, design = p["statusModule"], p["designModule"]
    tier = design_tier(design)
    eval_id = f"EVAL_{nct}"
    ex.obj(eval_id, cyc, "evaluation", p["identificationModule"]["briefTitle"], nct,
           design_tier=tier, allocation=design["designInfo"].get("allocation"),
           intervention_model=design["designInfo"].get("interventionModel"),
           enrollment=design.get("enrollmentInfo", {}).get("count"), role="primary")
    org = p["identificationModule"]["organization"]["fullName"]
    ex.obj("ORG_" + re.sub(r"\W+", "_", org).upper(), cyc, "organization", org)

    s = st.get("startDateStruct", {})
    if s.get("type") == "ACTUAL":
        ex.event(cyc, "deploy_start", src, "D", parse_date(s["date"]),
                 "registry actual study start date", f"startDateStruct={s}",
                 links=[(eval_id, "starts"), ("ART_V1", "deployed")])
    for key, basis in [("primaryCompletionDateStruct", "registry actual primary completion"),
                       ("completionDateStruct", "registry actual study completion")]:
        c = st.get(key, {})
        if c.get("type") == "ACTUAL":
            ex.event(cyc, "evaluation_end", src, "D", parse_date(c["date"]), basis,
                     f"{key}={c}", links=[(eval_id, "ends")])
    if "studyFirstSubmitDate" in st:
        ex.event(cyc, "register", src, "D", parse_date(st["studyFirstSubmitDate"]),
                 "registry first submitted date", f"studyFirstSubmitDate={st['studyFirstSubmitDate']}",
                 links=[(eval_id, "registered")])
    fp = st.get("studyFirstPostDateStruct")
    if fp:
        ex.event(cyc, "register", src, "D", parse_date(fp["date"]),
                 "registry first posted date", f"studyFirstPostDateStruct={fp}",
                 links=[(eval_id, "registered")])
    rp = st.get("resultsFirstPostDateStruct")
    if rp:
        ex.event(cyc, "disseminate", src, "D", parse_date(rp["date"]),
                 "registry results first posted", f"resultsFirstPostDateStruct={rp}",
                 links=[(eval_id, "reports")])


# --------------------------------------------------------------------------- paper
MONTH_DATE = r"[A-Z][a-z]{2,8}\.? \d{1,2}, \d{4}"


def jats_text(path: Path):
    root = ET.parse(path).getroot()
    text = " ".join(ET.tostring(root, encoding="unicode", method="text").split())
    return root, text


def jats_date(el) -> Optional[DateObs]:
    y, m, d = (el.findtext(k) for k in ("year", "month", "day"))
    return parse_date("-".join(x for x in (y, m, d) if x)) if y else None


def extract_paper(ex: Extraction, cfg, src):
    """Primary results paper: IRB approval, evaluation period, e-publication."""
    cyc = cfg["case_id"]
    root, text = jats_text(RAW / src["file"])
    doi = root.findtext(".//article-id[@pub-id-type='doi']")
    title = " ".join(root.findtext(".//article-title", "").split())
    pub_id = f"PUB_{doi}"
    ex.obj(pub_id, cyc, "publication", title, doi, role="primary_results")
    eval_id = next(o for o in ex.objects if o.startswith("EVAL_"))

    m = re.search(r"IRB number:\s*([\d–-]+)\)", text)
    appr_id = f"APPR_IRB_{m.group(1)}" if m else "APPR_IRB"
    m = re.search(rf"approved by the ([^.]*?Institutional Review Board) \(IRB\) on ({MONTH_DATE})", text)
    if m:
        ex.obj(appr_id, cyc, "approval", m.group(1) + " approval", appr_id.replace("APPR_IRB_", ""))
        ex.event(cyc, "review", src, "D", parse_date(m.group(2)), "IRB approval date stated in paper",
                 _snippet(text, m), outcome="approved",
                 links=[(appr_id, "decision"), (eval_id, "governs")])

    m = re.search(rf"\(({MONTH_DATE}),? to ({MONTH_DATE})\)", text)
    if m:
        ex.event(cyc, "deploy_start", src, "D", parse_date(m.group(1)),
                 "trial period start stated in paper", _snippet(text, m),
                 links=[(eval_id, "starts"), ("ART_V1", "deployed")])
        ex.event(cyc, "evaluation_end", src, "D", parse_date(m.group(2)),
                 "trial period end stated in paper", _snippet(text, m), links=[(eval_id, "ends")])

    m = re.search(r"pediatric primary care practice, ([^,]+), ([A-Z][a-z]+)", text)
    if m:
        ex.obj("SITE_1", cyc, "site", f"{m.group(1)} pediatric primary care, {m.group(2)}")
        for e in ex.events:
            if e["event_type"] == "deploy_start":
                ex.links.append((e["event_id"], "SITE_1", "at"))

    epub = root.find(".//pub-date[@pub-type='epub']")
    if epub is not None:
        ex.event(cyc, "disseminate", src, "D", jats_date(epub), "journal e-publication date",
                 f"<pub-date pub-type='epub'> {ET.tostring(epub, encoding='unicode', method='text')}",
                 links=[(pub_id, "published"), (eval_id, "reports")])

    m = re.search(r"We developed the (Asthma-Guidance and Prediction System \(A-GPS\)[^.]*)\.", text)
    if m:
        ex.event(cyc, "develop_validate", src, "u", None,
                 "results paper states the tool was developed; no date given", _snippet(text, m),
                 links=[("ART_V1", "developed")])
    return pub_id


def extract_paper_meta(ex: Extraction, cfg, src):
    cyc = cfg["case_id"]
    r = json.loads((RAW / src["file"]).read_text())["resultList"]["result"][0]
    pub_id = f"PUB_{r['doi']}"
    if r.get("firstPublicationDate"):
        ex.event(cyc, "disseminate", src, "D", parse_date(r["firstPublicationDate"]),
                 "Europe PMC first publication date", f"firstPublicationDate={r['firstPublicationDate']}",
                 links=[(pub_id, "published")])


def docx_text(path: Path) -> str:
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf8")
    xml = re.sub(r"</w:p>", "\n", xml)
    return re.sub(r"<[^>]+>", "", xml)


def extract_supplement(ex: Extraction, cfg, src):
    """S1 File: states the model was trained and validated, without a date."""
    cyc = cfg["case_id"]
    text = " ".join(docx_text(RAW / src["file"]).split())
    m = re.search(r"we developed \(trained\) and validated [^.]*\.", text)
    auc = re.search(r"ROC Areas Under Curve were [^.]*\.\d+[^.]*\.", text)
    if m:
        ex.obj("ART_V1", cyc, "artifact", cfg["tool"] + " — trial version", None,
               version="v1", model="Naive Bayes exacerbation risk + NLP EHR summary")
        ev = m.group(0) + (" … " + auc.group(0) if auc else "")
        undated = not re.search(r"\b(19|20)\d{2}\b", m.group(0))
        ex.event(cyc, "develop_validate", src, "u" if undated else "D", None,
                 "supplement states model was trained and validated; no date given", ev,
                 links=[("ART_V1", "developed")])


def extract_dev_search(ex: Extraction, cfg, src):
    """Look for a dated development/validation paper about this tool."""
    hits = json.loads((RAW / src["file"]).read_text())["resultList"]["result"]
    pat = re.compile(cfg["tool_pattern"], re.I)
    found = [r for r in hits if pat.search(r.get("title", ""))]
    ex.search_log.append(dict(
        event_type="develop_validate", source_id=src["source_id"], records_screened=len(hits),
        tool_matches=len(found),
        result="no dated development/validation paper naming the tool" if not found
        else "; ".join(r["title"] for r in found)))
    for r in found:  # none for G40_007, but the rule is general
        ex.event(cfg["case_id"], "develop_validate", src, "D", parse_date(r["firstPublicationDate"]),
                 "publication date of development/validation paper", r["title"],
                 links=[("ART_V1", "developed")])


# --------------------------------------------------------------------------- post-evaluation
def classify_reassess(text: str) -> List[str]:
    return [kind for kind, pat in REASSESS_RULES if re.search(pat, text, re.I)]


def _post_event(ex, cfg, src, date, basis, text, obj_links):
    pat = re.compile(cfg["tool_pattern"], re.I)
    m = pat.search(text)
    if not m:
        ex.search_log.append(dict(event_type="reassess", source_id=src["source_id"],
                                  records_screened=1, tool_matches=0, result="tool not named"))
        return
    kinds = classify_reassess(text)
    ex.event(cfg["case_id"], "reassess", src, "D" if date else "u", date, basis,
             _snippet(text, m, 200), outcome=";".join(kinds) or None,
             links=[("ART_V1", "reassessed")] + obj_links)
    if "revise" in kinds:
        ex.obj("ART_V2", cfg["case_id"], "artifact", cfg["tool"] + " — revised platform", None,
               version="v2", derived_from="ART_V1")


def extract_post_bib(ex: Extraction, cfg, src):
    r = json.loads((RAW / src["file"]).read_text())["resultList"]["result"][0]
    text = r.get("title", "") + " " + re.sub(r"<[^>]+>", "", r.get("abstractText", ""))
    pub_id = f"PUB_{r.get('doi')}"
    ex.obj(pub_id, cfg["case_id"], "publication", r["title"], r.get("doi"), role="post_evaluation")
    links = [(pub_id, "evidence")]
    if re.search(r"\b(revise|redesign|enhanc|integrat)", text, re.I):
        links.append(("ART_V2", "result"))
    _post_event(ex, cfg, src, parse_date(r["firstPublicationDate"]),
                "first publication date of post-evaluation record", text, links)


def extract_post_registry(ex: Extraction, cfg, src):
    p = json.loads((RAW / src["file"]).read_text())["protocolSection"]
    nct = p["identificationModule"]["nctId"]
    eval_id = f"EVAL_{nct}"
    ex.obj(eval_id, cfg["case_id"], "evaluation", p["identificationModule"]["briefTitle"], nct,
           design_tier=design_tier(p["designModule"]), role="follow_on")
    text = json.dumps(p["identificationModule"]) + " " + json.dumps(p.get("armsInterventionsModule", {}))
    text += " " + json.dumps(p.get("descriptionModule", {}))
    _post_event(ex, cfg, src, parse_date(p["statusModule"]["studyFirstSubmitDate"]),
                "registration (first submitted) of follow-on trial of the tool", text,
                [(eval_id, "evidence"), ("ART_V2", "evaluated")])


def extract_crossref(ex: Extraction, cfg, src):
    from .dates import from_parts
    items = json.loads((RAW / src["file"]).read_text())["message"]["items"]
    for w in items:
        text = " ".join(w.get("title", [])) + " " + re.sub(r"<[^>]+>", "", w.get("abstract", ""))
        pub_id = f"PUB_{w['DOI']}"
        _post_event(ex, cfg, src, from_parts(w["published"]["date-parts"][0]),
                    "journal issue date (Crossref 'published')", text, [(pub_id, "evidence")])


EXTRACTORS = {
    "REG1": extract_registry_primary,
    "SUP1": extract_supplement,  # before the paper so ART_V1 has its full label
    "PAP1": extract_paper,
    "PAP1_META": extract_paper_meta,
    "DEV_SEARCH": extract_dev_search,
    "POST1": extract_post_bib,
    "POST2": extract_post_bib,
    "REG2": extract_post_registry,
    "POST3": extract_post_bib,
    "POST3_XREF": extract_crossref,
}


def load_config():
    return json.loads((ROOT / "config" / "sources.json").read_text())


def extract_all(cfg=None) -> Extraction:
    cfg = cfg or load_config()
    ex = Extraction()
    by_id = {s["source_id"]: s for s in cfg["sources"]}
    for sid, fn in EXTRACTORS.items():
        fn(ex, cfg, by_id[sid])
    return ex
