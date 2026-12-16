# PriorCheck Audit Report

## 1. Verdict
The planned Phase 3 trial demonstrates a realistic assurance (probability of success) of 82.69%, which exceeds the designed power of 80.47%, with a realistic point-estimate power of 99.67%. The primary driver of trial success is the treatment effect size assumption: translating Phase 2 data and target population evidence yields a realistic effect estimate of 0.44 (versus 0.30 planned), driving single-variable sensitivity power to 98.59%. However, the planned loss rate of 5.00% is overly optimistic compared to historical evidence (median 10.00%), reducing power to 78.46% when evaluated in isolation.

## 2. Assumption Table

| Assumption | Planned Value | Evidence (Median / Estimate, Range, Trials) | Label |
| :--- | :--- | :--- | :--- |
| **Treatment Effect** | 0.30 % | Estimate: 0.44 % (80% CI: 0.11 % to 0.77 %, k = 2 target trials) | Supported |
| **Standard Deviation (SD)** | 0.90 % | Median: 0.78 % (p10–p90: 0.64 % to 0.95 %, k = 4 trials) | Supported |
| **Loss Rate** | 5.00% | Median: 10.00% (p_at_least_as_favorable = 6.46%, k = 34 trials) | Unsupported |

*Note on Label Rules:* Supported (≥40% probability true value is at least as favorable as planned), Optimistic (10–40%), Unsupported (<10%), Insufficient Evidence (<3 target trials).

## 3. Impact Analysis
- **Overall Realistic Assurance:** 82.69%
- **Power at Realistic Point Estimates** (Effect = 0.44, SD = 0.78, Loss Rate = 10.00%): 99.67%
- **One-at-a-Time Assumption Sensitivity (Power):**
  - *Effect size under evidence* (0.44 vs 0.30 planned): 98.59%
  - *Standard deviation under evidence* (0.78 vs 0.90 planned): 90.25%
  - *Loss rate under evidence* (10.00% vs 5.00% planned): 78.46%
- **Sample Size Requirements:**
  - *To achieve 80.00% target power at realistic effect (0.44):* 49 per arm (109 total randomized)
  - *To achieve 80.00% target assurance:* 107 per arm (238 total randomized)
  - *Maximum achievable assurance at any sample size:* 95.23%

## 4. Population Shift (Phase 2 to Phase 3)

The overall population shift from Phase 2 to Phase 3 is classified as **major**.
- **Renal Function:** Phase 2 enrolled an unspecified/broad T2DM population, whereas Phase 3 targets CKD 3A (eGFR 45–59 mL/min/1.73m²). Expected effect in Phase 3 is smaller because SGLT2 inhibitors lower blood glucose via urinary glucose excretion, which declines significantly as eGFR decreases. *(Relies on general medical knowledge)*
- **Ethnicity / Region:** Phase 2 was conducted in Japanese subjects, whereas Phase 3 is in a general unrestricted population. Expected effect in Phase 3 is smaller as Japanese T2DM populations frequently demonstrate greater HbA1c reductions with SGLT2 inhibitors. *(Relies on general medical knowledge)*
- **Background Therapy:** Phase 2 enrolled treatment-naive subjects or those on 1–2 low-dose OADs, whereas Phase 3 requires a stable background anti-diabetic treatment regimen. Expected effect in Phase 3 is smaller because treatment-naive patients typically experience larger effect sizes. *(Relies on general medical knowledge)*
- **Baseline HbA1c Ceiling:** Phase 2 capped HbA1c at ≤10% (or ≤8% on OADs), whereas Phase 3 allows up to ≤11%. Expected effect in Phase 3 is larger due to higher baseline values permitting greater absolute HbA1c lowering. *(Relies on general medical knowledge)*

## 5. Evidence Used and Limitations
- **Target Population Trials (Effect & SD):** NCT01164501 (BI 10773) and NCT01064414 (canagliflozin) provided direct effect evidence in T2DM patients with moderate renal impairment.
- **Population-Matched Variability (SD, k = 4):** NCT01164501, NCT01064414, NCT01620489 (liraglutide), and NCT01087502 (linagliptin).
- **General Trial Pool (Loss Rate & Placebo Response):** 34 trials were used to estimate loss rate (median 10.00%) and 27 trials for placebo response.
- **Limitations:**
  - Data relies exclusively on clinical trial registries.
  - Subject to evidence cutoff timing.
  - Loss definition caveat: Registry measure is "did not complete the study", which may be broader than the protocol-planned definition ("failed to qualify for full analysis set due to missing baseline/post-baseline values").
  - Small number of target trials (k = 2) for direct effect calibration.

## 6. Points for Statistician Review
1. **Sample Size Optimization:** The planned sample size of 302 randomized subjects is conservative; 238 total randomized subjects are sufficient to achieve 80.00% assurance, and 109 randomized subjects achieve 80.00% power under the realistic effect estimate of 0.44.
2. **Dropout Rate Adjustment:** The planned loss rate of 5.00% is unsupported by historical trial data (median 10.00%, p_at_least_as_favorable = 6.46%). Consider adjusting the planned dropout inflation factor to 10.00%.
3. **Primary Endpoint Definition Reconciliation:** Review whether the MMRM analysis set handling of missing data aligns with study completion metrics reported in registry evidence.