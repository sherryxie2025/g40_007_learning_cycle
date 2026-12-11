"""Download the public records listed in config/sources.json and keep a
SHA-256 manifest, so a rerun can tell whether a source changed."""
import csv
import datetime as dt
import hashlib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
MANIFEST = RAW / "MANIFEST.csv"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fetch_all(cfg):
    rows = []
    for s in cfg["sources"]:
        dest = RAW / s["file"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(s["url"], headers={"User-Agent": "lhs-course-project/1.0"})
        with urllib.request.urlopen(req, timeout=90) as r:
            dest.write_bytes(r.read())
        rows.append(s)
    write_manifest(cfg, retrieved=dt.date.today().isoformat())


def write_manifest(cfg, retrieved=None):
    with MANIFEST.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["source_id", "file", "sha256", "bytes", "retrieved", "url"])
        for s in cfg["sources"]:
            p = RAW / s["file"]
            w.writerow([s["source_id"], s["file"], sha256(p), p.stat().st_size,
                        retrieved or cfg["retrieved"], s["url"]])


def verify_manifest():
    if not MANIFEST.exists():
        return ["MANIFEST.csv missing"]
    bad = []
    for r in csv.DictReader(MANIFEST.read_text().splitlines()):
        p = RAW / r["file"]
        if not p.exists():
            bad.append(f"{r['file']}: missing")
        elif sha256(p) != r["sha256"]:
            bad.append(f"{r['file']}: hash changed")
    return bad
