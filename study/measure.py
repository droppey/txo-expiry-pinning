"""Per-day measures: the max-open-interest strike K*, the index path 13:00–13:30, and the move toward K*."""
import math

import numpy as np
import pandas as pd

from study.config import LOCAL_GAPS, LOW_OI_SHARE, MAX_GAP

SETTLE_FROM, SETTLE_TO, CLOSE = "13:00:00", "13:25:00", "13:30:00"


def _pick(book: pd.DataFrame, score: pd.Series, prev_close: float, best: str) -> float:
    """Strike with the best score; ties go to the strike nearest prev_close, then to the lower one."""
    top = score.max() if best == "max" else score.min()
    tied = book.loc[score == top, "strike"]
    return float(min(tied, key=lambda k: (abs(k - prev_close), k)))


def k_star(oi: pd.DataFrame, prev_close: float, kind: str = "total") -> float:
    if kind == "total":
        return _pick(oi, oi["call_oi"] + oi["put_oi"], prev_close, "max")
    if kind == "call":
        return _pick(oi, oi["call_oi"], prev_close, "max")
    if kind == "put":
        return _pick(oi, oi["put_oi"], prev_close, "max")
    if kind == "max_pain":
        k = oi["strike"].to_numpy()
        # payout to option holders if the index settles at each strike K (rows: K, columns: strike k)
        calls = (np.maximum(k[:, None] - k[None, :], 0) * oi["call_oi"].to_numpy()).sum(axis=1)
        puts = (np.maximum(k[None, :] - k[:, None], 0) * oi["put_oi"].to_numpy()).sum(axis=1)
        return _pick(oi, pd.Series(calls + puts, index=oi.index), prev_close, "min")
    raise ValueError(kind)


def k_local(oi: pd.DataFrame, i1300: float, prev_close: float, gaps: float = LOCAL_GAPS) -> float:
    """Post hoc: the largest-OI strike within `gaps` strike gaps of the 13:00 index (gap measured at the nearest strike)."""
    dist = (oi["strike"] - i1300).abs()
    atm = oi.loc[dist.idxmin(), "strike"]
    return k_star(oi[dist <= gaps * spacing(oi, atm)], prev_close)


def spacing(oi: pd.DataFrame, k: float) -> float:
    others = oi.loc[oi["strike"] != k, "strike"]
    return float((others - k).abs().min())


def concentration(oi: pd.DataFrame, k: float) -> float:
    total = oi["call_oi"] + oi["put_oi"]
    return float(total[oi["strike"] == k].sum() / total.sum())


def settlement_mean(ticks: list[tuple[str, float]]) -> float:
    """TAIFEX's rule: every quote after 13:00:00 up to 13:25:00, plus the last (closing) quote, simple average."""
    if not ticks:
        return math.nan
    inside = [v for t, v in ticks if SETTLE_FROM < t <= SETTLE_TO]
    return (sum(inside) + ticks[-1][1]) / (len(inside) + 1)


def index_at_1300(ticks: list[tuple[str, float]]) -> float:
    before = [v for t, v in ticks if t <= SETTLE_FROM]
    return before[-1] if before else math.nan


def _secs(t: str) -> int:
    h, m, s = map(int, t.split(":"))
    return h * 3600 + m * 60 + s


def max_gap_seconds(ticks: list[tuple[str, float]]) -> int:
    """Longest wait between quotes from 13:00:00 to 13:30:00, counting from the last quote at or before 13:00."""
    times = [_secs(t) for t, _ in ticks if t <= CLOSE]
    start = max((s for s in times if s <= _secs(SETTLE_FROM)), default=_secs(SETTLE_FROM))
    points = [start] + [s for s in times if s > start] + [_secs(CLOSE)]
    return max(b - a for a, b in zip(points, points[1:]))


def _move(i1300: float, s: float, k: float, g: float) -> float:
    return (s - i1300) * math.copysign(1, k - i1300) / g if k != i1300 else 0.0


def day_row(day: pd.Timestamp, is_expiry: bool, oi: pd.DataFrame | None, prev_close: float,
            ticks: list[tuple[str, float]]) -> dict:
    i1300 = index_at_1300(ticks)
    s = settlement_mean(ticks) if ticks else math.nan
    # 沒有 13:30 收盤或沒有 13:00 以前的價，結算價就算不準：13:25 的價會被當成收盤算兩次
    broken = not ticks or ticks[-1][0] != CLOSE or math.isnan(i1300)
    row = {"date": day, "expiry": bool(is_expiry), "weekday": day.day_of_week, "i1300": i1300, "s": s,
           "gap_flag": broken or max_gap_seconds(ticks) > MAX_GAP, "missing_oi": oi is None}
    names = ["k_star", "g", "d0", "d1", "m", "pull", "conc", "total_oi",
             "k_call", "k_put", "k_pain", "m_call", "m_put", "m_pain", "k_local", "d0_local", "m_local", "m_bps"]
    if oi is None or math.isnan(i1300):
        return row | dict.fromkeys(names, math.nan)
    k = k_star(oi, prev_close)
    g = spacing(oi, k)
    d0, d1 = abs(i1300 - k) / g, abs(s - k) / g
    row |= {"k_star": k, "g": g, "d0": d0, "d1": d1, "m": _move(i1300, s, k, g), "pull": d0 - d1,
            "conc": concentration(oi, k), "total_oi": int((oi["call_oi"] + oi["put_oi"]).sum())}
    for kind, tag in (("call", "call"), ("put", "put"), ("max_pain", "pain")):
        kk = k_star(oi, prev_close, kind)
        row[f"k_{tag}"] = kk
        row[f"m_{tag}"] = _move(i1300, s, kk, spacing(oi, kk))
    kl = k_local(oi, i1300, prev_close)
    gl = spacing(oi, kl)
    row |= {"k_local": kl, "d0_local": abs(i1300 - kl) / gl, "m_local": _move(i1300, s, kl, gl),
            "m_bps": row["m"] * g / i1300 * 1e4}
    return row


def flag_low_oi(table: pd.DataFrame, share: float = LOW_OI_SHARE) -> pd.Series:
    """True where total_oi is below `share` of that calendar year's median."""
    median = table.groupby(table["date"].dt.year)["total_oi"].transform("median")
    return table["total_oi"] < median * share
