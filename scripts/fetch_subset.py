"""Fetch randomized interventional Phase 2/3 trials with posted results directly from the ClinicalTrials.gov API v2
(same record format as the bulk snapshot; adverse events omitted). Faster than waiting for the full snapshot.

Output: data/derived/rct_p23_results.jsonl
"""
import gzip
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/derived/rct_p23_results.jsonl"
BASE = "https://clinicaltrials.gov/api/v2/studies"
QUERY = ("AREA[Phase](PHASE2 OR PHASE3) AND AREA[HasResults]true AND AREA[DesignAllocation]RANDOMIZED "
         "AND AREA[StudyType]INTERVENTIONAL")
FIELDS = ("protocolSection,derivedSection,hasResults,OutcomeMeasuresModule,ParticipantFlowModule,"
          "BaselineCharacteristicsModule")


def get(url):
    req = urllib.request.Request(url, headers={"Accept-Encoding": "gzip", "User-Agent": "priorcheck-research"})
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                raw = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                return json.loads(raw)
        except Exception as e:
            print("retry", attempt, e, file=sys.stderr)
            time.sleep(5 * (attempt + 1))
    raise SystemExit("failed: " + url)


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    token, n = None, 0
    with open(OUT, "w", encoding="utf-8") as out:
        while True:
            params = {"filter.advanced": QUERY, "fields": FIELDS, "pageSize": "500", "format": "json"}
            if token:
                params["pageToken"] = token
            d = get(BASE + "?" + urllib.parse.urlencode(params))
            for s in d.get("studies", []):
                out.write(json.dumps(s) + "\n")
            n += len(d.get("studies", []))
            print(n, file=sys.stderr, flush=True)
            token = d.get("nextPageToken")
            if not token:
                break
    print("done", n)


if __name__ == "__main__":
    main()
