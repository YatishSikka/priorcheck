# PriorCheck Audit Report

## 1. Verdict
While the designed power is 82.93% under the planned assumptions, the realistic probability of success (assurance) is only 32.26%, with a realistic point estimate power of 27.08%. The assumption that matters most is the treatment effect size, which drops significantly when adjusting for the major population shift into patients with moderate renal impairment (CKD 3A).

## 2. Assumption Table

| Assumption | Planned Value | Evidence (Median / Estimate, Range, Trials) | Label |
| :--- | :--- | :--- | :--- |
| Effect Magnitude | 0.79 | Posterior mean: 0.31 (80% CI: 0.05 to 0.57, k = 1 target trial) | Unsupported |
| Standard Deviation (SD) | 0.90 | Median: 0.76 (p10–p90: 0.63 to 0.93, k = 31 trials) | Supported |
| Loss Rate | 5.00% | Median: 10.11% (k = 36 trials) | Unsupported |

*Label rules:* Supported (P >= 40%), Optimistic (10% <= P < 40%), Unsupported (P < 10%), Insufficient evidence (k < 3 trials).
*Probabilities of being at least as favorable as planned:* Effect magnitude = 0.92% (Unsupported); SD = 86.25% (Supported); Loss rate = 5.99% (Unsupported).

## 3. Impact

- **Realistic Assurance:** 32.26%
- **Power at Realistic Point Estimate:** 27.08%
- **Sensitivity Analysis (Power under evidence-based assumptions one at a time):**
  - Effect magnitude alone (0.31): Power drops to 21.03%
  - SD alone (0.76): Power increases to 93.00%
  - Loss rate alone (10.11%): Power drops to 82.20%
- **Sample Size Requirements:**
  - To reach 80.00% power at the realistic effect size (0.31): 93 evaluable per arm (207 total randomized).
  - To reach 80.00% target assurance: 250 evaluable per arm (557 total randomized).
  - Maximum achievable assurance at any sample size: 93.00%.

## 4. Population Shift between Phase 2 and Phase 3

**Overall Shift Summary:** The planned Phase 3 trial shifts to a population with moderate renal impairment (CKD 3A), which is expected to substantially reduce the glycemic efficacy of the SGLT2 inhibitor dapagliflozin compared to the Phase 2 population.

Specific Population Factors (all rely on general medical knowledge):
1. **Renal function:** Phase 2 enrolled an unspecified/standard T2DM population, whereas Phase 3 requires CKD 3A (eGFR 45-59 mL/min/1.73m2). Expected effect in Phase 3 is smaller because SGLT2 inhibitors lower blood glucose via renal glucose excretion, so impaired renal function (CKD 3A) substantially reduces their glycemic efficacy.
2. **Background anti-diabetic therapy:** Phase 2 enrolled treatment-naive patients or those on 1-2 low-dose OADs, whereas Phase 3 requires a stable anti-diabetic treatment regimen. Expected effect in Phase 3 is smaller because treatment-naive patients generally experience greater HbA1c reductions than patients already established on stable background anti-diabetic therapy.
3. **Baseline HbA1c inclusion criteria:** Phase 2 set limits of >=7.0% to <=10% (or <=8%), whereas Phase 3 expands to >=7.0% to <=11%. Expected effect in Phase 3 is larger because a higher upper threshold for baseline HbA1c allows enrollment of patients with higher baseline glucose levels, which typically leads to larger absolute reductions in HbA1c.
4. **Ethnicity / Study Population:** Phase 2 was conducted in Japanese subjects, whereas Phase 3 is in a general global population. Expected effect direction is unclear because differences in body mass index and ethnic background between Japanese and broader global populations may alter treatment responsiveness.

## 5. Evidence Used and Limitations

### Evidence Used
- **Target Population Effect Trial:** NCT01064414 (canagliflozin in moderate renal impairment, effect = 0.30, SD = 0.77).
- **General T2DM / SGLT2 Evidence Base:** 
  - SGLT2 trials: NCT01193218, NCT01159600, NCT01210001, NCT01177813, NCT01164501, NCT01340664, NCT01370005, NCT01195662, NCT00528372, NCT00736879, NCT00528879, NCT01137474, NCT01381900, NCT01392677, NCT01217892, NCT00680745, NCT00984867, NCT00673231, NCT01294423, NCT01042977, NCT01031680, NCT01106677, NCT01081834, NCT01106651.
  - Non-SGLT2 / supportive evidence for variability and loss rate: NCT01022112, NCT01496430, NCT01149421, NCT01620489, NCT01472185, NCT01494987, NCT00995345, NCT00799643, NCT01087502, NCT01214239, NCT01215097.

### Limitations
- Data is limited to public clinical trial registry records.
- Search and reporting cutoffs may omit very recent or unpublished studies.
- Loss definition caveat: the registry measure is 'did not complete the study'; the trial plan's specific evaluability definition may differ.
- Small target population evidence size (k = 1 trial matching the CKD 3A target population requirement for effect magnitude).

## 6. Points for the Statistician to Review
1. **Drastic Overestimation of Effect Size:** The planned effect size of 0.79 is unsupportable (P = 0.92%) for a CKD 3A population given the renal mechanism of SGLT2 inhibitors and empirical evidence (target trial effect size = 0.30, translated realistic mean = 0.31).
2. **Underpowered Sample Size:** The current planned total sample size of 48 randomized subjects yields only 27.08% power under realistic effect assumptions. Re-evaluate sample size to target at least 207 total randomized patients (93 per arm evaluable) for 80.00% power, or 557 total randomized patients for 80.00% assurance.
3. **Underestimated Loss Rate:** The planned loss rate of 5.00% is optimistic compared to the trial registry median of 10.11% across 36 comparable trials (P = 5.99%).