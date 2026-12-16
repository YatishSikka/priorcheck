"""Extract randomized interventional Phase 2/3 trials with posted results from the ClinicalTrials.gov bulk snapshot.

Input : data/raw/ctg-studies.json.zip   (one JSON file per study)
Output: data/derived/rct_p23_results.jsonl  (one study per line; adverse-event module dropped to save space)
"""
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/raw/ctg-studies.json.zip"
OUT = ROOT / "data/derived/rct_p23_results.jsonl"


def keep(study):
    ps = study.get("protocolSection", {})
    design = ps.get("designModule", {})
    phases = set(design.get("phases") or [])
    return (study.get("hasResults")
            and design.get("studyType") == "INTERVENTIONAL"
            and (design.get("designInfo") or {}).get("allocation") == "RANDOMIZED"
            and phases & {"PHASE2", "PHASE3"})


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    n = Counter()
    with zipfile.ZipFile(SRC) as z, open(OUT, "w", encoding="utf-8") as out:
        for name in z.namelist():
            if not name.endswith(".json"):
                continue
            n["studies"] += 1
            study = json.loads(z.read(name))
            if not keep(study):
                continue
            (study.get("resultsSection") or {}).pop("adverseEventsModule", None)
            out.write(json.dumps(study) + "\n")
            phases = tuple(sorted(study["protocolSection"]["designModule"].get("phases") or []))
            n["kept"] += 1
            n["/".join(phases)] += 1
            if n["studies"] % 50000 == 0:
                print(n["studies"], "scanned", n["kept"], "kept", file=sys.stderr)
    print(json.dumps(n, indent=1))


if __name__ == "__main__":
    main()
