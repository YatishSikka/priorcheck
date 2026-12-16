"""Extract drug-vs-placebo effect estimates from ClinicalTrials.gov posted results.

Rule-based v0. Each comparison is put on a common standardized-mean-difference (SMD) scale so that different endpoints
can be pooled:
  * difference measures (mean / LS-mean / risk difference): d = z * sqrt(1/n_drug + 1/n_placebo), se_d = sqrt(1/n1+1/n2)
    (z = estimate / SE; this is the effect divided by the residual patient-level SD implied by the posted SE)
  * ratio measures (odds / risk / rate ratio): d = ln(ratio) * sqrt(3)/pi  (Chinn 2000 logit-to-SMD conversion)
Hazard ratios and one-sided intervals are skipped in v0.

Direction: d > 0 means the drug group's value is HIGHER than placebo (direction taken from the posted group values,
because the order of the posted difference is not standardized). Benefit orientation is applied later by the caller.

Known weak points (to be replaced by LLM reading in v1): placebo-group detection by keywords, add-on/double-dummy
designs, choice of dose group, subgroup classes.
"""
import math
import re

from scipy.stats import norm

PLACEBO_RX = re.compile(r"placebo|\bpbo\b|\bplb\b|sham|vehicle|dummy", re.I)
RATIO_RX = re.compile(r"ratio|geometric", re.I)
HAZARD_RX = re.compile(r"hazard", re.I)
DOSE_RX = re.compile(r"(\d+(?:\.\d+)?)\s*(mg/kg|mg|mcg|µg|μg|ug|iu|units?|ml|g)\b", re.I)
SQRT3_PI = math.sqrt(3) / math.pi


def _num(x):
    try:
        return float(str(x).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def dose_tokens(text):
    return {(float(v), u.lower().replace("μ", "µ").replace("ug", "mcg").replace("µg", "mcg"))
            for v, u in DOSE_RX.findall(text or "")}


def primary_outcome(study):
    oms = ((study.get("resultsSection") or {}).get("outcomeMeasuresModule") or {}).get("outcomeMeasures") or []
    prim = [o for o in oms if o.get("type") == "PRIMARY"]
    return prim[0] if prim else None


def _group_values(om):
    """groupId -> numeric value from the first class/category (overall population)."""
    vals = {}
    classes = om.get("classes") or []
    if classes:
        for cat in (classes[0].get("categories") or [])[:1]:
            for m in cat.get("measurements") or []:
                v = _num(m.get("value"))
                if v is not None:
                    vals[m["groupId"]] = v
    return vals


def _group_ns(om):
    ns = {}
    for d in om.get("denoms") or []:
        if (d.get("units") or "").lower().startswith("participant"):
            for c in d.get("counts") or []:
                n = _num(c.get("value"))
                if n:
                    ns[c["groupId"]] = n
    return ns


def _se(an, est, is_ratio):
    """Standard error of the estimate (log scale for ratios) from SE, CI or exact p-value."""
    if not is_ratio and an.get("dispersionType") == "STANDARD_ERROR_OF_MEAN":
        se = _num(an.get("dispersionValue"))
        if se and se > 0:
            return se, "se"
    lo, hi, pct = _num(an.get("ciLowerLimit")), _num(an.get("ciUpperLimit")), _num(an.get("ciPctValue"))
    sides = an.get("ciNumSides") or "TWO_SIDED"
    if lo is not None and hi is not None and pct and sides == "TWO_SIDED" and hi > lo:
        zq = norm.ppf(1 - (1 - pct / 100) / 2)
        if is_ratio:
            if lo > 0:
                return (math.log(hi) - math.log(lo)) / (2 * zq), "ci"
        else:
            return (hi - lo) / (2 * zq), "ci"
    p = str(an.get("pValue") or "").strip()
    pv = _num(p)
    if pv is not None and 0 < pv < 1 and not p.startswith(("<", ">", "≤", "≥")):
        z = norm.ppf(1 - pv / 2)
        mag = abs(math.log(est)) if is_ratio else abs(est)
        if z > 0 and mag > 0:
            return mag / z, "p"
    return None, None


def outcomes_matching(study, rx):
    """Outcome measures whose title matches rx, primary outcomes first."""
    oms = ((study.get("resultsSection") or {}).get("outcomeMeasuresModule") or {}).get("outcomeMeasures") or []
    hits = [o for o in oms if re.search(rx, o.get("title", ""), re.I)]
    return sorted(hits, key=lambda o: o.get("type") != "PRIMARY")


def group_stats(om):
    """Per group: title, posted value, dispersion (as SD when derivable), n."""
    vals, ns = _group_values(om), _group_ns(om)
    spreads = {}
    classes = om.get("classes") or []
    if classes:
        for cat in (classes[0].get("categories") or [])[:1]:
            for m in cat.get("measurements") or []:
                spreads[m["groupId"]] = _num(m.get("spread"))
    disp = (om.get("dispersionType") or "").lower()
    out = []
    for g in om.get("groups") or []:
        gid, n, sp = g["id"], ns.get(g["id"]), spreads.get(g["id"])
        sd = None
        if sp is not None and n:
            if "standard deviation" in disp:
                sd = sp
            elif "standard error" in disp:
                sd = sp * math.sqrt(n)
        out.append(dict(group=g.get("title", ""), value=vals.get(gid), sd=sd, n=n,
                        is_placebo=bool(PLACEBO_RX.search(g.get("title", "")))))
    return out


def dropout(study):
    """Fraction of randomized participants who did not complete (first period of the participant flow)."""
    pf = (study.get("resultsSection") or {}).get("participantFlowModule") or {}
    periods = pf.get("periods") or []
    if not periods:
        return None
    started = completed = 0
    for m in periods[0].get("milestones") or []:
        tot = sum(_num(a.get("numSubjects")) or 0 for a in m.get("achievements") or [])
        if m.get("type") == "STARTED":
            started = tot
        elif m.get("type") == "COMPLETED":
            completed = tot
    if started <= 0 or completed > started:
        return None
    return dict(started=started, completed=completed, frac_not_completed=1 - completed / started)


def comparisons(study, om=None):
    """All usable two-group drug-vs-placebo comparisons on an outcome (default: first primary outcome)."""
    om = om or primary_outcome(study)
    if not om:
        return []
    groups = {g["id"]: (g.get("title", "") + " " + g.get("description", "")) for g in om.get("groups") or []}
    titles = {g["id"]: g.get("title", "") for g in om.get("groups") or []}
    vals, ns = _group_values(om), _group_ns(om)
    out = []
    for an in om.get("analyses") or []:
        gids = an.get("groupIds") or []
        if len(gids) != 2 or any(g not in groups for g in gids):
            continue
        is_pbo = [bool(PLACEBO_RX.search(titles[g])) for g in gids]
        if sum(is_pbo) != 1:
            continue
        pbo = gids[is_pbo.index(True)]
        drug = gids[is_pbo.index(False)]
        ptype = an.get("paramType") or ""
        if HAZARD_RX.search(ptype):
            continue
        is_ratio = bool(RATIO_RX.search(ptype))
        est = _num(an.get("paramValue"))
        if est is None or (is_ratio and est <= 0):
            continue
        se, se_src = _se(an, est, is_ratio)
        if not se or se <= 0 or drug not in ns or pbo not in ns:
            continue
        # Direction: posted group values tell us which way drug-minus-placebo goes, but only if they are the same
        # quantity as the estimate (some records post baseline values in the first class). Trust them only when
        # their difference is within a factor of 3 of the posted estimate; otherwise assume the common convention
        # that the posted estimate is drug minus placebo.
        sign = None
        if drug in vals and pbo in vals and vals[drug] != vals[pbo]:
            gdiff = vals[drug] - vals[pbo]
            if is_ratio:
                sign = 1.0 if gdiff > 0 else -1.0
            elif est != 0 and 1 / 3 <= abs(gdiff) / abs(est) <= 3:
                sign = 1.0 if gdiff > 0 else -1.0
        if sign is None:
            if is_ratio or est == 0:
                continue
            sign = 1.0 if est > 0 else -1.0
        if is_ratio:
            log_est = sign * abs(math.log(est))
            d, se_d = log_est * SQRT3_PI, se * SQRT3_PI
        else:
            z = sign * abs(est) / se
            se_d = math.sqrt(1 / ns[drug] + 1 / ns[pbo])
            d = z * se_d
        out.append(dict(drug_group=titles[drug], placebo_group=titles[pbo], drug_desc=groups[drug],
                        n_drug=ns[drug], n_placebo=ns[pbo], param_type=ptype, estimate=est, se=se, se_source=se_src,
                        scale="log_ratio" if is_ratio else "difference", d=d, se_d=se_d, z=d / se_d,
                        signed_estimate=None if is_ratio else sign * abs(est),
                        sd_pooled=None if is_ratio else se / math.sqrt(1 / ns[drug] + 1 / ns[pbo]),
                        unit=om.get("unitOfMeasure", ""), outcome_type=om.get("type", ""),
                        measure=om.get("title", ""), time_frame=om.get("timeFrame", "")))
    return out
