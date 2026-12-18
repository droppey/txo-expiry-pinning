import math

import pandas as pd
import pytest

from study import measure

T = pd.Timestamp


def oi(*rows):
    return pd.DataFrame(rows, columns=["strike", "call_oi", "put_oi"])


def ticks(step, start="13:00:00", end="13:25:00", values=None, close=None):
    """Ticks every `step` seconds from start to end, then the 13:30:00 close."""
    t0 = pd.Timestamp(f"2025-01-01 {start}")
    n = int((pd.Timestamp(f"2025-01-01 {end}") - t0).total_seconds() // step) + 1
    vals = values or [100.0] * n
    out = [((t0 + pd.Timedelta(seconds=step * i)).strftime("%H:%M:%S"), vals[i]) for i in range(n)]
    return out + ([("13:30:00", close)] if close is not None else [])


def test_k_star_tie_nearest_to_prev_close_then_lower():
    book = oi((100, 5, 5), (110, 6, 4), (120, 0, 10))
    assert measure.k_star(book, prev_close=114) == 110
    assert measure.k_star(book, prev_close=115) == 110   # 110 and 120 equally near → lower
    assert measure.k_star(book, prev_close=101) == 100


def test_k_star_call_and_put():
    book = oi((100, 9, 1), (110, 1, 9))
    assert measure.k_star(book, 105, "call") == 100 and measure.k_star(book, 105, "put") == 110


def test_max_pain_hand_example():
    # Payout at K: calls pay sum c*max(K-k,0), puts pay sum p*max(k-K,0)
    # K=100: puts at 110 pay 4*10=40 → 40;  K=110: calls at 100 pay 10*10=100 → 100;  K=120: 10*20+3*10=230
    book = oi((100, 10, 0), (110, 3, 4), (120, 0, 0))
    assert measure.k_star(book, 115, "max_pain") == 100


def test_spacing_uses_neighbor_strikes():
    book = oi((100, 1, 1), (150, 1, 1), (200, 1, 1), (300, 1, 1))
    assert measure.spacing(book, 200) == 50
    assert measure.spacing(book, 300) == 100


def test_concentration():
    assert measure.concentration(oi((100, 1, 3), (110, 2, 4)), 100) == pytest.approx(0.4)


def test_settlement_mean_15s_and_5s():
    # 期交所規則：13:00（不含）到 13:25（含），加最後一筆收盤指數
    # 15 s: 13:00:15..13:25:00 = 100 ticks of 10, close 30 → (100*10 + 30) / 101
    assert measure.settlement_mean(ticks(15, close=30.0, values=[10.0] * 101)) == pytest.approx((1000 + 30) / 101)
    five = ticks(5, start="12:59:55", end="13:29:55", values=[float(i) for i in range(361)], close=500.0)
    inside = [v for t, v in five if "13:00:00" < t <= "13:25:00"]
    assert len(inside) == 300
    assert measure.settlement_mean(five) == pytest.approx((sum(inside) + 500.0) / 301)


def test_index_at_1300_falls_back_to_previous_tick():
    assert measure.index_at_1300([("12:59:45", 7.0), ("13:00:15", 8.0)]) == 7.0
    assert measure.index_at_1300([("12:59:45", 7.0), ("13:00:00", 9.0)]) == 9.0


def test_gap_over_300s_is_flagged():
    whole = ticks(5, close=1.0)
    assert measure.max_gap_seconds(whole) == 300  # 13:25:00 → 13:30:00 close: exactly 300 is allowed
    hole = [x for x in whole if not "13:10:00" <= x[0] <= "13:16:00"]
    assert measure.max_gap_seconds(hole) > 300


def test_gap_counts_missing_close():
    assert measure.max_gap_seconds(ticks(5, end="13:20:00")) == 600


BOOK = oi((100, 0, 0), (105, 0, 0), (110, 50, 50), (115, 0, 0))


def day(values, close, is_expiry=True, book=BOOK, prev=100.0):
    t = [("13:00:00", values[0])] + [(f"13:{m:02}:00", v) for m, v in zip(range(1, 26), values[1:])]
    return measure.day_row(T("2025-07-02"), is_expiry, book, prev, t + [("13:30:00", close)])


def test_m_sign():
    # I=100, K*=110, g=5; S=105 → m=+1; S=95 → m=-1
    up = day([100.0] + [105.0] * 25, 105.0)
    assert up["k_star"] == 110 and up["g"] == 5
    assert up["m"] == pytest.approx((up["s"] - 100) / 5)
    down = day([100.0] + [95.0] * 25, 95.0)
    assert down["m"] < 0


def test_pull():
    r = day([100.0] * 26, 105.0)
    s = (25 * 100 + 105) / 26  # 13:00:00 itself is not in the average
    assert r["d0"] == pytest.approx(2.0)
    assert r["d1"] == pytest.approx(abs(s - 110) / 5)
    assert r["pull"] == pytest.approx(r["d0"] - r["d1"])


def test_day_row_fields():
    r = day([100.0] * 26, 100.0, is_expiry=False)
    assert r["expiry"] is False and r["weekday"] == 2 and r["total_oi"] == 100
    assert {"m_call", "m_put", "m_pain", "k_call", "k_put", "k_pain", "conc", "gap_flag", "missing_oi"} <= r.keys()
    assert r["conc"] == 1.0 and r["gap_flag"] is False  # a tick every minute, then 13:25 → 13:30 is exactly 300 s


def test_missing_oi_day_is_flagged():
    r = measure.day_row(T("2025-07-02"), False, None, 100.0, ticks(5, close=1.0))
    assert r["missing_oi"] is True and math.isnan(r["m"]) and math.isnan(r["k_star"])


def test_low_oi_day_is_flagged():
    table = pd.DataFrame({"date": pd.to_datetime(["2020-01-02", "2020-01-03", "2020-01-06", "2021-01-04"]),
                          "total_oi": [1000.0, 150.0, 1000.0, 250.0]})
    # 2020 median is 1000 → 150 < 200 flagged; 2021 median is 250 → 250 kept
    assert measure.flag_low_oi(table).tolist() == [False, True, False, False]


def test_local_k_star_ignores_a_far_open_interest_peak():
    # The global peak sits 20 gaps away; the local target is the biggest strike within 5 gaps of the 13:00 index.
    book = oi((0, 900, 900), (95, 0, 0), (100, 0, 0), (105, 30, 30), (110, 0, 0), (130, 40, 40), (150, 0, 0))
    r = day([100.0] + [102.0] * 25, 102.0, book=book)
    assert r["k_star"] == 0 and r["k_local"] == 105
    assert r["d0_local"] == pytest.approx(1.0)
    assert r["m_local"] == pytest.approx((r["s"] - 100) / 5)


def test_m_bps_is_the_move_in_basis_points_of_the_index():
    r = day([100.0] + [105.0] * 25, 105.0)
    assert r["m_bps"] == pytest.approx(r["m"] * r["g"] / 100 * 1e4)


def test_missing_close_is_flagged():
    """13:25 is the last quote and the 13:30 close is missing: 13:25 would be counted twice as the close."""
    r = measure.day_row(T("2025-07-02"), False, oi((100.0, 50, 50), (105.0, 1, 1)), 100.0, ticks(5))
    assert r["gap_flag"] is True


def test_no_quote_by_1300_is_flagged_not_a_crash():
    r = measure.day_row(T("2025-07-02"), False, oi((100.0, 50, 50), (105.0, 1, 1)), 100.0,
                        ticks(5, start="13:00:05", close=100.0))
    assert r["gap_flag"] is True and math.isnan(r["m"])


def test_empty_ticks_is_flagged_not_a_crash():
    r = measure.day_row(T("2025-07-02"), False, BOOK, 100.0, [])
    assert r["gap_flag"] is True and math.isnan(r["i1300"]) and math.isnan(r["s"]) and math.isnan(r["m"])
