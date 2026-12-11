"""One-off export of the course spreadsheets into plain CSV (needs openpyxl).

The pipeline itself only reads the CSVs, so it runs on the Python standard library.
Usage: python tools/export_inputs.py <Final_Project_export dir>
"""
import csv
import datetime as dt
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
CASE = "G40_007"


def cell(v):
    if isinstance(v, dt.datetime):
        return v.date().isoformat()
    return "" if v is None else str(v)


def main(src_dir):
    src = Path(src_dir)
    # First-pass corpus row (read-only source; we copy only our case row).
    ws = openpyxl.load_workbook(src / "AI_deployment_corpus_test.xlsx", read_only=True).active
    rows = list(ws.iter_rows(values_only=True))
    header, data = rows[0], [r for r in rows[1:] if r[0] == CASE]
    out = ROOT / "data/first_pass/G40_007_first_pass.csv"
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["field", "value"])
        for k, v in zip(header, data[0]):
            w.writerow([k, cell(v)])
    # Verification tab with the two reviewers' values (the expert reference).
    ws = openpyxl.load_workbook(src / "G40_007.xlsx", read_only=True).active
    rows = list(ws.iter_rows(values_only=True))
    keep = ["paper_id", "step", "sheet_value", "reviewer1_value", "reviewer2_value",
            "your_source", "your_date_basis", "match", "notes", "log time"]
    idx = [rows[0].index(k) for k in keep]
    out = ROOT / "data/reference/G40_007_verification_tab.csv"
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow([k.replace(" ", "_") for k in keep])
        for r in rows[1:]:
            if r[0]:
                w.writerow([cell(r[i]) for i in idx])


if __name__ == "__main__":
    main(sys.argv[1])
