"""Run the query library in queries/indicators.sql against the event log."""
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_queries(path=ROOT / "queries" / "indicators.sql"):
    text = path.read_text()
    blocks = re.split(r"^-- name: (\w+)\s*$", text, flags=re.M)
    return {blocks[i]: blocks[i + 1].strip() for i in range(1, len(blocks), 2)}


def run_query(con: sqlite3.Connection, sql: str):
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def run_all(con: sqlite3.Connection):
    return {name: run_query(con, sql) for name, sql in load_queries().items()}
