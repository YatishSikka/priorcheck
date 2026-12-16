"""Link Phase 2 -> Phase 3 trials of the same investigational drug, sponsor and condition."""
import json, re, sys
from collections import Counter, defaultdict

D = sys.argv[1]
GENERIC = {
    "placebo", "vehicle", "saline", "standard of care", "standard care", "best supportive care",
    "sham", "control", "usual care", "matching placebo", "placebo comparator",
}
STOP = {"tablet", "tablets", "capsule", "capsules", "injection", "oral", "mg", "iv", "sc", "dose",
        "high", "low", "and", "of", "the", "for", "with", "solution", "infusion", "film", "coated",
        "subcutaneous", "intravenous", "once", "daily", "twice", "weekly", "extended", "release"}
CSTOP = {"disease", "disorder", "syndrome", "chronic", "acute", "type", "and", "of", "the", "in",
         "with", "patients", "advanced", "metastatic", "stage", "cancer", "carcinoma"}


def pr(s):
    return s["protocolSection"]


def get(s, *path, default=None):
    cur = pr(s)
    for p in path:
        if not isinstance(cur, dict) or p not in cur:
            return default
        cur = cur[p]
    return cur


def norm(name):
    name = name.lower()
    if any(g in name for g in GENERIC):
        return None
    toks = [t for t in re.split(r"[^a-z0-9\-]+", name) if t and t not in STOP and not t.isdigit()
            and not re.fullmatch(r"\d+(mg|ug|mcg|ml|g|%)?", t)]
    return " ".join(toks) or None


def drugs(s):
    """Investigational drugs: in an EXPERIMENTAL arm and in no comparator arm of the same trial."""
    exp, comp = set(), set()
    for ag in get(s, "armsInterventionsModule", "armGroups", default=[]) or []:
        for iname in ag.get("interventionNames", []) or []:
            kind, _, nm = iname.partition(": ")
            if kind not in ("Drug", "Biological"):
                continue
            n = norm(nm)
            if not n:
                continue
            (exp if ag.get("type") == "EXPERIMENTAL" else comp).add(n)
    return exp - comp


def cond_tokens(s):
    toks = set()
    for c in get(s, "conditionsModule", "conditions", default=[]) or []:
        for t in re.split(r"[^a-z0-9]+", c.lower()):
            if len(t) > 3 and t not in CSTOP:
                toks.add(t)
    return toks


def date(s, key):
    d = get(s, "statusModule", key, "date")
    return d[:7] if d else None  # YYYY-MM


def phases(s):
    return set(get(s, "designModule", "phases", default=[]) or [])


ONC = re.compile(r"cancer|carcinoma|tumou?r|lymphoma|leukemia|leukaemia|myeloma|melanoma|sarcoma|neoplas|glioma|oncolog", re.I)


def is_onc(s):
    return any(ONC.search(c) for c in (get(s, "conditionsModule", "conditions", default=[]) or []))


p2 = [s for s in json.load(open(f"{D}/p2a.json", encoding="utf-8")) if phases(s) == {"PHASE2"}]
p3 = [s for s in json.load(open(f"{D}/p3a.json", encoding="utf-8")) if phases(s) == {"PHASE3"}]
print("pure Phase 2 randomized w/ results:", len(p2))
print("pure Phase 3 randomized w/ results:", len(p3))

# drug frequency across sponsors: very common drugs (used as comparators) are poor link keys
drug_sponsors = defaultdict(set)
for s in p2 + p3:
    sp = get(s, "sponsorCollaboratorsModule", "leadSponsor", "name", default="")
    for d in drugs(s):
        drug_sponsors[d].add(sp)

idx = defaultdict(list)
for s in p2:
    sp = get(s, "sponsorCollaboratorsModule", "leadSponsor", "name", default="")
    for d in drugs(s):
        idx[(d, sp)].append(s)

pairs = []
for s3 in p3:
    sp = get(s3, "sponsorCollaboratorsModule", "leadSponsor", "name", default="")
    start3 = date(s3, "startDateStruct")
    c3 = cond_tokens(s3)
    for d in drugs(s3):
        if len(drug_sponsors[d]) > 15:  # likely a common comparator/background drug
            continue
        for s2 in idx.get((d, sp), []):
            end2 = date(s2, "primaryCompletionDateStruct")
            if not (start3 and end2 and end2 <= start3):
                continue
            if not (cond_tokens(s2) & c3):
                continue
            pairs.append((s2, s3, d))

uniq = {(get(a, "identificationModule", "nctId"), get(b, "identificationModule", "nctId")): (a, b, d) for a, b, d in pairs}
p3_with_p2 = {k[1] for k in uniq}
drugs_linked = {v[2] for v in uniq.values()}
print("candidate P2->P3 pairs:", len(uniq))
print("distinct Phase 3 trials with >=1 linked Phase 2:", len(p3_with_p2))
print("distinct drugs:", len(drugs_linked))
onc = {k for k, v in uniq.items() if is_onc(v[1])}
print("oncology pairs:", len(onc), "| oncology P3 trials:", len({k[1] for k in onc}))

cls = Counter(get(v[1], "sponsorCollaboratorsModule", "leadSponsor", "class") for v in uniq.values())
print("sponsor class of pairs:", dict(cls))

# rough therapeutic areas by condition keyword
areas = {
    "oncology": ONC,
    "diabetes/metabolic": re.compile(r"diabet|obes|lipid|cholesterol", re.I),
    "cardiovascular": re.compile(r"heart|cardi|hypertens|atrial|coronary", re.I),
    "respiratory": re.compile(r"asthma|copd|pulmonary|respirat", re.I),
    "infectious": re.compile(r"hiv|hepatitis|infect|influenza|covid|vaccin", re.I),
    "neuro/psych": re.compile(r"alzheim|parkinson|schizo|depress|epilep|migraine|sclerosis|bipolar", re.I),
    "immunology/derm": re.compile(r"arthritis|psoria|lupus|crohn|colitis|dermatitis|eczema", re.I),
}
ac = Counter()
for v in uniq.values():
    conds = " ".join(get(v[1], "conditionsModule", "conditions", default=[]) or [])
    for a, rx in areas.items():
        if rx.search(conds):
            ac[a] += 1
print("pairs by area (by P3 conditions, overlapping):", dict(ac))

# print a random sample for manual sanity check
import random
random.seed(1)
for k in random.sample(sorted(uniq), 12):
    a, b, d = uniq[k]
    print("---", d)
    print("  P2", k[0], get(a, "identificationModule", "briefTitle")[:110])
    print("  P3", k[1], get(b, "identificationModule", "briefTitle")[:110])

json.dump(sorted(uniq), open(f"{D}/pairs_strict.json", "w"))
