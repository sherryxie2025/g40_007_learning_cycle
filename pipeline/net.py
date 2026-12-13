"""Cached HTTP GET for public records. Every response is saved under data/raw/<paper_id>/ and
logged in data/raw/MANIFEST_29.csv with URL, access time (UTC), HTTP status and SHA-256."""
import csv
import hashlib
import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
MANIFEST = RAW / "MANIFEST_29.csv"
UA = "SYSEN5620-learning-cycle-pipeline/1.0 (course project; public records only)"
_last = {"t": 0.0}


def _safe(name):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)[:120]


def get(paper_id, tag, url, refresh=False, ext="json"):
    """Return the body text of url, from cache when present. None on failure (logged)."""
    folder = RAW / paper_id
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{_safe(tag)}.{ext}"
    if path.exists() and not refresh:
        return path.read_text(encoding="utf-8", errors="replace")
    wait = 0.4 - (time.time() - _last["t"])
    if wait > 0:
        time.sleep(wait)
    status, body = None, None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=40) as r:
                status, body = r.status, r.read().decode("utf-8", errors="replace")
            break
        except urllib.error.HTTPError as e:
            status = e.code
            if e.code in (429, 500, 502, 503):
                time.sleep(2 * (attempt + 1))
                continue
            break
        except Exception:  # network error
            status = "error"
            time.sleep(2 * (attempt + 1))
    _last["t"] = time.time()
    new = not MANIFEST.exists()
    with MANIFEST.open("a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["paper_id", "tag", "url", "accessed_utc", "http_status", "sha256", "file"])
        sha = hashlib.sha256(body.encode()).hexdigest() if body else ""
        w.writerow([paper_id, tag, url, datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    status, sha, str(path.relative_to(ROOT)) if body else ""])
    if body is None or status != 200:
        return None
    path.write_text(body, encoding="utf-8")
    return body


def get_json(paper_id, tag, url, refresh=False):
    body = get(paper_id, tag, url, refresh)
    if body is None:
        return None
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return None
