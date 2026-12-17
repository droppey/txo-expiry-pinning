"""Run the whole study.

`run.py fetch`  download everything (intraday index takes hours the first time; rerun to resume)
`run.py check`  settlement-price and calendar checks, no results
`run.py mde`    minimum detectable effect from ordinary days only
`run.py`        results.json, site/data.js, figures, then the paper
`run.py paper`  only compile the PDF
"""
import sys

import pandas as pd

from study import net, options
from study.config import DATA_END, FETCH_END

FIRST_YEAR = 2012  # weekly TXO was first listed in 2012-11


def load_options() -> tuple[pd.DataFrame, pd.DataFrame, pd.DatetimeIndex]:
    end = pd.Timestamp(FETCH_END)
    rows = [r for y in range(FIRST_YEAR, end.year) for r in net.option_rows(year=y)]
    rows += [r for m in range(1, end.month + 1) for r in net.option_rows(month=(end.year, m))]
    oi = options.parse(rows)
    oi = oi[oi["date"] <= end]
    exp = options.expiries([r for y in range(FIRST_YEAR, end.year + 1) for r in net.fsp_table(y)])
    return oi, exp, options.trading_days(oi)


def study_days(oi: pd.DataFrame, days: pd.DatetimeIndex) -> pd.DatetimeIndex:
    start = options.start_day(oi, days)
    return days[(days >= start) & (days <= pd.Timestamp(DATA_END))]


def fetch() -> None:
    oi, exp, days = load_options()
    sample = study_days(oi, days)
    wanted = days[(days >= days[days < sample[0]][-1]) & (days <= sample[-1])]  # one extra day for T−1's close
    print(f"選擇權 {len(oi):,} 列，結算日 {exp['date'].nunique()} 天，研究期間 {sample[0]:%Y-%m-%d} 到 {sample[-1]:%Y-%m-%d}")
    for i, day in enumerate(wanted, 1):
        net.intraday(f"{day:%Y-%m-%d}")
        if i % 100 == 0 or i == len(wanted):
            print(f"盤中 {i}/{len(wanted)} 天", flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["fetch"]:
        fetch()
