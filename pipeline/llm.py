"""OpenAI Responses API client (stdlib only) with strict JSON-schema output.

The API key is read at run time from the environment (OPENAI_API_KEY) or from ~/.config/openai_api_key.txt.
It is never written to the repository. Token usage of every call is appended to outputs/llm_usage.csv.
"""
import csv
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
USAGE = ROOT / "outputs" / "llm_usage.csv"
KEY_FILE = Path.home() / ".config" / "openai_api_key.txt"
URL = "https://api.openai.com/v1/responses"


def _key():
    k = os.environ.get("OPENAI_API_KEY") or (KEY_FILE.read_text().strip() if KEY_FILE.exists() else "")
    if not k:
        raise SystemExit(f"No API key: set OPENAI_API_KEY or put the key in {KEY_FILE}")
    return k


def call_json(model, prompt, schema, name, effort="medium", system=None, tag=""):
    body = {
        "model": model,
        "input": ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}],
        "reasoning": {"effort": effort},
        "text": {"format": {"type": "json_schema", "name": name, "schema": schema, "strict": True}},
    }
    data = json.dumps(body).encode()
    last = None
    for attempt in range(5):
        req = urllib.request.Request(URL, data=data, headers={"Authorization": "Bearer " + _key(),
                                                              "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                resp = json.load(r)
            break
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}: {e.read().decode()[:400]}"
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(5 * (attempt + 1))
                continue
            raise RuntimeError(last)
        except Exception as e:  # timeout / network
            last = repr(e)
            time.sleep(5 * (attempt + 1))
    else:
        raise RuntimeError(f"LLM call failed after retries: {last}")
    text = "".join(c.get("text", "") for o in resp.get("output", []) if o.get("type") == "message"
                   for c in o.get("content", []) if c.get("type") == "output_text")
    usage = resp.get("usage", {})
    USAGE.parent.mkdir(exist_ok=True)
    new = not USAGE.exists()
    with USAGE.open("a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["utc", "tag", "schema", "model_requested", "model_served", "input_tokens", "output_tokens", "reasoning_tokens"])
        w.writerow([datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), tag, name, model, resp.get("model"),
                    usage.get("input_tokens"), usage.get("output_tokens"),
                    (usage.get("output_tokens_details") or {}).get("reasoning_tokens")])
    return json.loads(text), {"model_served": resp.get("model"), **{k: usage.get(k) for k in ("input_tokens", "output_tokens")}}
