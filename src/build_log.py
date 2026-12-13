"""Rank event candidates by the codebook's source-precedence rule and load
the A3 event log (object, event, event_object) into SQLite."""
import csv
import sqlite3
from pathlib import Path

from .extract import Extraction

ROOT = Path(__file__).resolve().parents[1]

# Mirrors docs/codebook.md §2. Earlier in the list = higher precedence.
PRECEDENCE = {
    "develop_validate": ["publication date of development/validation paper",
                         "supplement states model was trained and validated; no date given",
                         "results paper states the tool was developed; no date given"],
    "review": ["IRB approval date stated in paper"],
    "deploy_start": ["trial period start stated in paper", "registry actual study start date"],
    "evaluation_end": ["trial period end stated in paper", "registry actual primary completion",
                       "registry actual study completion"],
    "disseminate": ["journal e-publication date", "Europe PMC first publication date",
                    "registry results first posted"],
    "register": ["registry first submitted date", "registry first posted date"],
    # reassess: earliest dated record wins (see rank_candidates)
}

STATUS_ORDER = {"D": 0, "u": 1, "-": 2}


def rank_candidates(events):
    groups = {}
    for e in events:
        groups.setdefault((e["cycle_id"], e["event_type"]), []).append(e)
    for (_, etype), cands in groups.items():
        if etype == "reassess":
            key = lambda e: (STATUS_ORDER[e["status"]], e["date_point"] or "9999")
        else:
            order = PRECEDENCE[etype]
            key = lambda e: (STATUS_ORDER[e["status"]], order.index(e["date_basis"]))
        for i, e in enumerate(sorted(cands, key=key), 1):
            e["candidate_rank"] = i
    return events


def build(ex: Extraction, db_path: Path) -> sqlite3.Connection:
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript((ROOT / "schema" / "learning_cycle_schema.sql").read_text())
    obj_cols = ["object_id", "cycle_id", "object_type", "label", "external_id", "attributes"]
    con.executemany(f"INSERT INTO object VALUES ({','.join('?' * len(obj_cols))})",
                    [[o[c] for c in obj_cols] for o in ex.objects.values()])
    ev_cols = ["event_id", "cycle_id", "event_type", "candidate_rank", "status", "date_point",
               "date_lo", "date_hi", "precision", "outcome", "source_id", "source_kind",
               "date_basis", "evidence"]
    rank_candidates(ex.events)
    con.executemany(f"INSERT INTO event ({','.join(ev_cols)}) VALUES ({','.join('?' * len(ev_cols))})",
                    [[e[c] for c in ev_cols] for e in ex.events])
    con.executemany("INSERT OR IGNORE INTO event_object VALUES (?,?,?)", ex.links)
    con.commit()
    return con


def export_tables(con: sqlite3.Connection, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    order = {"object": "object_type, object_id",
             "event": "cycle_id, event_type, candidate_rank",
             "event_object": "event_id, object_id"}
    for table, by in order.items():
        cur = con.execute(f"SELECT * FROM {table} ORDER BY {by}")
        with (out_dir / f"{table}.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow([d[0] for d in cur.description])
            w.writerows(cur.fetchall())
