import pandas as pd

from study import options

T = pd.Timestamp


def row(date, contract, strike, cp, oi):
    """One TXO row as net.option_rows returns it: date, contract, strike, call/put, open interest."""
    return [date, contract, f"{strike}.0000", cp, oi]


def expiries(*pairs):
    return options.expiries([(d, c, 100.0) for d, c in pairs])


def test_parse_dash_oi_is_zero():
    df = options.parse([row("2013/01/02", "201301W2", 7600, "買權", "-")])
    assert df.iloc[0].to_dict() == {"date": T("2013-01-02"), "contract": "201301W2", "strike": 7600.0, "cp": "C", "oi": 0}


def test_parse_put():
    assert options.parse([row("2013/01/02", "201301", 7600, "賣權", "12")]).iloc[0].cp == "P"


EXP = expiries(("2025-07-02", "202507W1"), ("2025-07-04", "202507F1"), ("2025-07-09", "202507W2"))


def test_nearest_on_expiry_day_is_that_contract():
    assert options.nearest(T("2025-07-02"), EXP) == (T("2025-07-02"), ["202507W1"])


def test_nearest_day_before_expiry():
    assert options.nearest(T("2025-07-01"), EXP) == (T("2025-07-02"), ["202507W1"])


def test_friday_weekly_after_reform():
    assert options.nearest(T("2025-07-03"), EXP) == (T("2025-07-04"), ["202507F1"])


def test_holiday_shifted_expiry():
    # Wednesday 2013-02-13 was a holiday: that week's contract expired on Thursday.
    exp = expiries(("2013-02-06", "201302W1"), ("2013-02-14", "201302W2"))
    assert options.nearest(T("2013-02-08"), exp) == (T("2013-02-14"), ["201302W2"])
    assert options.nearest(T("2013-02-14"), exp) == (T("2013-02-14"), ["201302W2"])


def test_nearest_lists_every_contract_of_that_day():
    exp = expiries(("2024-02-15", "202402W2"), ("2024-02-15", "202402"))
    assert options.nearest(T("2024-02-15"), exp) == (T("2024-02-15"), ["202402", "202402W2"])


DAYS = pd.DatetimeIndex(["2024-02-14", "2024-02-15", "2024-02-16"])


def test_two_contracts_same_day_are_merged():
    oi = options.parse([row("2024/02/14", "202402W2", 17000, "買權", "10"),
                        row("2024/02/14", "202402", 17000, "買權", "5"),
                        row("2024/02/14", "202402", 17000, "賣權", "7"),
                        row("2024/02/14", "202402", 17100, "賣權", "1")])
    got = options.prior_oi(T("2024-02-15"), ["202402", "202402W2"], oi, DAYS)
    assert got.to_dict("records") == [{"strike": 17000.0, "call_oi": 15, "put_oi": 7},
                                      {"strike": 17100.0, "call_oi": 0, "put_oi": 1}]


def test_prior_oi_uses_previous_trading_day_only():
    base = [row("2024/02/14", "202402", 17000, "買權", "10")]
    later = [row("2024/02/15", "202402", 17000, "買權", "999"), row("2024/02/16", "202402", 17100, "賣權", "999")]
    a = options.prior_oi(T("2024-02-15"), ["202402"], options.parse(base), DAYS)
    b = options.prior_oi(T("2024-02-15"), ["202402"], options.parse(base + later), DAYS)
    assert a.equals(b)


def test_prior_oi_none_when_contract_not_listed():
    oi = options.parse([row("2024/02/14", "202402", 17000, "買權", "10")])
    assert options.prior_oi(T("2024-02-15"), ["202402W3"], oi, DAYS) is None


def test_prior_oi_none_on_first_day():
    oi = options.parse([row("2024/02/14", "202402", 17000, "買權", "10")])
    assert options.prior_oi(T("2024-02-14"), ["202402"], oi, DAYS) is None


def test_trading_days():
    oi = options.parse([row("2024/02/16", "202402", 1, "買權", "1"), row("2024/02/14", "202402", 1, "買權", "1")])
    assert list(options.trading_days(oi)) == [T("2024-02-14"), T("2024-02-16")]


def test_start_day_after_first_weekly():
    oi = options.parse([row("2012/11/27", "201212", 7500, "買權", "1"),
                        row("2012/11/28", "201212W1", 7500, "買權", "1"),
                        row("2012/11/29", "201212W1", 7500, "買權", "1")])
    days = options.trading_days(oi)
    assert options.start_day(oi, days) == T("2012-11-29")


def test_parse_unpadded_dates():
    # 2012 files write "2012/1/2"
    raw = ["2012/1/2", "201201W1", "7000", "賣權", "7"]
    got = options.parse([raw]).iloc[0]
    assert got.date == T("2012-01-02") and got.oi == 7 and got.cp == "P"


def test_expiries_from_last_appearance():
    oi = options.parse([row("2025/07/01", "202507W1", 1, "買權", "1"), row("2025/07/02", "202507W1", 1, "買權", "1"),
                        row("2025/07/02", "202507F1", 1, "買權", "1"), row("2025/07/04", "202507F1", 1, "賣權", "1"),
                        row("2025/07/04", "202507W2", 1, "買權", "1"), row("2025/07/07", "202507W2", 1, "買權", "1")])
    fsp = [("2025-07-02", "202507W1", 22000.0)]
    exp = options.expiries_from_oi(oi, fsp)
    # 202507W2 is still trading on the last day in the data, so its expiry is unknown and it is left out
    assert exp[["date", "contract"]].to_dict("records") == [
        {"date": T("2025-07-02"), "contract": "202507W1"}, {"date": T("2025-07-04"), "contract": "202507F1"}]
    assert exp.fsp.iloc[0] == 22000.0 and pd.isna(exp.fsp.iloc[1])  # no official price on the page for that one


def test_monthly_contract_has_no_week_letter():
    assert options.is_monthly(["202402", "202402W2"]) and not options.is_monthly(["202507F1"])
