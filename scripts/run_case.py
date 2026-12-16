"""Run the PriorCheck pipeline on one case/plan and print a summary plus the backtest against the real Phase 3.

Usage: python scripts/run_case.py data/cases/dapagliflozin_ckd3a plan_A.md
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from priorcheck.pipeline import run  # noqa: E402


def main(case_dir, plan_file):
    case_dir = Path(case_dir)
    out = ROOT / "outputs" / case_dir.name / Path(plan_file).stem
    design, ev, res, pop, bad = run(case_dir, plan_file, out)
    case = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))
    e = res["effect"]
    used = lambda key: sum(1 for r in ev if r.get("use_for", {}).get(key))
    print(f"\n=== {case_dir.name} / {plan_file} -> {out}")
    print(f"screened {len(ev)} trials; used for effect {used('effect')}, variability {used('variability')}, "
          f"dropout {used('dropout')}, placebo {used('placebo_response')}")
    print(f"intake unverified quotes: {len(design.get('_unverified_quotes', []))}; "
          f"screening quotes verified: {sum(r['quote_verified'] for r in ev)}/{len(ev)}")
    print(f"effect: planned {res['assumed']['effect']:.2f} | prior {e['prior'].get('basis')} k={e['prior'].get('k')} "
          f"mean={e['prior'].get('mean', float('nan')):.2f} | Phase 2 {e['phase2_raw']:.2f} -> translated "
          f"{e['phase2_translated']:.2f} | posterior {e['posterior_mean']:.2f} ± {e['posterior_sd']:.2f} "
          f"| P(>= planned) {e['p_at_least_as_favorable']:.0%} -> {e['label']}")
    print(f"SD: planned {res['assumed']['sd']} | {res['sd']}")
    print(f"loss: planned {res['assumed']['loss_rate']} | {res['loss']}")
    print(f"designed power {res['designed_power']:.0%} | realistic assurance {res['assurance_realistic']:.0%} | "
          f"sensitivity {json.dumps({k: round(v, 2) for k, v in res['sensitivity'].items()})}")
    print(f"required: {res['required']}")
    print(f"population shift: {pop.get('overall_shift')} - {pop.get('summary')}")
    print(f"report numbers not found in results: {bad}")
    a = case["actual_phase3"]
    print(f"\nBACKTEST (hidden from the pipeline): actual Phase 3 effect {abs(a['effect_hba1c_pct']):.2f} "
          f"(SE {a['se']}); PriorCheck 80% interval {e['p80'][0]:.2f} to {e['p80'][1]:.2f}; "
          f"planned {res['assumed']['effect']:.2f}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
