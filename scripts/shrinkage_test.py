"""Core test (v0, code only): does empirical-Bayes shrinkage of the Phase 2 effect predict the Phase 3 effect
better than the raw Phase 2 effect?

Pairs : Phase 2 -> Phase 3 pairs (same sponsor, same experimental drug, same condition, placebo in both, same
        endpoint family), from scripts/exploration/match_pairs_strict.py + filter_pairs.py, stored in
        experiments/pairs/pairs_filtered.json.
Prior : fitted on ALL Phase 2 drug-vs-placebo results whose results were posted BEFORE the Phase 3 started
        (own Phase 2 excluded) - no information from the future.
  A  = global prior: zero-centred scale mixture of normals on the SMD scale (van Zwet-style), all endpoints pooled.
  B  = same, fitted only on Phase 2 trials with the same endpoint family (falls back to A if < MIN_B trials).
  B2 = oriented normal prior N(mu, tau^2) for the same endpoint family (benefit direction known), method of moments.
Evaluation: Phase 3 SMD as target; bias, MSE (Phase 3 sampling noise subtracted), 80% interval coverage, and
        probability of Phase 3 success (raw power vs assurance) scored with Brier. Uncertainty: cluster bootstrap by
        Phase 2 trial.
"""
import json
import math
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from priorcheck.effects import comparisons, dose_tokens  # noqa: E402

DB = ROOT / "data/derived/rct_p23_results.jsonl"
PAIRS = ROOT / "experiments/pairs/pairs_filtered.json"
OUT = ROOT / "experiments/shrinkage_v0"
GRID = np.array([0.0, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.7, 1.0, 1.5, 2.0, 3.0, 5.0])  # prior SD components (SMD)
MIN_B = 15
MIN_A = 100  # minimum Phase 2 results posted before the Phase 3 start to fit a prior
Z_ALPHA = norm.ppf(0.975)

FAMILIES = {
    "hba1c": r"hba1c|a1c|glycosylated ha?emoglobin|glycated ha?emoglobin", "ldl": r"\bldl",
    "body_weight": r"body weight|weight loss|percent change in weight|change in weight",
    "fev1": r"fev1|forced expiratory volume", "acr20": r"acr ?20", "acr50": r"acr ?50", "pasi": r"pasi",
    "iga": r"investigator'?s global assessment|\biga\b|\bpga\b", "blood_pressure": r"blood pressure|sbp|dbp",
    "migraine_days": r"migraine.*days|monthly migraine", "fpg": r"fasting plasma glucose|\bfpg\b",
    "pain": r"pain intensity|pain score|\bnrs\b|\bvas\b", "madrs_hamd": r"madrs|ham-?d|hamd", "panss": r"panss",
    "ipss": r"\bipss\b|prostate symptom", "triglycerides": r"triglyceride",
}
FAM_RX = {k: re.compile(v, re.I) for k, v in FAMILIES.items()}
# +1: higher value is better for the patient; -1: lower is better (for oriented prior B2)
BENEFIT = {"hba1c": -1, "ldl": -1, "body_weight": -1, "fpg": -1, "blood_pressure": -1, "pain": -1, "madrs_hamd": -1,
           "panss": -1, "migraine_days": -1, "ipss": -1, "triglycerides": -1, "fev1": 1, "acr20": 1, "acr50": 1,
           "iga": 1}


def family(title):
    for k, rx in FAM_RX.items():
        if rx.search(title or ""):
            return k
    return None


def date_key(d):
    return (d + "-01")[:10] if d and len(d) == 7 else (d or "")


def ps(s):
    return s["protocolSection"]


# ---------------- priors ----------------
def fit_mixture(d, se, iters=300):
    """Weights of a zero-centred scale mixture of normals (NPMLE on a fixed grid) by EM."""
    var = GRID[None, :] ** 2 + se[:, None] ** 2
    lik = np.exp(-0.5 * d[:, None] ** 2 / var) / np.sqrt(var)
    w = np.full(len(GRID), 1 / len(GRID))
    for _ in range(iters):
        r = lik * w
        r /= r.sum(1, keepdims=True)
        w = r.mean(0)
    return w


def post_mixture(w, d, se):
    """Posterior components (weights, means, variances) of the true SMD given an estimate d with SE se."""
    var = GRID ** 2 + se ** 2
    pw = w * np.exp(-0.5 * d ** 2 / var) / np.sqrt(var)
    pw /= pw.sum()
    shrink = GRID ** 2 / var
    return pw, shrink * d, shrink * se ** 2


def fit_normal(d, se):
    """Method-of-moments normal prior N(mu, tau^2) on oriented estimates."""
    mu = float(np.mean(d))
    tau2 = max(float(np.var(d) - np.mean(se ** 2)), 1e-4)
    return mu, tau2


def summarise(pw, m, v, se3):
    mean = float(np.sum(pw * m))
    var = float(np.sum(pw * (v + m ** 2)) - mean ** 2)
    assurance = float(np.sum(pw * norm.cdf((m / se3 - Z_ALPHA) / np.sqrt(1 + v / se3 ** 2))))
    return mean, var, assurance


# ---------------- data ----------------
def load():
    studies = {}
    with open(DB, encoding="utf-8") as f:
        for line in f:
            s = json.loads(line)
            studies[ps(s)["identificationModule"]["nctId"]] = s
    return studies


def pick(c2s, c3s):
    """Dose matching rule (v0): prefer P2/P3 drug groups sharing a dose token; else P2 = largest |z| (the dose a
    sponsor would carry forward), P3 = first listed comparison."""
    for c2 in sorted(c2s, key=lambda c: -abs(c["z"])):
        t2 = dose_tokens(c2["drug_desc"])
        for c3 in c3s:
            if t2 and t2 & dose_tokens(c3["drug_desc"]):
                return c2, c3, True
    return max(c2s, key=lambda c: abs(c["z"])), c3s[0], False


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    studies = load()
    print("studies in DB:", len(studies))

    # Phase 2 pool (one unselected comparison per trial: the first listed)
    pool = []
    for nct, s in studies.items():
        phases = set(ps(s)["designModule"].get("phases") or [])
        if "PHASE2" not in phases or "PHASE3" in phases:
            continue
        cs = comparisons(s)
        if not cs:
            continue
        post = date_key(ps(s)["statusModule"].get("resultsFirstPostDateStruct", {}).get("date"))
        pool.append(dict(nct=nct, d=cs[0]["d"], se=cs[0]["se_d"], post=post, fam=family(cs[0]["measure"])))
    print("Phase 2 pool with a usable drug-vs-placebo result:", len(pool))
    P_d = np.array([p["d"] for p in pool])
    P_se = np.array([p["se"] for p in pool])
    P_post = np.array([p["post"] for p in pool])
    P_fam = np.array([p["fam"] or "" for p in pool])
    P_nct = np.array([p["nct"] for p in pool])

    pairs = json.load(open(PAIRS))
    rows, funnel = [], Counter()
    for p2, p3, fam, _ in pairs:
        funnel["pairs"] += 1
        if p2 not in studies or p3 not in studies:
            funnel["missing_in_snapshot"] += 1
            continue
        c2s, c3s = comparisons(studies[p2]), comparisons(studies[p3])
        if not c2s or not c3s:
            funnel["no_usable_estimate"] += 1
            continue
        c2, c3, dose_matched = pick(c2s, c3s)
        # orientation: benefit direction when known (positive = better for patients), else the Phase 2 direction
        sgn = BENEFIT[fam] if fam in BENEFIT else (1.0 if c2["d"] > 0 else -1.0)
        d2, se2, d3, se3 = sgn * c2["d"], c2["se_d"], sgn * c3["d"], c3["se_d"]
        start3 = date_key(ps(studies[p3])["statusModule"].get("startDateStruct", {}).get("date"))
        avail = (P_post < start3) & (P_nct != p2)
        if avail.sum() < MIN_A:
            funnel["too_few_prior_phase2_before_start"] += 1
            continue
        row = dict(p2=p2, p3=p3, fam=fam, d2=d2, se2=se2, d3=d3, se3=se3, dose_matched=dose_matched,
                   n_prior_A=int(avail.sum()), success3=float(d3 / se3 > Z_ALPHA))
        # raw
        row["raw_mean"], row["raw_var"] = d2, se2 ** 2
        row["raw_pos"] = float(norm.cdf(d2 / se3 - Z_ALPHA))  # naive power at the Phase 2 estimate
        # A
        wA = fit_mixture(P_d[avail], P_se[avail])
        row["A_mean"], row["A_var"], row["A_pos"] = summarise(*post_mixture(wA, d2, se2), se3)
        # B (same endpoint family, symmetric mixture)
        fb = avail & (P_fam == fam)
        row["n_prior_B"] = int(fb.sum())
        if fb.sum() >= MIN_B:
            wB = fit_mixture(P_d[fb], P_se[fb])
            row["B_mean"], row["B_var"], row["B_pos"] = summarise(*post_mixture(wB, d2, se2), se3)
            row["B_fallback"] = False
        else:
            row["B_mean"], row["B_var"], row["B_pos"], row["B_fallback"] = row["A_mean"], row["A_var"], row["A_pos"], True
        # B2 (oriented normal prior, same family, direction known)
        if fam in BENEFIT and fb.sum() >= MIN_B:
            mu, tau2 = fit_normal(BENEFIT[fam] * P_d[fb], P_se[fb])  # pool d is drug minus placebo
            w = tau2 / (tau2 + se2 ** 2)
            m = mu + w * (d2 - mu)
            v = w * se2 ** 2
            row["B2_mean"], row["B2_var"] = m, v
            row["B2_pos"] = float(norm.cdf((m / se3 - Z_ALPHA) / math.sqrt(1 + v / se3 ** 2)))
            row["B2_mu"], row["B2_tau"] = mu, math.sqrt(tau2)
        rows.append(row)
    funnel["evaluated"] = len(rows)
    print("funnel:", dict(funnel))
    json.dump(rows, open(OUT / "pairs_results.json", "w"), indent=1)
    report(rows)


def metrics(rows, key):
    d3 = np.array([r["d3"] for r in rows])
    se3 = np.array([r["se3"] for r in rows])
    m = np.array([r[f"{key}_mean"] for r in rows])
    v = np.array([r[f"{key}_var"] for r in rows])
    pos = np.array([r[f"{key}_pos"] for r in rows])
    y = np.array([r["success3"] for r in rows])
    err = m - d3
    half = norm.ppf(0.9) * np.sqrt(v + se3 ** 2)
    return dict(bias=float(np.mean(err)),
                mse=float(np.mean(err ** 2) - np.mean(se3 ** 2)),
                mae=float(np.mean(np.abs(err))),
                cover80=float(np.mean(np.abs(err) <= half)),
                mean_pos=float(np.mean(pos)), obs_success=float(np.mean(y)),
                brier=float(np.mean((pos - y) ** 2)))


def bootstrap(rows, keys, B=2000, seed=1):
    by = defaultdict(list)
    for r in rows:
        by[r["p2"]].append(r)
    clusters = list(by.values())
    rng = random.Random(seed)
    out = defaultdict(list)
    for _ in range(B):
        sample = [r for c in rng.choices(clusters, k=len(clusters)) for r in c]
        base = metrics(sample, "raw")
        for k in keys:
            mk = metrics(sample, k)
            for name in ("bias", "mse", "mae", "cover80", "brier"):
                out[(k, name)].append(mk[name])
                if k != "raw":
                    out[(k, name + "_diff")].append(mk[name] - base[name])
    return {k: (float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))) for k, v in out.items()}


def report(rows):
    lines = ["# Shrinkage test v0", "",
             "SMD scale; positive = benefit direction (or the Phase 2 direction when unknown). Target = Phase 3 "
             "estimate. 95% CIs: cluster bootstrap by Phase 2 trial (2000 reps).", ""]
    lines += table(rows, ["raw", "A", "B"], "All evaluated pairs")
    sub = [r for r in rows if "B2_mean" in r]
    if sub:
        lines += [""] + table(sub, ["raw", "A", "B", "B2"], "Subset with an oriented same-endpoint prior (B2)")
    lines += ["", "*MSE with Phase 3 sampling variance subtracted (estimates error against the true Phase 3 effect).", "",
              f"Pairs where shrunk (A) is closer to Phase 3 than raw: "
              f"{np.mean([abs(r['A_mean'] - r['d3']) < abs(r['raw_mean'] - r['d3']) for r in rows]):.2f}",
              f"Dose-matched pairs: {sum(r['dose_matched'] for r in rows)}/{len(rows)}; "
              f"B fell back to A: {sum(r['B_fallback'] for r in rows)}",
              f"Median prior pool size A: {int(np.median([r['n_prior_A'] for r in rows]))}",
              f"Endpoints: {Counter(r['fam'] for r in rows).most_common()}"]
    (OUT / "results.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


def table(rows, keys, title):
    lines = [f"## {title} — {len(rows)} pairs, {len({r['p2'] for r in rows})} distinct Phase 2 trials", ""]
    ci = bootstrap(rows, keys)
    lines.append("| Predictor | Bias (pred − P3) | MSE* | MAE | 80% interval coverage | Mean predicted P(success) | Brier |")
    lines.append("|---|---|---|---|---|---|---|")
    obs = None
    for k in keys:
        m = metrics(rows, k)
        obs = m["obs_success"]
        f = lambda n: f"{m[n]:.3f} [{ci[(k, n)][0]:.3f}, {ci[(k, n)][1]:.3f}]"
        lines.append(f"| {k} | {f('bias')} | {f('mse')} | {m['mae']:.3f} | {f('cover80')} | {m['mean_pos']:.2f} | {f('brier')} |")
    lines += ["", f"Observed Phase 3 success rate (one-sided p<0.025 in the Phase 2 direction): {obs:.2f}", "",
              "Differences vs raw (negative = better for bias/MSE/Brier), 95% CI:"]
    for k in keys[1:]:
        lines.append(f"- {k}: ΔMSE [{ci[(k, 'mse_diff')][0]:.3f}, {ci[(k, 'mse_diff')][1]:.3f}], "
                     f"ΔBrier [{ci[(k, 'brier_diff')][0]:.3f}, {ci[(k, 'brier_diff')][1]:.3f}], "
                     f"Δbias [{ci[(k, 'bias_diff')][0]:.3f}, {ci[(k, 'bias_diff')][1]:.3f}]")
    return lines


if __name__ == "__main__":
    main()
