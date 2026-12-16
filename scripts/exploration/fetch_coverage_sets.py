"""Download ClinicalTrials.gov API v2 records for an advanced-filter query. Usage: fetch.py "<filter.advanced>" out.json"""
import json, sys, time, urllib.parse, urllib.request

BASE = "https://clinicaltrials.gov/api/v2/studies"
FIELDS = ",".join(["NCTId", "BriefTitle", "Phase", "Condition", "ConditionBrowseModule", "LeadSponsorClass",
                   "StartDate", "PrimaryCompletionDate", "ResultsFirstPostDate", "PrimaryOutcomeMeasure",
                   "ArmsInterventionsModule", "OverallStatus"])

def fetch(query, out):
    rows, token = [], None
    while True:
        params = {"filter.advanced": query, "fields": FIELDS, "pageSize": "1000", "format": "json"}
        if token:
            params["pageToken"] = token
        url = BASE + "?" + urllib.parse.urlencode(params)
        for attempt in range(5):
            try:
                with urllib.request.urlopen(url, timeout=90) as r:
                    d = json.load(r)
                break
            except Exception as e:
                print("retry", e, file=sys.stderr); time.sleep(3 * (attempt + 1))
        else:
            raise SystemExit("failed")
        rows.extend(d.get("studies", []))
        token = d.get("nextPageToken")
        print(out, len(rows), file=sys.stderr)
        if not token:
            break
    json.dump(rows, open(out, "w", encoding="utf-8"))

if __name__ == "__main__":
    fetch(sys.argv[1], sys.argv[2])
