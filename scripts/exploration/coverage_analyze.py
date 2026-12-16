"""Registry coverage test: for a random sample of recent placebo-controlled Phase 3 trials (treated as new inputs),
count earlier randomized Phase 2/3 trials whose results were posted BEFORE the input trial started."""
import json, re, random, statistics, sys
from collections import Counter

FAMILIES = {
    "hba1c": r"hba1c|a1c|glycosylated ha?emoglobin|glycated ha?emoglobin", "ldl": r"\bldl",
    "body_weight": r"body weight|weight loss|percent change in weight|change in weight",
    "fev1": r"fev1|forced expiratory volume", "acr20": r"acr ?20", "acr50": r"acr ?50", "das28": r"das ?28",
    "pasi": r"pasi", "easi": r"\beasi\b", "iga": r"investigator'?s global assessment|\biga\b|\bpga\b",
    "svr": r"sustained vi(ral|rologic) response|\bsvr", "blood_pressure": r"blood pressure|sbp|dbp",
    "migraine_days": r"migraine.*days|monthly migraine", "seizure": r"seizure",
    "fpg": r"fasting plasma glucose|\bfpg\b", "egfr_uacr": r"\buacr\b|albumin.?to.?creatinine",
    "hemoglobin": r"\bha?emoglobin\b(?!.*a1c)", "pain": r"pain intensity|pain score|\bnrs\b|\bvas\b",
    "madrs_hamd": r"madrs|ham-?d|hamd", "panss": r"panss", "ipss": r"\bipss\b|prostate symptom",
    "orr": r"objective response|overall response rate|\borr\b", "pfs": r"progression.?free survival|\bpfs\b",
    "os": r"overall survival", "uc_remission": r"clinical remission", "testosterone": r"testosterone",
    "bmd": r"bone mineral density|\bbmd\b", "triglycerides": r"triglyceride", "exacerbation": r"exacerbation",
}
FAM_RX = {k: re.compile(v, re.I) for k, v in FAMILIES.items()}

P = lambda s: s["protocolSection"]
nct = lambda s: P(s)["identificationModule"]["nctId"]
def dkey(d): return (d + "-01")[:10] if d and len(d) == 7 else (d or "")
start = lambda s: dkey(P(s).get("statusModule", {}).get("startDateStruct", {}).get("date"))
posted = lambda s: dkey(P(s).get("statusModule", {}).get("resultsFirstPostDateStruct", {}).get("date"))
phases = lambda s: P(s).get("designModule", {}).get("phases", []) or []
def meshes(s):
    return {m["id"] for m in s.get("derivedSection", {}).get("conditionBrowseModule", {}).get("meshes", []) or []}
def mesh_terms(s):
    return [m["term"] for m in s.get("derivedSection", {}).get("conditionBrowseModule", {}).get("meshes", []) or []]
def placebo(s):
    for a in P(s).get("armsInterventionsModule", {}).get("armGroups", []) or []:
        if a.get("type") in ("PLACEBO_COMPARATOR", "SHAM_COMPARATOR") or re.search(r"placebo|sham", a.get("label", ""), re.I):
            return True
    return False
def drug(s):
    return any(i.get("type") in ("DRUG", "BIOLOGICAL") for i in P(s).get("armsInterventionsModule", {}).get("interventions", []) or [])
def ptitle(s):
    po = P(s).get("outcomesModule", {}).get("primaryOutcomes", []) or []
    return po[0].get("measure", "") if po else ""
def fam(s):
    t = ptitle(s)
    return {k for k, rx in FAM_RX.items() if rx.search(t)}
def area(s):
    c = " ".join(P(s).get("conditionsModule", {}).get("conditions", []) or []).lower()
    for a, rx in [("oncology", r"cancer|carcinoma|tumou?r|lymphoma|leuk|myeloma|melanoma|neoplas|glioma|sarcoma"),
                  ("diabetes/metabolic", r"diabet|obes|lipid|cholesterol|hypercholest|nash|steatohep|fatty liver"),
                  ("respiratory", r"asthma|copd|pulmonary|bronch|cystic fibrosis"),
                  ("immunology/derm", r"arthritis|psoria|lupus|crohn|colitis|dermatitis|eczema|urticaria|hidradenitis|spondyl|alopecia|vitiligo"),
                  ("neuro/psych", r"alzheim|parkinson|schizo|depress|epilep|migraine|seizure|bipolar|anxiety|insomnia|sclerosis|adhd|autism|pain"),
                  ("infectious/vaccine", r"hiv|hepatitis|infect|influenza|vaccin|covid|sars|rsv|virus|healthy"),
                  ("cardio/renal", r"heart|cardi|hypertens|kidney|renal|atrial|stroke")]:
        if re.search(rx, c):
            return a
    return "other"

pool = json.load(open("pool.json", encoding="utf-8"))
inputs_all = json.load(open("inputs.json", encoding="utf-8"))
pool = [s for s in pool if posted(s) and meshes(s)]
for s in pool:
    s["_m"], s["_pl"], s["_f"], s["_post"], s["_p2"] = meshes(s), placebo(s), fam(s), posted(s), "PHASE2" in phases(s)

elig = [s for s in inputs_all if phases(s) == ["PHASE3"] and placebo(s) and drug(s) and meshes(s) and start(s)]
print(f"Input universe: {len(inputs_all)} randomized Phase 3 started 2019-2024; "
      f"{len(elig)} pure Phase 3, drug/biologic, placebo arm, with MeSH condition terms "
      f"({100*len(elig)/len(inputs_all):.0f}%)")
print(f"Evidence pool: {len(pool)} randomized Phase 2/3 trials with posted results and MeSH terms\n")

random.seed(42)
sample = random.sample(elig, 200)
rows = []
for s in sample:
    m, st, f, me = meshes(s), start(s), fam(s), nct(s)
    prior = [q for q in pool if q["_post"] < st and q["_m"] & m and nct(q) != me]
    L1 = prior
    L2 = [q for q in L1 if q["_pl"]]
    L3 = [q for q in L2 if f and (q["_f"] & f)] if f else None
    rows.append(dict(s=s, area=area(s), fam=f, L1=L1, L2=L2, L3=L3,
                     L3p2=[q for q in L3 if q["_p2"]] if L3 is not None else None))

def summ(name, counts):
    n = len(counts)
    if not n:
        return
    pct = lambda k: 100 * sum(c >= k for c in counts) / n
    print(f"{name:58s} n={n:3d}  median={statistics.median(counts):6.0f}  "
          f">=1:{pct(1):4.0f}%  >=3:{pct(3):4.0f}%  >=5:{pct(5):4.0f}%  >=10:{pct(10):4.0f}%")

print("=== Coverage per input trial (prior trials with results posted before input start) ===")
summ("L1 same disease (any design)", [len(r["L1"]) for r in rows])
summ("L2 same disease + placebo arm", [len(r["L2"]) for r in rows])
cls = [r for r in rows if r["L3"] is not None]
print(f"\nInputs whose primary endpoint matched a known endpoint family: {len(cls)}/200 ({len(cls)/2:.0f}%)")
summ("L3 same disease + placebo + same endpoint (classified only)", [len(r["L3"]) for r in cls])
summ("L3 restricted to Phase 2 trials (classified only)", [len(r["L3p2"]) for r in cls])

print("\n=== By therapeutic area: L2 (same disease + placebo) ===")
for a, _ in Counter(r["area"] for r in rows).most_common():
    summ(f"  {a}", [len(r["L2"]) for r in rows if r["area"] == a])
print("\n=== By therapeutic area: L3 (classified endpoints only) ===")
for a, _ in Counter(r["area"] for r in cls).most_common():
    summ(f"  {a}", [len(r["L3"]) for r in cls if r["area"] == a])

print("\n=== Spot check: 8 inputs with L3 matches ===")
random.seed(7)
for r in random.sample([r for r in cls if r["L3"]], min(8, sum(1 for r in cls if r["L3"]))):
    s = r["s"]
    print(f"\n{nct(s)} [{r['area']}] start {start(s)}  MeSH={mesh_terms(s)}  fam={sorted(r['fam'])}  L3={len(r['L3'])}")
    print(f"   input outcome: {ptitle(s)[:110]}")
    for q in random.sample(r["L3"], min(3, len(r["L3"]))):
        print(f"   match {nct(q)} {phases(q)} MeSH={mesh_terms(q)[:3]}: {ptitle(q)[:90]}")

print("\n=== Inputs with zero L2 matches (what is uncovered) ===")
for r in rows:
    if not r["L2"]:
        print(f"  {nct(r['s'])} [{r['area']}] {mesh_terms(r['s'])[:3]}")
