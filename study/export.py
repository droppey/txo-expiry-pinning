"""Everything the site and the paper show, as one JSON payload."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from study import stats
from study.config import MAIN_D0, MIN_D0, REFORM

EDGES = np.arange(-3, 3.001, 0.25)  # histogram of m, in strike gaps; values outside fall off the ends
DID_FROM = "2023-01"                 # two and a half years before the Friday reform


def _excluded(days: pd.DataFrame, flag: str) -> dict:
    return {"expiry": int(days.loc[days["expiry"], flag].sum()), "other": int(days.loc[~days["expiry"], flag].sum())}


def filters(days: pd.DataFrame) -> list[dict]:
    """How the full calendar narrows to the main sample, one exclusion rule at a time."""
    rules = [("all", True), ("gap", ~days["gap_flag"]), ("missing_oi", ~days["missing_oi"]), ("low_oi", ~days["low_oi"]),
             ("min_d0", days["d0"] >= MIN_D0), ("max_d0", days["d0"] <= MAIN_D0)]
    keep, out = pd.Series(True, index=days.index), []
    for step, rule in rules:
        keep &= rule
        out.append({"step": step, "expiry": int((keep & days["expiry"]).sum()), "other": int((keep & ~days["expiry"]).sum())})
    return out


def summary(days: pd.DataFrame, mde_g: float) -> dict:
    """Index points, main sample unless noted; dist_all_median uses every distance at 13:00."""
    main, wide = stats.sample(days), stats.sample(days, d0_max=None)
    out = {}
    for key, flag in (("expiry", True), ("other", False)):
        d, w = main[main["expiry"] == flag], wide[wide["expiry"] == flag]
        move = d["s"] - d["i1300"]
        out[key] = {"index": d["i1300"].mean(), "g": d["g"].mean(), "dist": (d["k_star"] - d["i1300"]).abs().mean(),
                    "dist_all_median": (w["k_star"] - w["i1300"]).abs().median(), "above": (d["k_star"] > d["i1300"]).mean(),
                    "move_mean": move.mean(), "move_sd": move.std(),
                    # 穩健性檢定的另外三個目標，在主要樣本裡落在指數下方的比例
                    "put_below": (d["k_put"] < d["i1300"]).mean(), "pain_below": (d["k_pain"] < d["i1300"]).mean(),
                    "call_below": (d["k_call"] < d["i1300"]).mean()}
    bps = mde_g * main["g"] / main["i1300"] * 1e4
    out["mde_bps"] = [bps.min(), bps.max()]
    return out


def build(days: pd.DataFrame, tests: list[dict], mde: dict, example_date: str,
          example_ticks: list[tuple[str, float]]) -> dict:
    main = stats.sample(days)
    ex = days.loc[days["date"] == pd.Timestamp(example_date)].iloc[0]
    hist = {k: (np.histogram(main.loc[main["expiry"] == flag, "m"], EDGES)[0] / (main["expiry"] == flag).sum()).tolist()
            for k, flag in (("expiry", True), ("other", False))}
    wide = stats.sample(days, d0_max=None)  # 跟事後探索的 DiD 用同一個樣本
    month = wide["date"].dt.strftime("%Y-%m")
    recent = wide[month >= DID_FROM]
    post = recent["date"] >= pd.Timestamp(REFORM)
    fri = recent[(recent["weekday"] == 4) & (post | ~recent["expiry"])].groupby(month)["m"].mean()
    mon_tue = recent[recent["weekday"].isin([0, 1]) & ~recent["expiry"]].groupby(month)["m"].mean()
    months = sorted(set(month[month >= DID_FROM]))
    return {
        "meta": {"start": f"{days['date'].min():%Y-%m-%d}", "end": f"{days['date'].max():%Y-%m-%d}",
                 "reform": REFORM, "n_days": len(days), "n_expiry": int(days["expiry"].sum()),
                 "n_other": int((~days["expiry"]).sum()),
                 "n_main_expiry": int(main["expiry"].sum()), "n_main_other": int((~main["expiry"]).sum()),
                 "excluded": {"gap": _excluded(days, "gap_flag"), "missing_oi": _excluded(days, "missing_oi"),
                              "low_oi": _excluded(days, "low_oi")}},
        "mde": mde,
        "filters": filters(days),
        "summary": summary(days, mde["mde_g"]),
        "tests": tests,
        "by_year": stats.by_year(main),
        "example_day": {"date": example_date, "ticks": [list(t) for t in example_ticks], "k_star": ex["k_star"],
                        "g": ex["g"], "i1300": ex["i1300"], "s": ex["s"], "fsp": ex["fsp"]},
        "distribution": {"edges": EDGES.tolist(), **hist},
        "did_series": {"month": months, "friday": [fri.get(m, np.nan) for m in months],
                       "mon_tue": [mon_tue.get(m, np.nan) for m in months]},
    }


def clean(obj):
    if isinstance(obj, dict):
        return {k: clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(v) for v in obj]
    if isinstance(obj, (bool, np.bool_)):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        return None if np.isnan(obj) else round(float(obj), 6)
    return obj


def write_data_js(payload: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps(payload, ensure_ascii=False, allow_nan=False)
    path.write_text(f"window.DATA = {body};\n", encoding="utf-8", newline="\n")


def write_json(payload: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=1)
    path.write_bytes((body + "\n").encode("utf-8"))
