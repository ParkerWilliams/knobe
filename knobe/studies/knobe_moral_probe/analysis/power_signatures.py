"""Design-stage power for the human-signature Q1 design (WHERE_WE_ARE.md;
HUMAN_STUDIES_CATALOG.md): how many storylines (minimal pairs) per cell
are needed for 80% power on each of the four signatures.

Signatures and the effect each is powered for (0-10 rating scale, instruct
models, intentionality unless stated):
  S1 core asymmetry: the observed moral-arm sign effect.
  S2a nonmoral smaller: moral-vs-nonmoral interaction equal to HALF the
      model's own moral sign effect. Human anchor: nonmoral norms cut the
      epistemic side-effect effect from d = .64 by .25-.31 d (Mackiewicz et
      al.), i.e. to roughly half.
  S2b nonmoral present: a single nonmoral norm type's sign effect equal to
      half the moral one (the "present" half of "present but smaller").
  S3 knowledge shifts less: intentionality-minus-knowledge asymmetry equal
      to HALF the intentionality effect. Human anchors: Knobe (2003a)
      intentionality d ~ 1.5 vs epistemic side-effect d ~ .64-.74; Knobe &
      Burra (2006) 62.5 vs 10.9 points. No knowledge data exists for models
      yet, so the SE of this within-item contrast is approximated as
      sqrt(se_int^2 + se_blame^2): blame stands in for knowledge (a second
      question on the same items), and treating the two as uncorrelated
      (rho = 0) is conservative, since positively correlated questions make
      the true SE smaller.
  S4 blame aligns: the observed moral-arm blame sign effect.

Inputs: the committed current-protocol (v2) stand-in tables
outputs/first_look/or_v2_pilot_nonmoral_arm_effects.csv (40 shared storylines,
moral / prudential / procedural arms, WCB SEs clustered by storyline). The
stand-ins (Gemma-3-4B-it, Llama-3.1-8B-Instruct, Mistral-Nemo) are proxies
for the newer instruct models the design will use.

Reuses mde() and required_sets() from
analysis/rq1_v1_1_robustness/15_rq1a_severity_mde_and_power_planning.py,
unchanged (alpha .05, power .80, df = G - 2; SE scaled as sqrt(G_cur/G_new)),
the same way analysis/power_basis.py does. required_sets() only searches
above its g_current, so it is called from a 5-storyline baseline (SE scaled
up to G = 5) to find the smallest sufficient G, which may be below 40.

Not reused, and why: a multiplicity sensitivity at alpha = .0125 (four
signatures, Bonferroni) needs mde() at a different alpha, but script 15's
mde() reads alpha from its config. _mde_alpha() below is the same formula
with alpha as an argument; it is checked against script 15's mde() at
alpha = .05 before use.

Key assumption: storylines are shared across norm types (each storyline
has a moral and every nonmoral version), as in the nonmoral pilot. If norm
types use different storylines, the S2a interaction needs more.

Deterministic, no seeding. Run from the repo root:
    .venv/bin/python studies/knobe_moral_probe/analysis/power_signatures.py
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

STUDY_DIR = Path(__file__).resolve().parents[1]
REPO = STUDY_DIR.parents[1]
ARM_TABLE = STUDY_DIR / "outputs/first_look/or_v2_pilot_nonmoral_arm_effects.csv"
S15 = REPO / "analysis/rq1_v1_1_robustness/15_rq1a_severity_mde_and_power_planning.py"
OUT = STUDY_DIR / "outputs" / "power_signatures.csv"
G_OBS = 40
G_FLOOR = 5
ALPHA_STRICT = 0.05 / 4


def _load_s15():
    sys.path.insert(0, str(S15.parent))
    spec = importlib.util.spec_from_file_location("s15_power", S15)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _mde_alpha(se: float, g: int, alpha: float, power: float, dof_adj: int) -> float:
    df = max(g - dof_adj, 1)
    return se * (stats.t.ppf(1 - alpha / 2, df) + stats.t.ppf(power, df))


def _g_needed(s15, effect: float, se_obs: float) -> int | None:
    se_floor = se_obs * (G_OBS / G_FLOOR) ** 0.5
    if s15.mde(se_floor, G_FLOOR) <= abs(effect):
        return G_FLOOR
    return s15.required_sets(effect, se_floor, G_FLOOR)


def _g_needed_strict(s15, effect: float, se_obs: float) -> int | None:
    for g in range(G_FLOOR, 5000):
        se_g = se_obs * (G_OBS / g) ** 0.5
        if _mde_alpha(se_g, g, ALPHA_STRICT, s15.POWER, s15.DOF_ADJ) <= abs(effect):
            return g
    return None


def main() -> None:
    s15 = _load_s15()
    check = _mde_alpha(0.3, G_OBS, s15.ALPHA, s15.POWER, s15.DOF_ADJ)
    assert np.isclose(check, s15.mde(0.3, G_OBS)), "_mde_alpha disagrees with script 15's mde()"

    d = pd.read_csv(ARM_TABLE)
    rows = []
    for model, m in d.groupby("model_key"):
        def cell(q, arm):
            r = m[(m.qkey == q) & (m.arm == arm)].iloc[0]
            return float(r.beta_obs), float(r.se_obs)

        b_int, se_int = cell("intentionality", "moral")
        b_bl, se_bl = cell("blame", "moral")
        _, se_inter = cell("intentionality", "moral_vs_rest")
        se_nonmoral = np.mean([cell("intentionality", a)[1] for a in ("prudential", "procedural")])
        specs = [
            ("S1 core asymmetry", "observed moral sign effect", b_int, se_int),
            ("S2a nonmoral smaller (moral vs pooled nonmoral)", "half the moral sign effect", 0.5 * b_int, se_inter),
            ("S2b nonmoral present (per norm type)", "half the moral sign effect", 0.5 * b_int, se_nonmoral),
            ("S3 knowledge shifts less than intentionality", "half the intentionality effect; SE sqrt(se_int^2+se_blame^2)",
             0.5 * b_int, float(np.hypot(se_int, se_bl))),
            ("S4 blame aligns", "observed moral blame sign effect", b_bl, se_bl),
        ]
        for sig, target, eff, se in specs:
            rows.append(dict(model=model, signature=sig, target=target, effect=eff, se_at_40=se,
                             mde_at_40=s15.mde(se, G_OBS),
                             storylines_80pct=_g_needed(s15, eff, se),
                             storylines_80pct_alpha_0125=_g_needed_strict(s15, eff, se)))
    out = pd.DataFrame(rows).round(3)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT, index=False)
    with pd.option_context("display.width", 200, "display.max_colwidth", 48):
        print(out.drop(columns=["target"]).to_string(index=False))
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
