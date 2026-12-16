"""Filter candidate P2->P3 pairs: placebo-controlled in both, same primary endpoint, usable posted results."""
import json, os, re, sys, time, urllib.request
from collections import Counter

D = sys.argv[1]
pairs = json.load(open(f"{D}/pairs_strict.json"))
studies = {}
for fn in ("p2a.json", "p3a.json"):
    for s in json.load(open(f"{D}/{fn}", encoding="utf-8")):
        studies[s["protocolSection"]["identificationModule"]["nctId"]] = s

# endpoint families: regex on primary outcome title (protocol section)
FAMILIES = {
    "hba1c": r"hba1c|a1c|glycosylated ha?emoglobin|glycated ha?emoglobin",
    "ldl": r"\bldl",
    "body_weight": r"body weight|weight loss|percent change in weight|change in weight",
    "fev1": r"fev1|forced expiratory volume",
    "acr20": r"acr ?20",
    "acr50": r"acr ?50",
    "das28": r"das ?28",
    "pasi": r"pasi",
    "easi": r"\beasi\b",
    "iga": r"investigator'?s global assessment|\biga\b|\bpga\b",
    "svr": r"sustained vi(ral|rologic) response|\bsvr",
    "blood_pressure": r"blood pressure|sbp|dbp",
    "migraine_days": r"migraine.*days|monthly migraine",
    "seizure": r"seizure",
    "fpg": r"fasting plasma glucose|\bfpg\b",
    "egfr_uacr": r"\buacr\b|albumin.?to.?creatinine",
    "hemoglobin": r"\bha?emoglobin\b(?!.*a1c)",
    "pain": r"pain intensity|pain score|\bnrs\b|\bvas\b",
    "madrs_hamd": r"madrs|ham-?d|hamd",
    "panss": r"panss",
    "ipss": r"\bipss\b|prostate symptom",
    "orr": r"objective response|overall response rate|\borr\b",
    "pfs": r"progression.?free survival|\bpfs\b",
    "os": r"overall survival",
    "uc_remission": r"clinical remission",
    "testosterone": r"testosterone",
    "bmd": r"bone mineral density|\bbmd\b",
    "triglycerides": r"triglyceride",
    "exacerbation": r"exacerbation",
    "ae_safety": r"adverse event|\btea?es?\b|safety",
}
FAM_RX = {k: re.compile(v, re.I) for k, v in FAMILIES.items()}


def prot(nct):
    return studies[nct]["protocolSection"]


def primary_titles(nct):
    po = prot(nct).get("outcomesModule", {}).get("primaryOutcomes", []) or []
    return [p.get("measure", "") for p in po]


def families(nct):
    fams = set()
    for t in primary_titles(nct)[:1]:  # first-listed primary outcome = main endpoint
        for k, rx in FAM_RX.items():
            if rx.search(t):
                fams.add(k)
    return fams


def has_placebo(nct):
    ags = prot(nct).get("armsInterventionsModule", {}).get("armGroups", []) or []
    return any(a.get("type") in ("PLACEBO_COMPARATOR", "SHAM_COMPARATOR") for a in ags)


def therapeutic_area(nct):
    c = " ".join(prot(nct).get("conditionsModule", {}).get("conditions", []) or []).lower()
    for area, rx in [("diabetes/metabolic", r"diabet|obes|lipid|cholesterol|hypercholest"),
                     ("oncology", r"cancer|carcinoma|tumou?r|lymphoma|leuk|myeloma|melanoma|neoplas"),
                     ("respiratory", r"asthma|copd|pulmonary"),
                     ("immunology/derm", r"arthritis|psoria|lupus|crohn|colitis|dermatitis|eczema"),
                     ("neuro/psych", r"alzheim|parkinson|schizo|depress|epilep|migraine|seizure"),
                     ("infectious", r"hiv|hepatitis|infect|influenza|vaccin"),
                     ("cardiovascular", r"heart|cardi|hypertens")]:
        if re.search(rx, c):
            return area
    return "other"


stage = Counter()
kept = []
for p2, p3 in pairs:
    stage["candidates"] += 1
    if not (has_placebo(p2) and has_placebo(p3)):
        continue
    stage["placebo_both"] += 1
    f2, f3 = families(p2), families(p3)
    common = (f2 & f3) - {"ae_safety"}
    if not common:
        continue
    stage["placebo_both_same_endpoint"] += 1
    kept.append((p2, p3, sorted(common)[0]))

# fetch posted results for kept pairs (cached on disk)
CACHE = f"{D}/results_cache"
os.makedirs(CACHE, exist_ok=True)


def results(nct):
    fp = f"{CACHE}/{nct}.json"
    if os.path.exists(fp):
        return json.load(open(fp, encoding="utf-8"))
    url = f"https://clinicaltrials.gov/api/v2/studies/{nct}?fields=NCTId,OutcomeMeasuresModule"
    for a in range(4):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                d = json.load(r)
            json.dump(d, open(fp, "w", encoding="utf-8"))
            return d
        except Exception:
            time.sleep(2 * (a + 1))
    return {}


def usable(nct):
    """Primary outcome has values for >=2 groups and either a dispersion measure or a posted between-group estimate."""
    oms = (results(nct).get("resultsSection", {}).get("outcomeMeasures", None))
    if oms is None:
        oms = (results(nct).get("resultsSection", {}).get("outcomeMeasuresModule", {}) or {}).get("outcomeMeasures", [])
    prim = [o for o in oms if o.get("type") == "PRIMARY"]
    if not prim:
        return False, False
    o = prim[0]
    groups = {m.get("groupId") for c in o.get("classes", []) or [] for cat in c.get("categories", []) or []
              for m in cat.get("measurements", []) or [] if m.get("value") not in (None, "", "NA")}
    disp = bool(o.get("dispersionType")) or o.get("paramType") in ("COUNT_OF_PARTICIPANTS", "NUMBER")
    est = any(a.get("paramValue") for a in o.get("analyses", []) or [])
    return len(groups) >= 2 and (disp or est), est


final = []
for i, (p2, p3, fam) in enumerate(kept):
    u2, e2 = usable(p2)
    u3, e3 = usable(p3)
    if u2 and u3:
        final.append((p2, p3, fam, e2 and e3))
stage["...+usable_results_both"] = len(final)
stage["...+posted_effect_estimate_both"] = sum(1 for x in final if x[3])

print("FILTER FUNNEL (pairs):")
for k, v in stage.items():
    print(f"  {k}: {v}")
print("distinct Phase 3 trials in final:", len({x[1] for x in final}))
print("distinct drugs (by P3) in final: ~", len({x[1] for x in final}))
print("by endpoint:", Counter(x[2] for x in final).most_common())
print("by area:", Counter(therapeutic_area(x[1]) for x in final).most_common())

# one pair per Phase 3 trial (closest preceding Phase 2) for a de-duplicated count
best = {}
for p2, p3, fam, est in final:
    end2 = prot(p2)["statusModule"].get("primaryCompletionDateStruct", {}).get("date", "")
    if p3 not in best or end2 > best[p3][1]:
        best[p3] = (p2, end2, fam)
print("de-duplicated (one Phase 2 per Phase 3):", len(best),
      "| by endpoint:", Counter(v[2] for v in best.values()).most_common(8))

json.dump(final, open(f"{D}/pairs_filtered.json", "w"))
print("\nSAMPLE for manual check:")
import random
random.seed(3)
for p2, p3, fam, est in random.sample(final, min(15, len(final))):
    print(f"[{fam}] {p2} -> {p3}")
    print("   P2:", primary_titles(p2)[0][:95])
    print("   P3:", primary_titles(p3)[0][:95])
