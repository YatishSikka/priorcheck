"""Fixed statistics engine (no LLM). Continuous endpoint, two-arm parallel design, difference in means.

Conventions: effects are "benefit-oriented" (positive = better for patients, e.g. a larger HbA1c reduction).
"""
import math

import numpy as np
from scipy.stats import norm

LABELS = [(0.40, "Supported"), (0.10, "Optimistic"), (0.0, "Unsupported")]  # pre-specified rule


def label(p_at_least_as_favorable, k_evidence, min_k=3):
    if k_evidence < min_k:
        return "Insufficient evidence"
    for cut, name in LABELS:
        if p_at_least_as_favorable >= cut:
            return name
    return "Unsupported"


def random_effects(y, se):
    """DerSimonian-Laird. Returns mean, its SE, between-trial SD (tau), and the predictive SD for a new trial."""
    y, se = np.asarray(y, float), np.asarray(se, float)
    w = 1 / se ** 2
    mu_fe = np.sum(w * y) / np.sum(w)
    q = np.sum(w * (y - mu_fe) ** 2)
    c = np.sum(w) - np.sum(w ** 2) / np.sum(w)
    tau2 = max(0.0, (q - (len(y) - 1)) / c) if len(y) > 1 and c > 0 else 0.0
    ws = 1 / (se ** 2 + tau2)
    mu = float(np.sum(ws * y) / np.sum(ws))
    se_mu = float(math.sqrt(1 / np.sum(ws)))
    return dict(mean=mu, se=se_mu, tau=math.sqrt(tau2), pred_sd=math.sqrt(tau2 + se_mu ** 2), k=len(y))


def combine(prior_mean, prior_sd, obs, obs_sd):
    """Normal-normal update. Returns posterior mean, SD, and the weight given to the observation."""
    w = prior_sd ** 2 / (prior_sd ** 2 + obs_sd ** 2)
    return prior_mean + w * (obs - prior_mean), math.sqrt(w * obs_sd ** 2), w


def power(delta, sd, n_per_arm, alpha=0.05):
    """Two-sided test, normal approximation."""
    if delta <= 0:
        return float(norm.cdf(-norm.ppf(1 - alpha / 2) + delta / (sd * math.sqrt(2 / n_per_arm))))
    return float(norm.cdf(delta / (sd * math.sqrt(2 / n_per_arm)) - norm.ppf(1 - alpha / 2)))


def assurance(post_mean, post_sd, sd, n_per_arm, alpha=0.05):
    """Probability of a significant result averaged over uncertainty in the true effect (closed form)."""
    se = sd * math.sqrt(2 / n_per_arm)
    return float(norm.cdf((post_mean - norm.ppf(1 - alpha / 2) * se) / math.sqrt(se ** 2 + post_sd ** 2)))


def n_per_arm(delta, sd, target_power=0.8, alpha=0.05):
    if delta <= 0:
        return math.inf
    return math.ceil(2 * ((norm.ppf(1 - alpha / 2) + norm.ppf(target_power)) * sd / delta) ** 2)


def n_for_assurance(post_mean, post_sd, sd, target=0.8, alpha=0.05, n_max=20000):
    """Smallest n per arm giving the target assurance (None if not reachable: too much effect uncertainty)."""
    if assurance(post_mean, post_sd, sd, n_max, alpha) < target:
        return None
    lo, hi = 2, n_max
    while lo < hi:
        mid = (lo + hi) // 2
        if assurance(post_mean, post_sd, sd, mid, alpha) >= target:
            hi = mid
        else:
            lo = mid + 1
    return lo


def lognormal_predictive(values):
    """Predictive distribution for a new trial's value from past trials' values (log scale): mean, sd of log."""
    lv = np.log(np.asarray(values, float))
    return float(lv.mean()), float(lv.std(ddof=1)) if len(lv) > 1 else 0.0


def prob_le(x, log_mu, log_sd):
    if log_sd <= 0:
        return 1.0 if math.log(x) >= log_mu else 0.0
    return float(norm.cdf((math.log(x) - log_mu) / log_sd))
