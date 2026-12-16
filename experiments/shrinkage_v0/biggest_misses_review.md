# Review of the 10 biggest misses (shrinkage test v0)

One miss per Phase 2 program, ranked by |adjusted Phase 2 − Phase 3| on the SMD scale. Details: `biggest_misses.txt`.

| # | Drug | Phase 2 → Phase 3 | Why they differ | Type |
|---|---|---|---|---|
| 1, 2 | Evolocumab | LDL-C lowering → mechanistic study of LDL apoB catabolic rate (n=20/arm) | Different endpoint; my endpoint regex matched "LDL" | Pairing error |
| 3 | Evolocumab | Japanese adults on statins → children 10–17 with familial hypercholesterolemia | Different population | Design difference |
| 4 | Semaglutide | Daily injection, dose-finding → oral tablet, lowest dose (3 mg) picked | Different formulation; dose rule picked the wrong arm | Design difference + dose-pick error |
| 5 | Evolocumab | Familial hypercholesterolemia → Chinese primary hypercholesterolemia | Different population (Phase 3 larger effect) | Design difference |
| 6 | Obicetrapib | Combination with ezetimibe → monotherapy on top of max therapy | Different treatment | Pairing error |
| 7 | Alirocumab | 8-week, with atorvastatin 80 mg → 24-week ITT, familial hypercholesterolemia | Different population, timepoint, analysis | Design difference |
| 8 | Dapagliflozin | Japanese, mostly treatment-naive → chronic kidney disease stage 3A | Different population (SGLT2 glucose effect is known to fall with kidney function) | Design difference |
| 9 | Linagliptin | Adults on metformin → children and adolescents | Different population | Design difference |
| 10 | Omarigliptin | Adults 18–70 → young adults 18–45 (large placebo response) | Different population | Design difference |

**Summary:** none of the 10 is explained by chance alone. 3 are pairing/extraction errors (wrong endpoint, combination vs monotherapy, wrong dose arm), 7 are Phase 3 trials in a different population or with a different formulation/timepoint (children, kidney disease, other regions). All 10 are visible in the registry text (title, eligibility, group names), so an LLM comparability check reading that text should catch them.

**Implications:**
1. Evaluation (Stage 3): pre-specify a comparability check (LLM, rules written in advance) to keep only Phase 3 trials that test the same treatment, endpoint and population as the Phase 2; report results with and without it. Do not drop pairs by hand after seeing errors.
2. Product: add a "population shift" check: when the planned Phase 3 population differs from the Phase 2 one (e.g. kidney impairment), look for evidence on how the effect changes in that population and widen uncertainty.
3. Dose selection must be done by reading arm descriptions (LLM), not the v0 dose-token rule.
