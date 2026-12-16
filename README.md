# PriorCheck

**Evidence-grounded audit of Phase 3 design assumptions** — HopeAI AI Clinical Developer Challenge, AI Statistician track
(Yatish Sikka).

PriorCheck reads a draft Phase 3 design and the sponsor's Phase 2 results, finds comparable earlier trials on
ClinicalTrials.gov (only results posted before the trial's start date), and checks each sample-size assumption
(treatment effect, variability, dropout) against that evidence. It corrects Phase 2 optimism (selection and Phase 2→3
translation), labels each assumption **Supported / Optimistic / Unsupported / Insufficient evidence** by a
pre-specified probability rule, and shows the impact: realistic probability of success vs designed power, which
assumption costs the most power, and the sample size needed to restore it.

**The LLM reads and judges; deterministic code searches and computes; the statistician reviews and decides.**

## Status

Working end-to-end prototype, demonstrated on one backtest case (dapagliflozin in type 2 diabetes with moderate renal
impairment, NCT02413398; its result is hidden from the pipeline). Formal evaluation on ≥30 unseen cases is planned
(Stage 3). See `experiments/` for development results.

## Layout

| Path | Contents |
|---|---|
| `src/priorcheck/pipeline.py` | The pipeline: intake, search plan, population shift, screening (LLM prompts are here), extraction, statistics, report, number check |
| `src/priorcheck/stats.py` | Statistics engine: random-effects pooling, normal–normal update, power, assurance, sample size, labels |
| `src/priorcheck/effects.py` | Extraction of drug-vs-placebo comparisons, group statistics and dropout from posted registry results |
| `src/priorcheck/llm.py` | Gemini REST client: JSON mode, retries, on-disk cache, per-call log (model version, tokens) |
| `scripts/fetch_subset.py` | Downloads the 24,445 randomized Phase 2/3 trials with posted results (ClinicalTrials.gov API v2) |
| `scripts/run_case.py` | Runs one audit and prints a backtest summary |
| `scripts/shrinkage_test.py` | Phase 2→3 shrinkage test on historical pairs |
| `scripts/exploration/` | Feasibility scripts: pair matching, registry coverage test |
| `data/cases/` | Backtest case inputs (plan synopses from the public protocol, Phase 2 summary, case settings) |
| `experiments/` | Development results: shrinkage test, review of the largest misses, coverage test |
| `outputs/` | Pipeline outputs for the backtest case, including every LLM call log |

## Running

```bash
pip install numpy scipy markdown pypdf
python scripts/fetch_subset.py                      # ~1.1 GB, about 15 minutes
echo GEMINI_API_KEY=... > .env                      # free key from aistudio.google.com
python scripts/run_case.py data/cases/dapagliflozin_ckd3a plan_B.md
```

## LLM configuration (challenge requirement)

| Item | Value |
|---|---|
| Provider | Google Gemini API (free tier), REST `generateContent` |
| Model | `gemini-3.6-flash` (set with `PRIORCHECK_MODEL`). The model version reported by the API is logged on every call (`outputs/**/llm_calls.jsonl`). |
| Settings | Temperature 0; JSON response mode; system instruction: use only the text given, quote exactly, null if missing |
| Calls per audit | Intake 1, search plan 1, population shift 1, screening 5 (8 trials per call), report 1 |
| Tools / retrieval | The LLM has no web or tool access. Retrieval is deterministic code over a local ClinicalTrials.gov snapshot; the LLM receives registry text and returns structured judgments. |
| Prompts | `src/priorcheck/pipeline.py` (`step_intake`, `step_search_plan`, `step_population`, `step_screen`, `step_report`) |
| Guardrails | Quotes verified against the source in code; every number in the report checked against the engine; evidence cutoff at trial start |

## Data

Public data only: ClinicalTrials.gov API v2 (results and public protocol documents). No patient-level data.
