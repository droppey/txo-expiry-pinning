import numpy as np
import pandas as pd
import pytest

import run
from study import options


def fake_days(start="2013-01-01", end="2026-11-30"):
    dates = pd.bdate_range(start, end)
    wd = dates.day_of_week
    expiry = (wd == 2) | ((wd == 4) & (dates >= pd.Timestamp("2025-07-11")))
    s = np.full(len(dates), 100.0)
    return pd.DataFrame({"date": dates, "expiry": expiry, "weekday": wd, "s": s,
                         "fsp": np.where(expiry, 100.0, np.nan), "gap_flag": False, "missing_oi": False,
                         "low_oi": False, "d0": 1.0})


def test_check_passes_on_clean_calendar():
    run.check(fake_days())


def test_check_fails_when_settlement_mismatch_over_5pct():
    days = fake_days()
    bad = days.index[days.expiry][: int(days.expiry.sum() * .06)]
    days.loc[bad, "fsp"] = 102.0
    with pytest.raises(ValueError, match="結算價"):
        run.check(days)


def test_check_allows_few_settlement_mismatches():
    days = fake_days()
    days.loc[days.index[days.expiry][:5], "fsp"] = 102.0
    run.check(days)


def test_check_fails_when_weekly_expiry_count_wrong():
    days = fake_days()
    days.loc[(days.date.dt.year == 2016) & (days.date.dt.month <= 6), "expiry"] = False
    with pytest.raises(ValueError, match="2016"):
        run.check(days)


def test_check_lists_post_reform_fridays_as_expiry():
    days = fake_days()
    days.loc[days.date == "2025-10-03", "expiry"] = False
    with pytest.raises(ValueError, match="2025-10-03"):
        run.check(days)


def test_check_accepts_holiday_shift_to_next_trading_day():
    days = fake_days()
    holiday = days.date == "2025-10-10"                  # 國慶日是星期五，到期順延到星期一
    days.loc[days.date == "2025-10-13", "expiry"] = True
    run.check(days.loc[~holiday].reset_index(drop=True))


def test_check_rejects_expiry_off_schedule():
    days = fake_days()
    days.loc[days.date == "2019-05-07", "expiry"] = True  # 星期二，前一個星期三照常開市
    with pytest.raises(ValueError, match="2019-05-07"):
        run.check(days)


def test_check_contracts_last_day_matches_expiry():
    def row(date, contract):
        return [date, contract, "100", "買權", "1"]
    oi = options.parse([row("2025/07/01", "202507W1"), row("2025/07/02", "202507W1"), row("2025/07/03", "202507W2")])
    exp = options.expiries([("2025-07-02", "202507W1", 1.0)])
    run.check_contracts(oi, exp, options.trading_days(oi))
    late = options.expiries([("2025-07-01", "202507W1", 1.0)])
    with pytest.raises(ValueError, match="202507W1"):
        run.check_contracts(oi, late, options.trading_days(oi))


def test_check_contracts_fsp_date_must_be_trading_day():
    def row(date, contract):
        return [date, contract, "100", "買權", "1"]
    oi = options.parse([row("2025/07/02", "202507W1"), row("2025/07/07", "202507W2")])
    exp = options.expiries([("2025-07-02", "202507W1", 1.0), ("2025-07-05", "202507F1", 1.0)])
    with pytest.raises(ValueError, match="交易日"):
        run.check_contracts(oi, exp, options.trading_days(oi))


def test_check_counts_a_missing_official_price_as_a_mismatch():
    days = fake_days()
    days.loc[days.index[days.expiry][: int(days.expiry.sum() * .06)], "fsp"] = np.nan
    with pytest.raises(ValueError, match="結算價"):
        run.check(days)
