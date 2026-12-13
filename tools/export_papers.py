"""Export the pipeline's only corpus input: paper_id, title, tool, registry for the 29 US rows.

First-pass values (dates, status codes, indicators) are deliberately NOT exported: the pipeline must
reconstruct each cycle from public records, not from the untrusted first pass.
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from draw_dev_set import read_xlsx_rows, CORPUS, ROOT  # noqa: E402

rows = [r for r in read_xlsx_rows(CORPUS) if r.get("country") == "USA"]
papers = [{k: r[k] for k in ("paper_id", "title", "tool", "registry")} for r in rows]
(ROOT / "config" / "papers.json").write_text(json.dumps(papers, indent=2, ensure_ascii=False) + "\n")
print(len(papers), "papers ->", ROOT / "config" / "papers.json")
