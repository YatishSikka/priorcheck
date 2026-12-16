"""Download randomized Phase 2 and Phase 3 trials with posted results from ClinicalTrials.gov API v2."""
import json, sys, time, urllib.parse, urllib.request

BASE = "https://clinicaltrials.gov/api/v2/studies"
FIELDS = ",".join([
    "NCTId", "BriefTitle", "Phase", "Condition", "InterventionName", "InterventionType",
    "LeadSponsorName", "LeadSponsorClass", "StartDate", "PrimaryCompletionDate",
    "PrimaryOutcomeMeasure", "PrimaryOutcomeTimeFrame", "EnrollmentCount", "OverallStatus", "ArmsInterventionsModule",
])


def fetch(phase, out):
    rows, token = [], None
    while True:
        params = {
            "filter.advanced": f"AREA[Phase]{phase} AND AREA[HasResults]true AND AREA[DesignAllocation]RANDOMIZED",
            "fields": FIELDS, "pageSize": "1000", "format": "json",
        }
        if token:
            params["pageToken"] = token
        url = BASE + "?" + urllib.parse.urlencode(params)
        for attempt in range(5):
            try:
                with urllib.request.urlopen(url, timeout=60) as r:
                    d = json.load(r)
                break
            except Exception as e:  # retry transient errors
                print("retry", e, file=sys.stderr); time.sleep(2 * (attempt + 1))
        else:
            raise SystemExit("failed")
        rows.extend(d.get("studies", []))
        token = d.get("nextPageToken")
        print(phase, len(rows), file=sys.stderr)
        if not token:
            break
    with open(out, "w", encoding="utf-8") as f:
        json.dump(rows, f)


if __name__ == "__main__":
    fetch(sys.argv[1], sys.argv[2])
