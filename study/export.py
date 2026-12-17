"""Everything the site and the paper show, as one JSON payload."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from study import stats
from study.config import REFORM

EDGES = np.arange(-3, 3.001, 0.25)  # histogram of m, in strike gaps; values outside fall off the ends
DID_FROM = "2023-01"                 # two and a half years before the Friday reform


def _excluded(days: pd.DataFrame, flag: str) -> dict:
    return {"expiry": int(days.loc[days["expiry"], flag].sum()), "other": int(days.loc[~days["expiry"], flag].sum())}


def build(days: pd.DataFrame, tests: list[dict], mde: dict, example_date: str,
          example_ticks: list[tuple[str, float]]) -> dict:
    main = stats.sample(days)
    ex = days.loc[days["date"] == pd.Timestamp(example_date)].iloc[0]
    hist = {k: (np.histogram(main.loc[main["expiry"] == flag, "m"], EDGES)[0] / (main["expiry"] == flag).sum()).tolist()
            for k, flag in (("expiry", True), ("other", False))}
    wide = stats.sample(days, d0_max=None)  # 跟事後探索的 DiD 用同一個樣本
    month = wide["date"].dt.strftime("%Y-%m")
    recent = wide[month >= DID_FROM]
    fri = recent[recent["weekday"] == 4].groupby(month)["m"].mean()
    mon_tue = recent[recent["weekday"].isin([0, 1])].groupby(month)["m"].mean()
    months = sorted(set(month[month >= DID_FROM]))
    return {
        "meta": {"start": f"{days['date'].min():%Y-%m-%d}", "end": f"{days['date'].max():%Y-%m-%d}",
                 "reform": REFORM, "n_days": len(days), "n_expiry": int(days["expiry"].sum()),
                 "n_other": int((~days["expiry"]).sum()),
                 "n_main_expiry": int(main["expiry"].sum()), "n_main_other": int((~main["expiry"]).sum()),
                 "excluded": {"gap": _excluded(days, "gap_flag"), "missing_oi": _excluded(days, "missing_oi"),
                              "low_oi": _excluded(days, "low_oi")}},
        "mde": mde,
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
