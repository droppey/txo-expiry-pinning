"""Run the whole study.

`run.py fetch`  download everything (intraday index takes hours the first time; rerun to resume)
`run.py check`  settlement-price and calendar checks, no results
`run.py mde`    minimum detectable effect from ordinary days only
`run.py`        results.json, site/data.js, figures, then the paper
`run.py paper`  only compile the PDF
"""
import json
import sys
from pathlib import Path

import pandas as pd
import typst

from study import export, figures, measure, net, options, stats
from study.config import (DATA_END, EXAMPLE_DAY, FETCH_END, MDE_JSON, PAPER, PDF, PDF_TIMESTAMP, REFORM,
                          RESULTS_JSON, ROOT, SETTLE_SHARE, SETTLE_TOL)

OUT = ROOT / "site" / "data.js"

FIRST_YEAR = 2012  # weekly TXO was first listed in 2012-11


def official_fsp() -> list[tuple[str, str, float]]:
    end = pd.Timestamp(FETCH_END)
    return [r for y in range(FIRST_YEAR, end.year + 1) for r in net.fsp_table(y, from_month=10 if y == FIRST_YEAR else 1)]


def load_options() -> tuple[pd.DataFrame, pd.DataFrame, pd.DatetimeIndex]:
    end = pd.Timestamp(FETCH_END)
    # one file at a time, so only one year of raw rows is ever in memory
    parts = [options.parse(net.option_rows(year=y)) for y in range(FIRST_YEAR, end.year)]
    parts += [options.parse(net.option_rows(month=(end.year, m))) for m in range(1, end.month + 1)]
    oi = pd.concat(parts, ignore_index=True)
    oi["contract"] = oi["contract"].astype(str).astype("category")
    oi = oi[oi["date"] <= end]
    exp = options.expiries_from_oi(oi, official_fsp())
    return oi, exp, options.trading_days(oi)


def study_days(oi: pd.DataFrame, days: pd.DatetimeIndex) -> pd.DatetimeIndex:
    start = options.start_day(oi, days)
    return days[(days >= start) & (days <= pd.Timestamp(DATA_END))]


def fetch() -> None:
    oi, exp, days = load_options()
    sample = study_days(oi, days)
    wanted = days[(days >= days[days < sample[0]][-1]) & (days <= sample[-1])]  # one extra day for T−1's close
    print(f"選擇權 {len(oi):,} 列，結算日 {exp['date'].nunique()} 天，研究期間 {sample[0]:%Y-%m-%d} 到 {sample[-1]:%Y-%m-%d}", flush=True)
    for i, day in enumerate(wanted, 1):
        net.intraday(f"{day:%Y-%m-%d}")
        if i % 100 == 0 or i == len(wanted):
            print(f"盤中 {i}/{len(wanted)} 天", flush=True)


def build_days() -> pd.DataFrame:
    """One row per study day: K*, the 13:00–13:30 path and every exclusion flag. Rebuilt from the cache each run."""
    oi, exp, days = load_options()
    by_date = dict(tuple(oi.groupby("date")))
    fsp = exp.groupby("date")["fsp"].first()
    rows = []
    for day in study_days(oi, days):
        prev = days[days < day][-1]
        _, contracts = options.nearest(day, exp)
        book = options.prior_oi(day, contracts, by_date.get(prev, oi.iloc[:0]), days)
        prev_close = net.intraday(f"{prev:%Y-%m-%d}")[-1][1]
        row = measure.day_row(day, day in fsp.index, book, prev_close, net.intraday(f"{day:%Y-%m-%d}"))
        rows.append(row | {"fsp": fsp.get(day, float("nan")),
                           "monthly": bool(row["expiry"] and options.is_monthly(contracts))})
    table = pd.DataFrame(rows)
    table["low_oi"] = measure.flag_low_oi(table)
    return table


def check_contracts(oi: pd.DataFrame, exp: pd.DataFrame, days: pd.DatetimeIndex) -> None:
    """Every official expiry date is a trading day, and every contract trades for the last time on its expiry date.

    exp must be the official settlement table (options.expiries), not one derived from oi, or the check tests oi against itself.
    """
    last = oi.groupby("contract")["date"].max()
    for date, contract in exp.loc[exp["date"] <= days[-1], ["date", "contract"]].itertuples(index=False):
        if date not in days:
            raise ValueError(f"結算日 {date:%Y-%m-%d}（{contract}）不是交易日")
        if last.get(contract) != date:
            raise ValueError(f"{contract} 最後出現在 {last.get(contract)}，結算價表寫 {date:%Y-%m-%d}")


def check(days: pd.DataFrame) -> None:
    """Own settlement mean vs the official price, and the expiry calendar. Looks at no result."""
    e = days[days["expiry"]]
    off = e["fsp"].isna() | ((e["s"] - e["fsp"]).abs() > SETTLE_TOL)  # 沒有官方結算價也算不符
    if 1 - off.mean() < SETTLE_SHARE:
        worst = e.loc[off, ["date", "s", "fsp"]].head(10).to_string(index=False)
        raise ValueError(f"自己算的結算價和官方差超過 {SETTLE_TOL} 點的有 {off.mean():.1%}：\n{worst}")
    per_year = e.groupby(e["date"].dt.year).size()
    for year in range(2013, 2025):
        if not 48 <= per_year.get(year, 0) <= 56:
            raise ValueError(f"{year} 年有 {per_year.get(year, 0)} 個結算日")
    # 每個星期三（改制後加星期五）到期，遇休市順延到下一個交易日
    trading = pd.DatetimeIndex(days["date"])
    cal = pd.bdate_range(trading[0], trading[-1])
    due = cal[(cal.day_of_week == 2) | ((cal.day_of_week == 4) & (cal >= REFORM))]
    expected = pd.DatetimeIndex(trading[trading.searchsorted(due)].unique())
    actual = pd.DatetimeIndex(days.loc[days["expiry"], "date"])
    for name, wrong in (("該結算卻沒有", expected.difference(actual)), ("不該結算卻有", actual.difference(expected))):
        if len(wrong):
            raise ValueError(f"{name}結算日：{', '.join(wrong[:10].strftime('%Y-%m-%d'))}")
    for name, flag in (("盤中資料有缺口", "gap_flag"), ("前一天沒有未平倉", "missing_oi"), ("未平倉太少", "low_oi")):
        print(f"排除（{name}）：結算日 {int(days.loc[days['expiry'], flag].sum())} 天，"
              f"平常日 {int(days.loc[~days['expiry'], flag].sum())} 天")
    print(f"檢查通過：{len(e)} 個結算日，結算價差 ≤ {SETTLE_TOL} 點的比例 {1 - off.mean():.1%}")


def mde() -> None:
    """From ordinary days only: expiry days enter as a count, never with their moves."""
    main = stats.sample(build_days())
    other, n_expiry = main[~main["expiry"]], int(main["expiry"].sum())
    value = stats.mde(other, n_expiry)
    export.write_json({"mde_g": value, "n_expiry_assumed": n_expiry, "n_other": len(other)}, MDE_JSON)
    print(f"MDE = {value:.2f} 個履約價間距（結算日 {n_expiry} 天、平常日 {len(other)} 天）")


def main() -> None:
    days = build_days()
    tests = stats.all_tests(days)
    payload = export.build(days, tests, json.loads(MDE_JSON.read_text(encoding="utf-8")), EXAMPLE_DAY,
                           net.intraday(EXAMPLE_DAY))
    clean = export.clean(payload)
    export.write_json(clean, RESULTS_JSON)
    export.write_data_js(clean, OUT)
    figures.draw_all(clean, PAPER)
    for t in tests:
        eff = "—" if t["effect"] is None else f"{t['effect']:+.3f}"
        ci = "" if t["ci_low"] is None else f" [{t['ci_low']:+.3f}, {t['ci_high']:+.3f}]"
        p1 = "—" if t["p1"] is None else f"{t['p1']:.3f}"
        p2 = "—" if t["p2"] is None else f"{t['p2']:.3f}"
        print(f"{t['role']:9} {t['label']:16} 效果 {eff}{ci}  p1={p1}  p2={p2}  "
              f"顯著={t['significant']}  n={t['n_expiry']}/{t['n_other']}")
    print(f"wrote {RESULTS_JSON.relative_to(ROOT).as_posix()}, {OUT.relative_to(ROOT).as_posix()}")


def paper(output: Path = PDF) -> None:
    # Typst's bundled fonts only and a fixed timestamp, so the same results give the same PDF bytes anywhere.
    typst.compile(str(PAPER / "main.typ"), output=str(output), root=str(ROOT),
                  timestamp=PDF_TIMESTAMP, ignore_system_fonts=True)
    print(f"wrote {output.relative_to(ROOT).as_posix() if output.is_relative_to(ROOT) else output}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if args == ["fetch"]:
        fetch()
    elif args == ["check"]:
        oi, exp, days = load_options()
        check_contracts(oi, options.expiries(official_fsp()), days)
        check(build_days())
    elif args == ["mde"]:
        mde()
    elif args == ["paper"]:
        paper()
    elif not args:
        main()
        if (PAPER / "main.typ").exists():
            paper()
