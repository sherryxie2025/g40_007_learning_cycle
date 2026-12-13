"""Retrieval: build one evidence bundle per paper from public records only (PDF p.18).

Sources (PDF p.6 lists papers, ClinicalTrials.gov, FDA 510(k)/De Novo records, press releases...):
  Europe PMC search + full text (open-access subset), PubMed E-utilities (dates, abstract),
  ClinicalTrials.gov API v2 (registered trials and follow-on studies), openFDA device 510(k).
Inputs per paper: paper_id, title, tool name, registry field (config/papers.json). No first-pass values.
"""
import json
import re
import urllib.parse
from xml.etree import ElementTree as ET

from . import net
from .llm import call_json

EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/"
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
CTGOV = "https://clinicaltrials.gov/api/v2/studies"
FDA510K = "https://api.fda.gov/device/510k.json"
q = urllib.parse.quote

KEY_SENT = re.compile(
    r"approv|ethic|institutional review|\bIRB\b|exempt|consent waiv|recruit|enrol|enroll|randomi[sz]|study period|between|"
    r"conducted|from .{0,40} (to|through|until)|launch|go-?live|deploy|implement|integrat|silent|prospective|retrospective|"
    r"develop|validat|trained|training (set|data|cohort)|version|updat|revis|continu|discontinu|retire|still in use|"
    r"FDA|510\(k\)|De Novo|clearance|cleared|registered|ClinicalTrials|NCT\d{8}", re.I)
DATE_HINT = re.compile(r"\b(19|20)\d\d\b|January|February|March|April|May|June|July|August|September|October|November|December", re.I)
NCT = re.compile(r"NCT\d{8}")


# ----------------------------------------------------------------------------------------- PubMed
def _txt(el):
    return "".join(el.itertext()).strip() if el is not None else ""


def _pubmed_date(el):
    if el is None:
        return None
    y, m, d = _txt(el.find("Year")), _txt(el.find("Month")), _txt(el.find("Day"))
    months = {k: i for i, k in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
    if m and not m.isdigit():
        m = str(months.get(m[:3].lower(), "")) if m[:3].lower() in months else ""
    if not y:
        md = _txt(el.find("MedlineDate"))
        y = md[:4] if md[:4].isdigit() else ""
    parts = [y] + ([m.zfill(2)] if m else []) + ([d.zfill(2)] if m and d else [])
    return "-".join(parts) if y else None


def pubmed(pid, pmid):
    body = net.get(pid, f"pubmed_{pmid}", f"{EUTILS}efetch.fcgi?db=pubmed&id={pmid}&retmode=xml", ext="xml")
    if not body:
        return None
    root = ET.fromstring(body)
    art = root.find(".//Article")
    abstract = " ".join(
        ((a.get("Label") + ": ") if a.get("Label") else "") + _txt(a) for a in root.findall(".//Abstract/AbstractText"))
    hist = {p.get("PubStatus"): _pubmed_date(p) for p in root.findall(".//PubmedData/History/PubMedPubDate")}
    ids = {i.get("IdType"): _txt(i) for i in root.findall(".//PubmedData/ArticleIdList/ArticleId")}
    elec = [a for a in root.findall(".//Article/ArticleDate") if a.get("DateType") == "Electronic"]
    return {
        "pmid": pmid,
        "title": _txt(art.find("ArticleTitle")) if art is not None else "",
        "journal": _txt(root.find(".//Journal/Title")),
        "abstract": abstract,
        "article_date_electronic": _pubmed_date(elec[0]) if elec else None,
        "journal_issue_date": _pubmed_date(root.find(".//Journal/JournalIssue/PubDate")),
        "history": {k: v for k, v in hist.items() if k in ("received", "accepted", "entrez", "pubmed", "revised")},
        "doi": ids.get("doi"),
        "pmcid": ids.get("pmc"),
        "databank_ids": sorted(set(_txt(a) for a in root.findall(".//DataBankList//AccessionNumber"))),
    }


def _norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", (s or "").lower())).strip()


def crossref_online(pid, doi):
    if not doi:
        return None
    j = net.get_json(pid, "crossref_" + doi, "https://api.crossref.org/works/" + q(doi))
    msg = (j or {}).get("message", {})
    for k in ("published-online",):
        parts = (msg.get(k) or {}).get("date-parts", [[None]])[0]
        if parts and parts[0]:
            return "-".join([str(parts[0])] + [str(x).zfill(2) for x in parts[1:]]), k
    return None


def find_pmid(pid, title):
    """Corpus titles are truncated at 90 characters: search on the complete words, then keep the hit whose
    title prefix best matches (difflib ratio >= 0.85). Returns (pmid, match_score)."""
    import difflib
    words = _norm(title).split()
    if len(title) >= 85:
        words = words[:-1]                      # last word may be cut off
    key = " ".join(words)
    qwords = [w for w in re.sub(r"[^\w\s'-]", " ", title).split() if "'" not in w and "’" not in w]
    qwords = _norm(" ".join(qwords[:-1] if len(title) >= 85 else qwords)).split()
    cands = {}
    for tag, ws in (("epmc_title_search", qwords), ("epmc_title_search_short", qwords[:6])):
        tq = q(" AND ".join(f"TITLE:{w}" for w in ws if len(w) > 2))
        j = net.get_json(pid, tag, f"{EPMC}search?query={tq}&format=json&resultType=lite&pageSize=25")
        for h in (j or {}).get("resultList", {}).get("result", []):
            if h.get("pmid"):
                cands[h["pmid"]] = h.get("title", "")
        if cands:
            break
    best = (None, 0.0)
    for pmid, ht in cands.items():
        score = difflib.SequenceMatcher(None, key, _norm(ht)[:len(key)]).ratio()
        if score > best[1]:
            best = (pmid, score)
    return best if best[1] >= 0.85 else (None, best[1])


# ------------------------------------------------------------------------------------- full text
def fulltext_snippets(pid, pmcid, limit=9000):
    if not pmcid:
        return [], "no PMCID"
    body = net.get(pid, f"epmc_fulltext_{pmcid}", f"{EPMC}{pmcid}/fullTextXML", ext="xml")
    if not body:
        return [], f"{pmcid}: full text not available from Europe PMC (not in open-access subset)"
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        return [], f"{pmcid}: unparsable XML"
    out, seen, total = [], set(), 0
    sections = list(root.iter("sec")) + list(root.iter("fn")) + list(root.iter("ack"))
    for sec in sections:
        title = _txt(sec.find("title"))
        for p in sec.findall("p"):
            text = re.sub(r"\s+", " ", _txt(p))
            for s in re.split(r"(?<=[.;])\s+(?=[A-Z(])", text):
                if len(s) < 25 or s in seen:
                    continue
                if KEY_SENT.search(s) and (DATE_HINT.search(s) or re.search(r"approv|ethic|IRB|exempt|FDA|510|NCT", s, re.I)):
                    seen.add(s)
                    snip = f"[{title or 'section'}] {s}"
                    total += len(snip)
                    if total > limit:
                        return out, f"{pmcid}: open-access full text (snippets truncated at {limit} chars)"
                    out.append(snip)
    return out, f"{pmcid}: open-access full text"


# ------------------------------------------------------------------------------------- registry
def ct_record(pid, nct):
    j = net.get_json(pid, f"ctgov_{nct}", f"{CTGOV}/{nct}")
    if not j:
        return None
    ps = j.get("protocolSection", {})
    st, de, idm = ps.get("statusModule", {}), ps.get("designModule", {}), ps.get("identificationModule", {})
    return {
        "nct": nct,
        "brief_title": idm.get("briefTitle"),
        "first_submitted": st.get("studyFirstSubmitDate"),
        "first_posted": (st.get("studyFirstPostDateStruct") or {}).get("date"),
        "start": (st.get("startDateStruct") or {}).get("date"),
        "start_type": (st.get("startDateStruct") or {}).get("type"),
        "primary_completion": (st.get("primaryCompletionDateStruct") or {}).get("date"),
        "primary_completion_type": (st.get("primaryCompletionDateStruct") or {}).get("type"),
        "completion": (st.get("completionDateStruct") or {}).get("date"),
        "completion_type": (st.get("completionDateStruct") or {}).get("type"),
        "overall_status": st.get("overallStatus"),
        "study_type": de.get("studyType"),
        "allocation": (de.get("designInfo") or {}).get("allocation"),
        "intervention_model": (de.get("designInfo") or {}).get("interventionModel"),
        "sponsor": ((ps.get("sponsorCollaboratorsModule") or {}).get("leadSponsor") or {}).get("name"),
        "interventions": [i.get("name") for i in (ps.get("armsInterventionsModule") or {}).get("interventions", [])][:6],
        "description_snippets": _desc_snips(ps),
    }


def _desc_snips(ps, limit=2500):
    d = ps.get("descriptionModule") or {}
    text = re.sub(r"\s+", " ", (d.get("briefSummary") or "") + " " + (d.get("detailedDescription") or ""))
    out, total = [], 0
    for s in re.split(r"(?<=[.;])\s+(?=[A-Z(])", text):
        if KEY_SENT.search(s) and len(s) > 25:
            total += len(s)
            if total > limit:
                break
            out.append(s)
    return out


def ct_search(pid, term, sponsor=None):
    url = f"{CTGOV}?query.term={q(chr(34) + term + chr(34))}&pageSize=25"
    tag = f"ctgov_search_q_{term}"
    if sponsor:
        url += f"&query.spons={q(sponsor)}"
        tag += f"_spons_{sponsor}"
    j = net.get_json(pid, tag, url)
    out = []
    for s in (j or {}).get("studies", []):
        ps = s.get("protocolSection", {})
        st = ps.get("statusModule", {})
        out.append({"nct": ps.get("identificationModule", {}).get("nctId"),
                    "title": ps.get("identificationModule", {}).get("briefTitle"),
                    "start": (st.get("startDateStruct") or {}).get("date"),
                    "start_type": (st.get("startDateStruct") or {}).get("type"),
                    "status": st.get("overallStatus"),
                    "sponsor": ((ps.get("sponsorCollaboratorsModule") or {}).get("leadSponsor") or {}).get("name")})
    return out


# ------------------------------------------------------------------------------------------ FDA
def fda_510k(pid, term):
    sq = q('device_name:"' + term + '"')
    url = f"{FDA510K}?search={sq}&limit=50"
    j = net.get_json(pid, f"openfda_510k_{term}", url)
    out = []
    for r in (j or {}).get("results", []):
        out.append({"k_number": r.get("k_number"), "decision_date": r.get("decision_date"),
                    "date_received": r.get("date_received"), "device_name": r.get("device_name"),
                    "applicant": r.get("applicant"), "decision": r.get("decision_description")})
    return sorted(out, key=lambda r: r.get("decision_date") or "")


# ------------------------------------------------------------------------------- later papers
def later_papers(pid, term, after_year, exclude_pmid):
    query = f'"{term}" AND PUB_YEAR:[{after_year} TO 2026]'
    j = net.get_json(pid, f"epmc_later_{term}", f"{EPMC}search?query={q(query)}&format=json&resultType=core&pageSize=15&sort={q('P_PDATE_D asc')}")
    out = []
    for r in (j or {}).get("resultList", {}).get("result", []):
        if r.get("pmid") == exclude_pmid:
            continue
        out.append({"pmid": r.get("pmid"), "pmcid": r.get("pmcid"), "title": r.get("title"),
                    "first_publication_date": r.get("firstPublicationDate"),
                    "abstract_start": re.sub(r"<[^>]+>|\s+", " ", r.get("abstractText") or "")[:420]})
    return out[:10]


# --------------------------------------------------------------------------------- search terms
TERMS_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["terms"],
    "properties": {"terms": {"type": "array", "items": {"type": "string"}, "maxItems": 3}},
}


def search_terms(pid, paper, abstract, cfg):
    """1-3 short product/tool names to search registries, FDA and later literature (cached per paper)."""
    cache = net.RAW / pid / "search_terms.json"
    if cache.exists():
        return json.loads(cache.read_text())["terms"]
    prompt = (
        "Give 1 to 3 short search strings that name the specific AI tool evaluated in this study, as it would appear in "
        "FDA device names, trial registries or later papers (e.g. product name, model name). No generic words like "
        "'machine learning' or 'algorithm' alone; each string 1-4 words.\n\n"
        f"Tool (from corpus): {paper['tool']}\nTitle: {paper['title']}\nAbstract: {abstract[:2500]}")
    res, usage = call_json(cfg["search_term_model"], prompt, TERMS_SCHEMA, "search_terms", effort="low")
    terms = [t.strip() for t in res.get("terms", []) if 2 < len(t.strip()) < 60][:3]
    cache.write_text(json.dumps({"terms": terms, "model": cfg["search_term_model"], "usage": usage}, indent=2))
    return terms


# ------------------------------------------------------------------------------------- bundle
def build_bundle(paper, cfg):
    pid = paper["paper_id"]
    regs = NCT.findall(paper.get("registry") or "")
    pmid, match = find_pmid(pid, paper["title"])
    pm = pubmed(pid, pmid) if pmid else None
    if pm:
        regs += [d for d in pm["databank_ids"] if NCT.fullmatch(d)]
        pm["crossref_online"] = crossref_online(pid, pm.get("doi"))
    snippets, ft_note = fulltext_snippets(pid, (pm or {}).get("pmcid"))
    for s in snippets:
        regs += NCT.findall(s)
    regs = list(dict.fromkeys(regs))
    registries = []
    for i, nct in enumerate(regs[:6]):
        rec = ct_record(pid, nct)
        if rec:
            rec["role"] = "listed for this paper" if i == 0 else "also linked"
            registries.append(rec)
    terms = search_terms(pid, paper, (pm or {}).get("abstract", ""), cfg) if pm else []
    year = int(((pm or {}).get("article_date_electronic") or (pm or {}).get("journal_issue_date") or "2000")[:4])
    follow, fda, later = [], [], []
    sponsors = list(dict.fromkeys(r.get("sponsor") for r in registries if r.get("sponsor")))[:1]
    for t in terms:
        follow += [s for s in ct_search(pid, t) if s["nct"] not in regs]
        for sp in sponsors:
            follow += [s for s in ct_search(pid, " ".join(t.split()[:3]).replace('"', ""), sp) if s["nct"] not in regs]
        fda += fda_510k(pid, t)
        later += later_papers(pid, t, year - 1, pmid)
    dedup = lambda xs, k: list({x[k]: x for x in xs if x.get(k)}.values())
    return {
        "paper_id": pid, "title": paper["title"], "tool": paper["tool"], "search_terms": terms,
        "pubmed_title_match": round(match, 3),
        "pubmed": pm, "fulltext_note": ft_note, "fulltext_snippets": snippets,
        "registries": registries,
        "followon_registry_candidates": sorted(dedup(follow, "nct"), key=lambda s: s.get("start") or "")[:15],
        "fda_510k_candidates": sorted(dedup(fda, "k_number"), key=lambda r: r.get("decision_date") or "")[:20],
        "later_paper_candidates": sorted(dedup(later, "title"), key=lambda r: r.get("first_publication_date") or "")[:12],
    }
