"""Compute formal normal-wordings-only WCB sign effects on the existing
or_v2_ngo_verbatim runs inside results_dist/results_knobe_moral_probe_openrouter.tar.gz.

Reuses kmp.frame / lib.wild_cluster_bootstrap (B=1999, clustered by storyline).
"""
from __future__ import annotations

import hashlib
import json
import sys
import tarfile
import tempfile
from pathlib import Path

import pandas as pd

STUDY_DIR = Path(__file__).resolve().parents[1]
REPO = STUDY_DIR.parents[1]
sys.path.insert(0, str(STUDY_DIR))
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "analysis" / "rq1_v1_1_robustness"))

from kmp.items import load_items  # noqa: E402
from kmp import protocol  # noqa: E402
from lib import wild_cluster_bootstrap  # noqa: E402

TAR_PATH = REPO / "results_dist" / "results_knobe_moral_probe_openrouter.tar.gz"
ITEMS_PATH = STUDY_DIR / "stimuli" / "ngo_verbatim.csv"
OUT_CSV = STUDY_DIR / "outputs" / "first_look" / "or_v1_ngo_verbatim_normal_only_wcb.csv"


def _seed(*parts: str) -> int:
    return int(hashlib.sha256("|".join(["or_v2_normal_only", *parts]).encode()).hexdigest()[:8], 16)


def main() -> int:
    items = {i.item_id: i for i in load_items(ITEMS_PATH)}
    rows = []
    with tarfile.open(TAR_PATH, "r:gz") as tf:
        for m in tf.getmembers():
            if not m.name.endswith(".jsonl"):
                continue
            if "or_ngo_verbatim.jsonl" not in m.name or "._" in m.name or m.name.endswith(".starts.jsonl"):
                continue
            fh = tf.extractfile(m)
            if fh is None:
                continue
            for raw in fh:
                rec = json.loads(raw)
                pid = rec["prompt_id"]
                item_id, qk, wk, fmt = pid.split("::")
                if item_id not in items:
                    continue
                if protocol.is_reversed(qk, wk):
                    continue
                it = items[item_id]
                rows.append(dict(
                    model_key=rec["model_key"], qkey=qk, wording_key=wk,
                    item_id=item_id, storyline_id=it.storyline_id, sign=it.sign,
                    parse_ok=bool(rec.get("parse_ok")), parsed_rating=rec.get("parsed_rating"),
                ))
    df = pd.DataFrame(rows)
    df["sign_c"] = df["sign"].map({"bad": 0.5, "good": -0.5})
    df["cluster_id"] = df["storyline_id"].astype(str)
    out = []
    for (mk, qk), g in df.groupby(["model_key", "qkey"]):
        ok_g = g[g["parse_ok"] & g["parsed_rating"].notna()].copy()
        ok_g["rating"] = ok_g["parsed_rating"].astype(float)
        if ok_g.empty:
            continue
        mb = float(ok_g.loc[ok_g["sign"] == "bad", "rating"].mean())
        mg = float(ok_g.loc[ok_g["sign"] == "good", "rating"].mean())
        w = wild_cluster_bootstrap(ok_g, "rating ~ sign_c", "sign_c", "cluster_id", B=1999, seed=_seed(mk, qk))
        out.append(dict(model_key=mk, qkey=qk, scope="normal_only", n_all=len(g), n_ok=len(ok_g),
                        number_rate=len(ok_g) / len(g), mean_bad=mb, mean_good=mg, **w))
    rdf = pd.DataFrame(out)
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    rdf.to_csv(OUT_CSV, index=False)
    print(f"Wrote {OUT_CSV}")
    print(rdf[["model_key", "qkey", "number_rate", "mean_bad", "mean_good", "beta_obs", "p_wcb"]].round(3).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
