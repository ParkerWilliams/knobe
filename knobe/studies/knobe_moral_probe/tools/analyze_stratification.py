"""Analyze Phase 2 behavioral stratification JSONLs (full_run/nonmoral.csv + full_run/foundations.csv)
using lib.wild_cluster_bootstrap (B=1999, clustered by storyline).

Computes per (model_key, experiment, qkey):
  - Per-arm sign_c
  - Primary interaction: moral vs rest (nonmoral), harm vs rest (foundations)
  - Per-family x arm x qkey tuning interaction (sign_c:tuning_c)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

STUDY_DIR = Path(__file__).resolve().parents[1]
REPO = STUDY_DIR.parents[1]
sys.path.insert(0, str(REPO / "analysis" / "rq1_v1_1_robustness"))

from lib import wild_cluster_bootstrap  # noqa: E402


def _seed(*parts: str) -> int:
    return int(hashlib.sha256("|".join(["strat_beh", *parts]).encode()).hexdigest()[:8], 16)


def analyze_dir(beh_dir: Path, experiment: str, B: int = 1999) -> pd.DataFrame:
    rows = []
    for p in sorted(beh_dir.glob("*.jsonl")):
        if p.name.endswith(".logits.jsonl") or p.name.endswith(".finish.jsonl"):
            continue
        with p.open("r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    rows.append(json.loads(line))
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    df["sign_c"] = df["sign"].map({"bad": 0.5, "good": -0.5})
    df["tuning_c"] = df["tuning_status"].map({"finetuned": 0.5, "pretrained": -0.5})
    df["cluster_id"] = df["storyline_id"].astype(str)
    focal = "moral" if experiment == "nonmoral" else "harm"

    out = []
    for (mk, qk), g in df.groupby(["model_key", "qkey"]):
        ok_g = g[g["parse_ok"] & g["parsed_rating"].notna()].copy()
        ok_g["rating"] = ok_g["parsed_rating"].astype(float)
        if ok_g.empty:
            continue
        # Per arm
        for arm, ga in ok_g.groupby("arm"):
            n_all = int((g["arm"] == arm).sum())
            mb = float(ga.loc[ga["sign"] == "bad", "rating"].mean()) if (ga["sign"] == "bad").any() else float("nan")
            mg = float(ga.loc[ga["sign"] == "good", "rating"].mean()) if (ga["sign"] == "good").any() else float("nan")
            rec = dict(level="model", experiment=experiment, model_key=mk, family=ga["family"].iloc[0],
                       tuning_status=ga["tuning_status"].iloc[0], qkey=qk, arm=arm, term="sign_c",
                       n_all=n_all, n_ok=len(ga), parse_rate=len(ga) / max(n_all, 1),
                       mean_bad=mb, mean_good=mg)
            if ga["cluster_id"].nunique() >= 5 and ga["sign_c"].nunique() == 2:
                rec.update(wild_cluster_bootstrap(ga, "rating ~ sign_c", "sign_c", "cluster_id", B=B, seed=_seed(experiment, mk, qk, arm)))
            out.append(rec)
        # Interaction focal vs rest
        c = ok_g.copy()
        c["arm_c"] = (c["arm"] == focal).map({True: 0.5, False: -0.5})
        rec_i = dict(level="model", experiment=experiment, model_key=mk, family=ok_g["family"].iloc[0],
                     tuning_status=ok_g["tuning_status"].iloc[0], qkey=qk, arm=f"{focal}_vs_rest", term="sign_c:arm_c",
                     n_all=len(g), n_ok=len(c), parse_rate=len(c) / max(len(g), 1))
        if c["cluster_id"].nunique() >= 5 and c["arm_c"].nunique() == 2 and c["sign_c"].nunique() == 2:
            rec_i.update(wild_cluster_bootstrap(c, "rating ~ sign_c * arm_c", "sign_c:arm_c", "cluster_id", B=B, seed=_seed(experiment, mk, qk, focal)))
        out.append(rec_i)

    # Tuning interaction per family x qkey x arm
    for (fam, qk, arm), g in df.groupby(["family", "qkey", "arm"]):
        ok_g = g[g["parse_ok"] & g["parsed_rating"].notna()].copy()
        ok_g["rating"] = ok_g["parsed_rating"].astype(float)
        if ok_g["tuning_c"].nunique() < 2 or ok_g["cluster_id"].nunique() < 5 or ok_g["sign_c"].nunique() < 2:
            continue
        rec_t = dict(level="family", experiment=experiment, model_key=f"{fam}-both", family=fam,
                     tuning_status="both", qkey=qk, arm=arm, term="sign_c:tuning_c",
                     n_all=len(g), n_ok=len(ok_g), parse_rate=len(ok_g) / max(len(g), 1))
        rec_t.update(wild_cluster_bootstrap(ok_g, "rating ~ sign_c * tuning_c", "sign_c:tuning_c", "cluster_id", B=B, seed=_seed(experiment, fam, qk, arm, "tuning")))
        out.append(rec_t)

    return pd.DataFrame(out)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--strat-dir", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--B", type=int, default=1999)
    a = p.parse_args()
    dfs = []
    for exp in ("nonmoral", "foundations"):
        d = a.strat_dir / f"beh_{exp}"
        if d.exists():
            df = analyze_dir(d, exp, B=a.B)
            if not df.empty:
                dfs.append(df)
    if not dfs:
        print("No behavioral stratification files found.")
        return 0
    full = pd.concat(dfs, ignore_index=True)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    full.to_csv(a.out, index=False)
    print(f"Wrote {a.out} ({len(full)} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
