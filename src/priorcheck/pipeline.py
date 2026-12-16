"""PriorCheck pipeline v0: one audit of a Phase 3 design (continuous endpoint, placebo-controlled, two arms).

Steps (LLM = Gemini, everything else is deterministic code):
 1 intake       LLM   plan synopsis + Phase 2 results -> structured design form (every value quoted from the input)
 2 search plan  LLM   design -> search terms (conditions, drug class, endpoint, population); code runs the search
 3 screening    LLM   each candidate trial's registry text -> comparability judgment + which posted comparison to use
 4 population   LLM   Phase 2 population vs planned Phase 3 population -> differences
 5 extraction   code  posted numbers for the included trials (effect, SD, placebo response, dropout)
 6 statistics   code  random-effects evidence prior, Phase 2 correction, labels, assurance, sample size, sensitivity
 7 report       LLM   plain-language report from the results; code checks every number in it
"""
import json
import math
import re
from pathlib import Path

import numpy as np
from scipy.stats import norm

from . import stats
from .effects import comparisons, dropout, group_stats, outcomes_matching
from .llm import LLM

ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / "data/derived/rct_p23_results.jsonl"
MAX_SCREEN = 40   # candidates sent to the LLM (free-tier request budget)
BATCH = 8
# Unit conversions for differences: (endpoint pattern, unit pattern, factor to the planned unit). Extend per endpoint.
UNIT_CONVERSIONS = [(r"hba1c|a1c|glyc", r"mmol/mol", 1 / 10.929)]  # HbA1c mmol/mol -> % (IFCC/NGSP slope)

SYSTEM = ("You are a clinical trial statistician's assistant. You only use the text you are given. "
          "When asked for quotes, copy them character-for-character from the given text. "
          "If information is missing, say so (use null) rather than guessing. Answer with JSON only.")


# ---------------------------------------------------------------- helpers
def norm_ws(s):
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def verify_quotes(obj, source):
    """Return list of quotes (anywhere in obj under keys containing 'quote') not found in source."""
    src = norm_ws(source).replace("\\", "")
    bad = []

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if "quote" in k and isinstance(v, str) and v and norm_ws(v).replace("\\", "") not in src:
                    bad.append(v)
                else:
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(obj)
    return bad


def ps(s):
    return s["protocolSection"]


def date_key(d):
    return (d + "-01")[:10] if d and len(d) == 7 else (d or "")


def has_placebo(s):
    for a in ps(s).get("armsInterventionsModule", {}).get("armGroups", []) or []:
        if a.get("type") in ("PLACEBO_COMPARATOR", "SHAM_COMPARATOR") or re.search(r"placebo", a.get("label", ""), re.I):
            return True
    return False


def terms_rx(terms):
    terms = [t.strip() for t in terms or [] if t and t.strip()]
    return re.compile("|".join(re.escape(t) for t in terms), re.I) if terms else None


def trial_summary(s, outcome_rx, max_elig=1500):
    """Compact registry text for the LLM: design + the posted comparisons it may choose from."""
    p = ps(s)
    oms = outcomes_matching(s, outcome_rx)
    om = oms[0] if oms else None
    cmps = comparisons(s, om) if om else []
    arms = [f"- {a.get('label')} [{a.get('type')}]: {(a.get('description') or '')[:200]}"
            for a in p.get("armsInterventionsModule", {}).get("armGroups", []) or []]
    lines = [f"NCT: {p['identificationModule']['nctId']}",
             f"Title: {p['identificationModule'].get('officialTitle') or p['identificationModule'].get('briefTitle')}",
             f"Phase: {p['designModule'].get('phases')}; start {p['statusModule'].get('startDateStruct', {}).get('date')}",
             f"Conditions: {p.get('conditionsModule', {}).get('conditions')}",
             "Arms:", *arms,
             f"Eligibility (truncated): {(p.get('eligibilityModule', {}).get('eligibilityCriteria') or '')[:max_elig]}"]
    if om:
        lines.append(f"Outcome used: [{om.get('type')}] {om.get('title')} | time frame: {om.get('timeFrame')} | "
                     f"unit: {om.get('unitOfMeasure')}")
        lines.append("Posted drug-vs-placebo comparisons for this outcome:")
        for i, c in enumerate(cmps):
            lines.append(f"  [{i}] {c['drug_group']} vs {c['placebo_group']}: {c['param_type']} = {c['estimate']} "
                         f"(n={int(c['n_drug'])}/{int(c['n_placebo'])})")
    return "\n".join(lines), om, cmps


# ---------------------------------------------------------------- steps
def step_intake(llm, plan, phase2):
    prompt = f"""Read the Phase 3 design synopsis and the sponsor's Phase 2 results below and fill this JSON form.
For every field you fill from the text, add the supporting text to the "quotes" object under the same key
(exact copy from the input). Use null for anything not stated.

Form:
{{"indication": str, "population": {{"summary": str,
  "key_characteristics": [{{"characteristic": str, "value": str}}] (patient characteristics that could change how well
   the treatment works, e.g. age group (children/adults/elderly), disease severity or stage, organ function (kidney,
   liver, heart), prior or background treatment, treatment failure history, comorbidities, region/ethnicity, biomarker
   status; record each characteristic the text states; if the text sets no restriction on a characteristic, do not
   invent one),
  "key_exclusions": [str]}},
 "treatment": {{"drug": str, "drug_class": str (your knowledge allowed, mark in notes), "dose": str, "route": str}},
 "comparator": str, "randomization_ratio": str,
 "endpoint": {{"name": str, "type": "change from baseline"|"other", "timepoint_weeks": number, "unit": str,
  "benefit_direction": "decrease"|"increase", "analysis_method": str,
  "intercurrent_events": str (how treatment discontinuation, rescue medication or missing data are handled, if stated)}},
 "alpha": number, "sidedness": "two-sided"|"one-sided", "target_power": number,
 "assumptions": {{"effect_magnitude": number (positive, endpoint units, placebo-corrected),
  "sd": number, "loss_rate": number (fraction), "loss_definition": str}},
 "planned_n_evaluable_per_arm": number, "planned_n_randomized_total": number,
 "phase2": {{"population_summary": str, "key_characteristics": [{{"characteristic": str, "value": str}}] (same
  guidance as above; a characteristic the Phase 2 text does not restrict is "not restricted"), "timepoint_weeks": number, "dose": str, "effect_magnitude": number (positive),
  "se": number, "n_drug": number, "n_placebo": number}},
 "missing_or_unclear": [str], "notes": [str], "quotes": {{}}}}

=== PHASE 3 DESIGN SYNOPSIS ===
{plan}

=== PHASE 2 RESULTS ===
{phase2}
"""
    design = llm.json("intake", SYSTEM, prompt)
    design["_unverified_quotes"] = verify_quotes(design, plan + "\n" + phase2)
    return design


def step_search_plan(llm, design):
    keep = {k: design.get(k) for k in ("indication", "population", "treatment", "endpoint")}
    prompt = f"""Plan a search of ClinicalTrials.gov records for earlier randomized placebo-controlled trials that are
evidence for this planned Phase 3 trial's assumptions (treatment effect of this drug class, variability of the
endpoint, placebo response, dropout). The search is a case-insensitive substring match, so give short literal terms
(no regex, no boolean operators), including synonyms and abbreviations.

Planned trial: {json.dumps(keep)}

Return JSON: {{"condition_terms": [...], "outcome_terms": [...], "drug_class_terms": [... drug class names and the
names of individual drugs in the same class ...], "population_terms": [... terms that identify the planned special
population in titles or eligibility criteria, if any ...], "rationale": str}}"""
    return llm.json("search_plan", SYSTEM, prompt)


def run_search(plan, cutoff, exclude):
    cond, outc = terms_rx(plan.get("condition_terms")), terms_rx(plan.get("outcome_terms"))
    drug, pop = terms_rx(plan.get("drug_class_terms")), terms_rx(plan.get("population_terms"))
    cands, n_scanned = [], 0
    with open(DB, encoding="utf-8") as f:
        for line in f:
            s = json.loads(line)
            n_scanned += 1
            p = ps(s)
            nct = p["identificationModule"]["nctId"]
            posted = date_key(p["statusModule"].get("resultsFirstPostDateStruct", {}).get("date"))
            if nct in exclude or not posted or posted >= cutoff or not has_placebo(s):
                continue
            title = (p["identificationModule"].get("officialTitle") or "") + " " + p["identificationModule"].get("briefTitle", "")
            conds = " ".join(p.get("conditionsModule", {}).get("conditions", []) or [])
            if not cond or not cond.search(title + " " + conds):
                continue
            if not outc or not outcomes_matching(s, outc.pattern):
                continue
            interventions = " ".join(i.get("name", "") for i in p.get("armsInterventionsModule", {}).get("interventions", []) or [])
            elig = p.get("eligibilityModule", {}).get("eligibilityCriteria") or ""
            score = (2 if drug and drug.search(title + " " + interventions) else 0) + \
                    (2 if pop and pop.search(title + " " + conds + " " + elig) else 0)
            cands.append(dict(nct=nct, score=score, posted=posted, study=s))
    cands.sort(key=lambda c: c["posted"], reverse=True)   # most recent first ...
    cands.sort(key=lambda c: -c["score"])                 # ... within relevance score (stable sort)
    return cands, n_scanned


def step_screen(llm, design, cands, outcome_rx, modifiers):
    target = {k: design.get(k) for k in ("indication", "population", "treatment", "comparator", "endpoint")}
    mods = [dict(factor=m["factor"], planned_phase3=m["phase3"]) for m in modifiers]
    results = []
    for i in range(0, len(cands), BATCH):
        batch = cands[i:i + BATCH]
        texts, meta = [], {}
        for c in batch:
            txt, om, cmps = trial_summary(c["study"], outcome_rx)
            texts.append(txt)
            meta[c["nct"]] = (txt, om, cmps)
        prompt = f"""Judge whether each earlier trial below is valid evidence for the assumptions of the PLANNED trial.
Rules (apply them as written):
- "effect" evidence: same drug class as the planned drug, placebo comparison, same endpoint (any comparable timepoint
  12-52 weeks). Choose the posted comparison index that best matches the planned treatment (same drug and dose if
  available, otherwise the closest dose of a drug in the same class); null if none matches.
- "variability" and "dropout" evidence: same disease and endpoint, any drug, placebo-controlled.
- "placebo_response" evidence: same disease and endpoint, placebo arm, similar background therapy.
- EFFECT MODIFIERS are population factors expected to change the treatment effect. For each modifier, decide whether
  the trial ENROLLED patients with the planned value, i.e. the trial was conducted in or required that value. Examples:
  a planned trial in children needs a trial that enrolled children; a planned trial in severe disease needs a trial
  restricted to severe disease; a planned trial in patients who failed a prior therapy needs a trial in such patients;
  a planned trial in impaired liver or kidney function needs a trial that required that impairment. A trial that merely
  does not exclude such patients, or that excludes them, does NOT match.
- population_match: "same" = matches every effect modifier; "different" = fails at least one; "similar" = only when
  there are no effect modifiers and the populations overlap.
- Quote the text that shows the population (copy exactly from that trial's record).

PLANNED trial: {json.dumps(target)}
EFFECT MODIFIERS: {json.dumps(mods)}

Return JSON: {{"trials": [{{"nct": str, "modifier_match": {{"<factor>": bool}},
 "population_match": "same"|"similar"|"different", "population_quote": str,
 "drug_class_same": bool, "drug": str, "background_therapy": str, "timepoint_weeks": number|null,
 "endpoint_ok": bool, "unit": str, "use_for": {{"effect": bool, "variability": bool, "dropout": bool,
 "placebo_response": bool}}, "comparison_index": int|null, "reason": str}}]}}

=== TRIALS ===
""" + "\n\n---\n\n".join(texts)
        out = llm.json(f"screen_{i // BATCH + 1}", SYSTEM, prompt)
        for t in (out if isinstance(out, list) else out.get("trials", [])):
            if t.get("nct") not in meta:
                continue
            txt, om, cmps = meta[t["nct"]]
            t["_quote_verified"] = not verify_quotes({"q_quote": t.get("population_quote", "")}, txt)
            t["_om"], t["_cmps"] = om, cmps
            results.append(t)
    return results


def step_population(llm, design):
    prompt = f"""Compare the population of the sponsor's Phase 2 trial with the population of the planned Phase 3 trial.
Consider any patient characteristic that could change how well this treatment works, for example age group, disease
severity or stage, organ function, prior or background treatment, treatment-failure history, comorbidities,
region/ethnicity, or biomarker status. A characteristic that one trial restricts and the other does not is a difference.
List every difference that could change the size of the treatment effect, and for each say whether you expect the
effect in Phase 3 to be smaller, larger or unclear, with a one-sentence rationale. Mark rationale that relies on your
general medical knowledge (rather than the text given) with "knowledge": true.

Phase 2: {json.dumps(design.get("phase2"))}
Planned Phase 3 population: {json.dumps(design.get("population"))}; treatment: {json.dumps(design.get("treatment"))};
endpoint: {json.dumps(design.get("endpoint"))}

Return JSON: {{"differences": [{{"factor": str, "phase2": str, "phase3": str, "expected_effect_in_phase3":
"smaller"|"larger"|"unclear", "strength": "strong"|"weak" (strong = well-established modifier expected to change the
effect substantially for this drug class; weak = possible or modest), "rationale": str, "knowledge": bool}}],
"overall_shift": "none"|"minor"|"major",
"summary": str}}"""
    return llm.json("population_shift", SYSTEM, prompt)


def extract(screened, benefit_sign, endpoint_name=""):
    """benefit_sign = +1 if an increase is good, -1 if a decrease is good."""
    rows = []
    for t in screened:
        om, cmps = t["_om"], t["_cmps"]
        unit = (om or {}).get("unitOfMeasure", "") if om else ""
        scale = next((f for ep, u, f in UNIT_CONVERSIONS
                      if re.search(ep, endpoint_name, re.I) and re.search(u, unit, re.I)), 1.0)
        row = dict(nct=t["nct"], drug=t.get("drug"), population_match=t.get("population_match"),
                   use_for=t.get("use_for", {}), reason=t.get("reason"), unit=unit,
                   quote_verified=t["_quote_verified"], timepoint_weeks=t.get("timepoint_weeks"))
        ci = t.get("comparison_index")
        if isinstance(ci, int) and 0 <= ci < len(cmps) and cmps[ci].get("signed_estimate") is not None:
            c = cmps[ci]
            row.update(effect=benefit_sign * c["signed_estimate"] * scale, effect_se=c["se"] * scale,
                       sd=c["sd_pooled"] * scale, n=int(c["n_drug"] + c["n_placebo"]),
                       comparison=f"{c['drug_group']} vs {c['placebo_group']}")
        elif cmps and cmps[0].get("sd_pooled"):
            row.update(sd=cmps[0]["sd_pooled"] * scale, n=int(cmps[0]["n_drug"] + cmps[0]["n_placebo"]))
        if om:
            pbo = [g for g in group_stats(om) if g["is_placebo"] and g["value"] is not None]
            if pbo:
                row["placebo_change"] = pbo[0]["value"] * scale
        row["dropout"] = (dropout(t["_study"]) or {}).get("frac_not_completed") if "_study" in t else None
        rows.append(row)
    return rows


def load_translation(exclude_p2):
    """Phase 2 -> Phase 3 shift beyond shrinkage, learned from historical pairs (SMD scale), excluding this program."""
    pr = json.load(open(ROOT / "experiments/shrinkage_v0/pairs_results.json"))
    pr = [r for r in pr if r.get("A_mean") == r.get("A_mean") and r["p2"] != exclude_p2]
    delta = np.array([r["d3"] - r["A_mean"] for r in pr])
    noise = np.mean([r["se3"] ** 2 + r["A_var"] for r in pr])
    # robust (median / MAD): the pair set still contains some mismatched pairs (see biggest_misses_review.md)
    robust_sd = 1.4826 * np.median(np.abs(delta - np.median(delta)))
    return dict(shift_smd=float(np.median(delta)), extra_var_smd=float(max(robust_sd ** 2 - noise, 0.0)),
                method="median shift, MAD-based spread", n_pairs=len(pr), n_programs=len({r["p2"] for r in pr}))


def step_stats(design, ev, translation, shift_level):
    a = design["assumptions"]
    assumed_eff, assumed_sd = float(a["effect_magnitude"]), float(a["sd"])
    loss = float(a.get("loss_rate") or 0.0)
    n_total = float(design["planned_n_randomized_total"])
    n_eval = float(design.get("planned_n_evaluable_per_arm") or n_total / 2 * (1 - loss))
    alpha = float(design.get("alpha") or 0.05)
    res = dict(assumed=dict(effect=assumed_eff, sd=assumed_sd, loss_rate=loss, n_evaluable_per_arm=n_eval,
                            n_randomized_total=n_total, alpha=alpha))
    res["designed_power"] = stats.power(assumed_eff, assumed_sd, n_eval, alpha)

    # --- variability
    sds = [r["sd"] for r in ev if r.get("use_for", {}).get("variability") and r.get("sd")]
    sd_pop = [r["sd"] for r in ev if r.get("use_for", {}).get("variability") and r.get("sd")
              and r["population_match"] in ("same", "similar")]
    sd_set = sd_pop if len(sd_pop) >= 3 else sds
    if len(sd_set) >= 2:
        lmu, lsd = stats.lognormal_predictive(sd_set)
        p_sd = stats.prob_le(assumed_sd, lmu, lsd)
        res["sd"] = dict(k=len(sd_set), basis="population-matched" if sd_set is sd_pop else "all comparable",
                         median=math.exp(lmu), p10=math.exp(lmu - 1.2816 * lsd), p90=math.exp(lmu + 1.2816 * lsd),
                         p_at_least_as_favorable=p_sd, label=stats.label(p_sd, len(sd_set)))
        sd_real = math.exp(lmu)
    else:
        res["sd"] = dict(k=len(sd_set), label="Insufficient evidence")
        sd_real = assumed_sd

    # --- effect: evidence prior (same drug class), then the sponsor's Phase 2 result, corrected
    # Rules (v0, pre-specified for the next cases):
    #  * target-population evidence = same-class trials that match every effect modifier ("same")
    #  * general evidence           = other same-class trials
    #  * Phase 2 result -> corrected for Phase 2->3 translation (learned from historical pairs)
    #  * if the population shifts (modifiers present) and both groups have >= 1 trial, the Phase 2 result is carried
    #    to the target population by the ratio (target mean / general mean) of same-class effects
    #  * posterior = target-population random-effects prior (if k_target >= 3) combined with the carried Phase 2 result
    eff_all = [r for r in ev if r.get("use_for", {}).get("effect") and r.get("effect") is not None]
    eff_tgt = [r for r in eff_all if r["population_match"] in ("same", "similar")]
    eff_gen = [r for r in eff_all if r["population_match"] == "different"]
    p2 = design["phase2"]
    tr_shift = translation["shift_smd"] * sd_real
    tr_var = translation["extra_var_smd"] * sd_real ** 2
    p2_obs, p2_sd = float(p2["effect_magnitude"]) + tr_shift, math.sqrt(float(p2["se"]) ** 2 + tr_var)
    eff = dict(phase2_raw=float(p2["effect_magnitude"]), phase2_se=float(p2["se"]),
               translation=dict(shift=tr_shift, extra_sd=math.sqrt(tr_var), **translation),
               phase2_translated=p2_obs, phase2_translated_sd=p2_sd, population_shift=shift_level,
               k_target=len(eff_tgt), k_general=len(eff_gen),
               target_trials=[r["nct"] for r in eff_tgt])
    re = lambda rows: stats.random_effects([r["effect"] for r in rows], [r["effect_se"] for r in rows])
    carried_m, carried_sd = p2_obs, p2_sd
    if shift_level in ("major", "minor") and eff_tgt and len(eff_gen) >= 2:
        t, g = re(eff_tgt), re(eff_gen)
        if t["mean"] > 0 and g["mean"] > 0:
            ratio = t["mean"] / g["mean"]
            se_log = math.sqrt((t["se"] / t["mean"]) ** 2 + (g["se"] / g["mean"]) ** 2)
            carried_m = p2_obs * ratio
            carried_sd = math.sqrt((p2_sd * ratio) ** 2 + (carried_m * se_log) ** 2)
            eff["population_ratio"] = dict(ratio=ratio, se_log=se_log, target_mean=t["mean"], k_target=t["k"],
                                           general_mean=g["mean"], k_general=g["k"])
    eff.update(phase2_carried_to_target=carried_m, phase2_carried_sd=carried_sd)
    if len(eff_tgt) >= 3:
        r_t = re(eff_tgt)
        eff["prior"] = dict(basis="target-population trials", **r_t)
        post_m, post_sd, w = stats.combine(r_t["mean"], r_t["pred_sd"], carried_m, carried_sd)
    elif "population_ratio" in eff or shift_level == "none":
        eff["prior"] = dict(basis="none: Phase 2 result carried to the target population" if "population_ratio" in eff
                            else "all same-class trials", k=len(eff_tgt))
        if shift_level == "none" and len(eff_all) >= 2:
            r_a = re(eff_all)
            eff["prior"].update(r_a)
            post_m, post_sd, w = stats.combine(r_a["mean"], r_a["pred_sd"], carried_m, carried_sd)
        else:
            post_m, post_sd, w = carried_m, carried_sd, 1.0
    else:
        eff["prior"] = dict(basis="none: no evidence in the target population", k=0)
        post_m, post_sd, w = carried_m, carried_sd * 2, 1.0
    k_ev = len(eff_tgt) + (len(eff_gen) if "population_ratio" in eff or shift_level == "none" else 0)
    p_eff = float(1 - norm.cdf((assumed_eff - post_m) / post_sd))
    eff.update(posterior_mean=post_m, posterior_sd=post_sd, weight_on_phase2=w,
               p80=(post_m - 1.2816 * post_sd, post_m + 1.2816 * post_sd),
               p_at_least_as_favorable=p_eff,
               label=stats.label(p_eff, k_ev + 1) if eff_tgt or shift_level == "none" else "Insufficient evidence")
    res["effect"] = eff

    # --- loss / dropout (registry: fraction not completing; definition may differ from the plan's)
    drops = [r["dropout"] for r in ev if r.get("use_for", {}).get("dropout") and r.get("dropout")]
    if len(drops) >= 3:
        lmu, lsd = stats.lognormal_predictive([max(d, 0.005) for d in drops])
        p_l = stats.prob_le(max(loss, 0.005), lmu, lsd)
        res["loss"] = dict(k=len(drops), median=math.exp(lmu), p_at_least_as_favorable=p_l,
                           label=stats.label(p_l, len(drops)),
                           caveat="registry measure is 'did not complete the study'; the plan's definition may differ")
        loss_real = min(math.exp(lmu), 0.5)
    else:
        res["loss"] = dict(k=len(drops), label="Insufficient evidence")
        loss_real = loss

    # --- placebo response (informational: the plan assumes a difference, not an arm value)
    pc = [r["placebo_change"] for r in ev if r.get("use_for", {}).get("placebo_response") and r.get("placebo_change") is not None]
    if pc:
        res["placebo_response"] = dict(k=len(pc), median=float(np.median(pc)), min=float(min(pc)), max=float(max(pc)))

    # --- impact
    n_eval_real = n_total / 2 * (1 - loss_real)
    res["realistic"] = dict(effect=post_m, effect_sd=post_sd, sd=sd_real, loss_rate=loss_real,
                            n_evaluable_per_arm=n_eval_real)
    res["assurance_realistic"] = stats.assurance(post_m, post_sd, sd_real, n_eval_real, alpha)
    res["power_at_realistic_point"] = stats.power(post_m, sd_real, n_eval_real, alpha)
    res["sensitivity"] = {
        "effect -> evidence-based": stats.power(post_m, assumed_sd, n_eval, alpha),
        "sd -> evidence-based": stats.power(assumed_eff, sd_real, n_eval, alpha),
        "loss -> evidence-based": stats.power(assumed_eff, assumed_sd, n_total / 2 * (1 - loss_real), alpha),
    }
    tp = float(design.get("target_power") or 0.8)
    n_pt = stats.n_per_arm(post_m, sd_real, tp, alpha)
    n_as = stats.n_for_assurance(post_m, post_sd, sd_real, tp, alpha)
    res["required"] = dict(
        target=tp,
        n_per_arm_for_target_power_at_realistic_effect=n_pt,
        n_randomized_total_power=None if math.isinf(n_pt) else math.ceil(2 * n_pt / (1 - loss_real)),
        n_per_arm_for_target_assurance=n_as,
        n_randomized_total_assurance=None if n_as is None else math.ceil(2 * n_as / (1 - loss_real)),
        max_assurance_any_n=stats.assurance(post_m, post_sd, sd_real, 20000, alpha))
    return res


def step_report(llm, design, res, popshift, ev):
    used = [dict(nct=r["nct"], drug=r.get("drug"), population=r["population_match"],
                 effect=None if r.get("effect") is None else round(r["effect"], 2),
                 sd=None if r.get("sd") is None else round(r["sd"], 2), use=r["use_for"], reason=r["reason"])
            for r in ev if any(r.get("use_for", {}).values())]
    prompt = f"""Write the PriorCheck audit report (Markdown) for a clinical statistician. Use ONLY the numbers in RESULTS
(round to 2 decimals, show probabilities as percentages); do not compute new numbers. Sections:
1. Verdict (2-3 sentences: realistic probability of success vs designed power, the assumption that matters most).
2. Assumption table: assumption | planned value | evidence (median or estimate, range, number of trials) | label.
   Label rule (pre-specified): probability that the true value is at least as favorable as planned: >=40% Supported,
   10-40% Optimistic, <10% Unsupported; fewer than 3 trials: Insufficient evidence.
3. Impact: assurance, power under each evidence-based assumption one at a time, sample size needed.
4. Population shift between Phase 2 and Phase 3 (from POPULATION); say which points rely on general medical knowledge.
5. Evidence used (NCT ids, why) and limitations (registry only, evidence cutoff, loss definition caveat, small k).
6. Points for the statistician to review.

DESIGN: {json.dumps({k: v for k, v in design.items() if not k.startswith('_') and k != 'quotes'})}
RESULTS: {json.dumps(res, default=float)}
POPULATION: {json.dumps(popshift)}
EVIDENCE TRIALS: {json.dumps(used)}

Return JSON: {{"report_markdown": str}}"""
    return llm.json("report", SYSTEM, prompt)["report_markdown"]


def check_numbers(report, allowed_objs):
    """Every number in the report must match a number in the inputs/results (as value or percentage, 2 dp)."""
    allowed = set()

    def walk(o):
        if isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, (list, tuple)):
            for v in o:
                walk(v)
        elif isinstance(o, str):
            for tok in re.findall(r"\d+(?:\.\d+)?", o):
                allowed.add(round(float(tok), 2))
        elif isinstance(o, (int, float)) and not isinstance(o, bool) and math.isfinite(o):
            for x in (o, -o, abs(o) * 100):
                for d in (0, 1, 2):
                    allowed.add(round(x, d))
    walk(allowed_objs)
    allowed |= {1, 2, 3, 4, 5, 6, 10, 12, 40, 52, 0, 100}
    bad = []
    for m in re.finditer(r"(?<![A-Za-z0-9_])-?\d+(?:\.\d+)?", report.replace(",", "")):
        tok = m.group(0)
        v = float(tok)
        if re.match(r"NCT\d+", report[max(0, m.start() - 3):m.end()]) or (1990 <= v <= 2035 and "." not in tok):
            continue
        dp = len(tok.split(".")[1]) if "." in tok else 0
        if round(v, dp) not in allowed and round(abs(v), dp) not in allowed:
            bad.append(tok)
    return sorted(set(bad))


# ---------------------------------------------------------------- orchestration
def run(case_dir, plan_file, out_dir):
    case_dir, out_dir = Path(case_dir), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    case = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))
    plan, phase2 = (case_dir / plan_file).read_text(encoding="utf-8"), (case_dir / "phase2.md").read_text(encoding="utf-8")
    llm = LLM(out_dir / "llm_calls.jsonl")
    save = lambda name, obj: (out_dir / name).write_text(json.dumps(obj, indent=1, default=str), encoding="utf-8")

    print("1 intake", flush=True)
    design = step_intake(llm, plan, phase2)
    save("1_design.json", design)
    print("2 search", flush=True)
    splan = step_search_plan(llm, design)
    outcome_rx = "|".join(re.escape(t) for t in splan.get("outcome_terms", []))
    cands, n_scanned = run_search(splan, case["evidence_cutoff"], set(case.get("exclude_nct", [])))
    save("2_search.json", dict(plan=splan, scanned=n_scanned, n_candidates=len(cands),
                               candidates=[{k: c[k] for k in ("nct", "score", "posted")} for c in cands]))
    print(f"  {len(cands)} candidates from {n_scanned} trials; screening top {MAX_SCREEN}", flush=True)
    top = cands[:MAX_SCREEN]
    print("3 population shift (effect modifiers)", flush=True)
    popshift = step_population(llm, design)
    save("3_population_shift.json", popshift)
    modifiers = [d for d in popshift.get("differences", []) if d.get("expected_effect_in_phase3") in ("smaller", "larger")]
    print("4 screening", flush=True)
    screened = step_screen(llm, design, top, outcome_rx, modifiers)
    strong = [m["factor"] for m in modifiers if m.get("strength") == "strong"]
    for t in screened:
        t["_study"] = next(c["study"] for c in top if c["nct"] == t["nct"])
        if strong:  # code decides the population match from the LLM's per-factor answers (strong modifiers only)
            mm = t.get("modifier_match") or {}
            t["population_match"] = "same" if all(mm.get(f) is True for f in strong) else "different"
    save("4_screening_rule.json", dict(strong_modifiers=strong))
    print("5 extraction + 6 statistics", flush=True)
    sign = 1 if design["endpoint"].get("benefit_direction") == "increase" else -1
    ev = extract(screened, sign, design["endpoint"].get("name") or "")
    save("4_5_evidence.json", ev)
    translation = load_translation(case.get("phase2_nct"))
    res = step_stats(design, ev, translation, popshift.get("overall_shift", "none"))
    save("6_results.json", res)
    print("7 report", flush=True)
    report = step_report(llm, design, res, popshift, ev)
    bad = check_numbers(report, [res, design, popshift,
                                 [{k: r.get(k) for k in ("effect", "sd", "n", "dropout", "placebo_change", "timepoint_weeks")} for r in ev]])
    (out_dir / "7_report.md").write_text(report, encoding="utf-8")
    save("7_number_check.json", dict(unmatched_numbers=bad))
    return design, ev, res, popshift, bad
