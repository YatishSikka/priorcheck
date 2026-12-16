"""Gemini client (REST, no SDK): JSON-mode calls with retries, an on-disk cache, and a call log.

Every call records the model requested, the model version Google reports, tokens and latency, so the exact
configuration of each run can be documented. Responses are cached by a hash of (model, prompt) so a re-run of the
same audit gives the same answer and costs nothing.
"""
import hashlib
import http.client
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODEL = os.environ.get("PRIORCHECK_MODEL", "gemini-3.6-flash")
CACHE = ROOT / "data/cache/llm"
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def _key():
    if os.environ.get("GEMINI_API_KEY"):
        return os.environ["GEMINI_API_KEY"]
    env = ROOT / ".env"
    for line in env.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("GEMINI_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError("GEMINI_API_KEY not found in environment or .env")


class LLM:
    def __init__(self, log_path, model=MODEL):
        self.model = model
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        CACHE.mkdir(parents=True, exist_ok=True)

    def json(self, step, system, prompt, max_tries=8):
        """Ask for a JSON object; returns the parsed object."""
        h = hashlib.sha256(json.dumps([self.model, system, prompt]).encode()).hexdigest()[:24]
        cpath = CACHE / f"{h}.json"
        if cpath.exists():
            rec = json.loads(cpath.read_text(encoding="utf-8"))
            self._log(dict(step=step, cached=True, **{k: rec[k] for k in ("model", "model_version", "tokens")}))
            return rec["output"]
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
        }
        req = urllib.request.Request(URL.format(model=self.model), data=json.dumps(body).encode(),
                                     headers={"x-goog-api-key": _key(), "Content-Type": "application/json"})
        for attempt in range(max_tries):
            t0 = time.time()
            try:
                with urllib.request.urlopen(req, timeout=240) as r:
                    d = json.load(r)
                text = "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"]
                               if not p.get("thought"))
                out = _parse_json(text)
                rec = dict(model=self.model, model_version=d.get("modelVersion"),
                           tokens=d.get("usageMetadata", {}), output=out)
                cpath.write_text(json.dumps(rec, indent=1), encoding="utf-8")
                self._log(dict(step=step, cached=False, model=self.model, model_version=rec["model_version"],
                               tokens=rec["tokens"], seconds=round(time.time() - t0, 1)))
                return out
            except urllib.error.HTTPError as e:
                msg = e.read().decode("utf-8", "replace")
                if e.code in (429, 500, 503):
                    m = re.search(r'"retryDelay":\s*"(\d+)', msg)
                    wait = int(m.group(1)) + 2 if m else 10 * (attempt + 1)
                    print(f"  [{step}] HTTP {e.code}, waiting {wait}s", flush=True)
                    time.sleep(min(wait, 90))
                    continue
                raise RuntimeError(f"Gemini HTTP {e.code}: {msg[:300]}")
            except (TimeoutError, OSError, ValueError, KeyError, http.client.HTTPException) as e:
                print(f"  [{step}] {type(e).__name__}: retrying", flush=True)
                time.sleep(10 * (attempt + 1))
        raise RuntimeError(f"Gemini call failed after {max_tries} tries ({step})")

    def _log(self, rec):
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(time=time.strftime("%Y-%m-%dT%H:%M:%S"), **rec)) + "\n")


def _parse_json(text):
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    return json.loads(text)
