# Shrinkage test v0

SMD scale; positive = benefit direction (or the Phase 2 direction when unknown). Target = Phase 3 estimate. 95% CIs: cluster bootstrap by Phase 2 trial (2000 reps).

## All evaluated pairs — 115 pairs, 35 distinct Phase 2 trials

| Predictor | Bias (pred − P3) | MSE* | MAE | 80% interval coverage | Mean predicted P(success) | Brier |
|---|---|---|---|---|---|---|
| raw | 0.288 [0.156, 0.446] | 0.817 [0.350, 1.494] | 0.627 | 0.270 [0.152, 0.372] | 0.97 | 0.151 [0.082, 0.238] |
| A | 0.216 [0.085, 0.369] | 0.775 [0.305, 1.448] | 0.592 | 0.304 [0.182, 0.410] | 0.93 | 0.136 [0.075, 0.213] |
| B | 0.214 [0.089, 0.362] | 0.767 [0.296, 1.435] | 0.584 | 0.313 [0.191, 0.417] | 0.94 | 0.134 [0.074, 0.209] |

Observed Phase 3 success rate (one-sided p<0.025 in the Phase 2 direction): 0.86

Differences vs raw (negative = better for bias/MSE/Brier), 95% CI:
- A: ΔMSE [-0.071, -0.019], ΔBrier [-0.037, -0.002], Δbias [-0.090, -0.057]
- B: ΔMSE [-0.087, -0.022], ΔBrier [-0.039, -0.003], Δbias [-0.100, -0.055]

## Subset with an oriented same-endpoint prior (B2) — 47 pairs, 12 distinct Phase 2 trials

| Predictor | Bias (pred − P3) | MSE* | MAE | 80% interval coverage | Mean predicted P(success) | Brier |
|---|---|---|---|---|---|---|
| raw | 0.446 [0.213, 0.751] | 0.495 [0.270, 0.817] | 0.605 | 0.255 [0.056, 0.469] | 0.96 | 0.185 [0.079, 0.361] |
| A | 0.358 [0.117, 0.678] | 0.431 [0.228, 0.725] | 0.564 | 0.319 [0.100, 0.526] | 0.91 | 0.173 [0.074, 0.338] |
| B | 0.354 [0.127, 0.649] | 0.411 [0.212, 0.696] | 0.544 | 0.340 [0.130, 0.544] | 0.93 | 0.169 [0.072, 0.333] |
| B2 | 0.307 [0.095, 0.595] | 0.365 [0.183, 0.620] | 0.502 | 0.383 [0.219, 0.568] | 0.95 | 0.169 [0.072, 0.331] |

Observed Phase 3 success rate (one-sided p<0.025 in the Phase 2 direction): 0.83

Differences vs raw (negative = better for bias/MSE/Brier), 95% CI:
- A: ΔMSE [-0.115, -0.027], ΔBrier [-0.032, -0.000], Δbias [-0.106, -0.066]
- B: ΔMSE [-0.155, -0.036], ΔBrier [-0.039, -0.003], Δbias [-0.140, -0.056]
- B2: ΔMSE [-0.250, -0.046], ΔBrier [-0.040, -0.003], Δbias [-0.261, -0.045]

*MSE with Phase 3 sampling variance subtracted (estimates error against the true Phase 3 effect).

Pairs where shrunk (A) is closer to Phase 3 than raw: 0.72
Dose-matched pairs: 79/115; B fell back to A: 68
Median prior pool size A: 456
Endpoints: [('hba1c', 48), ('ldl', 21), ('body_weight', 15), ('panss', 7), ('migraine_days', 5), ('iga', 5), ('blood_pressure', 2), ('acr20', 2), ('pain', 2), ('exacerbation', 2), ('fev1', 2), ('ipss', 1), ('uc_remission', 1), ('pasi', 1), ('madrs_hamd', 1)]