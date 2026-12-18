import json
import math

import pytest
import numpy as np
import pandas as pd

from study import export, figures, stats


def fake_days(seed=0):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2013-01-01", "2026-11-30")
    wd = dates.day_of_week
    expiry = (wd == 2) | ((wd == 4) & (dates >= pd.Timestamp("2025-07-11")))
    m = rng.normal(0, 1, len(dates))
    d0 = rng.uniform(0, 2.5, len(dates))
    side = rng.choice([-1.0, 1.0], len(dates))
    return pd.DataFrame({"date": dates, "expiry": expiry, "weekday": wd, "i1300": 100.0, "s": 100.0 + 50 * m * side,
                         "k_star": 100.0 + 50 * d0 * side, "monthly": expiry & (dates.day <= 7),
                         "m_local": m, "d0_local": d0, "m_bps": m * 50,
                         "g": 50.0, "d0": d0, "d1": np.abs(d0 - m), "m": m, "pull": d0 - np.abs(d0 - m),
                         "conc": rng.uniform(.05, .3, len(dates)), "total_oi": 1000, "m_call": m, "m_put": m,
                         "m_pain": m, "k_call": 150.0, "k_put": 50.0, "k_pain": 90.0, "gap_flag": False, "missing_oi": False, "low_oi": False,
                         "fsp": np.where(expiry, 100.0, np.nan)})


def payload():
    days = fake_days()
    ticks = [("13:00:00", 100.0), ("13:10:00", 101.0), ("13:30:00", 99.0)]
    tests = stats.all_tests(days, n_perm=20, n_boot=20)
    return export.clean(export.build(days, tests, {"mde_g": 0.12}, "2026-11-18", ticks))


def test_results_json_has_all_keys():
    p = payload()
    assert {"meta", "mde", "tests", "by_year", "example_day", "distribution", "did_series"} <= p.keys()
    assert p["example_day"]["date"] == "2026-11-18" and len(p["example_day"]["ticks"]) == 3
    assert p["meta"]["n_main_expiry"] + p["meta"]["n_main_other"] == len(stats.sample(fake_days()))


def test_distribution_shares_sum_to_one_or_less():
    d = payload()["distribution"]
    assert sum(d["expiry"]) <= 1 + 1e-9 and sum(d["other"]) <= 1 + 1e-9 and len(d["edges"]) == len(d["expiry"]) + 1


def test_did_series_has_both_groups():
    s = payload()["did_series"]
    assert len(s["month"]) == len(s["friday"]) == len(s["mon_tue"]) and s["month"][0] == "2023-01"


def test_did_series_uses_all_days_like_the_exploratory_did():
    days = fake_days()
    far = days.index[(days.weekday == 4) & (days.date >= "2025-07-11")]
    days.loc[far, "d0"] = 5.0
    days.loc[far, "m"] = 9.0
    s = export.clean(export.build(days, stats.all_tests(days, n_perm=20, n_boot=20), {"mde_g": 0.12}, "2026-11-18",
                                  [("13:00:00", 100.0)]))["did_series"]
    assert 9.0 in s["friday"]


def test_did_series_excludes_holiday_shifted_expiries():
    days = fake_days()
    mon_shift = days.index[(days.weekday == 0) & (days.date >= "2025-08-01") & (days.date < "2025-09-01")][0]
    fri_shift = days.index[(days.weekday == 4) & (days.date >= "2024-02-01") & (days.date < "2024-03-01")][0]
    days.loc[[mon_shift, fri_shift], "d0"] = 1.0
    days.loc[[mon_shift, fri_shift], "expiry"] = True
    days.loc[[mon_shift, fri_shift], "m"] = 999.0
    ticks = [("13:00:00", 100.0)]
    base = export.clean(export.build(days.drop([mon_shift, fri_shift]), [], {"mde_g": 0.12}, "2026-11-18", ticks))["did_series"]
    got = export.clean(export.build(days, [], {"mde_g": 0.12}, "2026-11-18", ticks))["did_series"]
    assert got == base
    assert abs(got["mon_tue"][got["month"].index("2025-08")]) < 10
    assert abs(got["friday"][got["month"].index("2024-02")]) < 10


def test_clean_rounds_and_has_no_nan():
    out = export.clean({"a": float("nan"), "b": [1.23456789, np.float64(2.0)], "c": np.int64(3), "d": True})
    assert out == {"a": None, "b": [1.234568, 2.0], "c": 3, "d": True}


def test_data_js_matches_results_json(tmp_path):
    p = payload()
    export.write_json(p, tmp_path / "r.json")
    export.write_data_js(p, tmp_path / "data.js")
    js = (tmp_path / "data.js").read_text(encoding="utf-8")
    assert js.startswith("window.DATA = ") and json.loads(js[len("window.DATA = "):].rstrip().rstrip(";")) == \
        json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))


def test_svg_is_deterministic(tmp_path):
    p = payload()
    figures.draw_all(p, tmp_path / "a")
    figures.draw_all(p, tmp_path / "b")
    names = sorted(f.name for f in (tmp_path / "a").glob("*.svg"))
    assert names == ["fig1_example.svg", "fig2_distribution.svg", "fig3_did.svg", "fig4_by_year.svg"]
    assert all((tmp_path / "a" / n).read_bytes() == (tmp_path / "b" / n).read_bytes() for n in names)


def test_example_y_range_ignores_a_far_k_star():
    lo, hi, show = figures.example_range([100.0, 110.0, 105.0], k_star=40.0, g=5.0)
    assert not show and lo > 90 and hi < 120
    lo, hi, show = figures.example_range([100.0, 110.0, 105.0], k_star=115.0, g=5.0)
    assert show and lo <= 100 and hi >= 115


def test_filters_step_down_to_the_main_sample():
    p = payload()
    steps = p["filters"]
    assert [s["step"] for s in steps] == ["all", "gap", "missing_oi", "low_oi", "min_d0", "max_d0"]
    assert steps[0]["expiry"] == p["meta"]["n_expiry"] and steps[0]["other"] == p["meta"]["n_other"]
    assert steps[-1]["expiry"] == p["meta"]["n_main_expiry"] and steps[-1]["other"] == p["meta"]["n_main_other"]
    assert all(a["expiry"] >= b["expiry"] and a["other"] >= b["other"] for a, b in zip(steps, steps[1:]))


def test_summary_describes_both_groups_in_points():
    days = fake_days()
    main = stats.sample(days)
    s = payload()["summary"]
    e = main[main.expiry]
    assert s["expiry"]["move_sd"] == pytest.approx((e.s - e.i1300).std(), abs=1e-5)
    assert s["expiry"]["dist"] == pytest.approx((e.k_star - e.i1300).abs().mean(), abs=1e-5)
    assert s["expiry"]["above"] == pytest.approx((e.k_star > e.i1300).mean(), abs=1e-5)
    assert {"index", "g", "move_mean", "dist_all_median"} <= s["other"].keys()


def test_mde_in_basis_points_spans_the_main_sample():
    lo, hi = payload()["summary"]["mde_bps"]
    assert lo == pytest.approx(hi) == pytest.approx(0.12 * 50 / 100 * 1e4)  # fake days: g 50, index 100


def test_by_year_figure_marks_thin_years():
    rows = [{"year": 2023, "n_expiry": 40}, {"year": 2024, "n_expiry": 9}, {"year": 2026, "n_expiry": 3}]
    assert figures.thin_years(rows) == [2024, 2026]


def test_summary_says_where_the_other_targets_sit():
    s = export.summary(fake_days(), 0.04)
    assert s["expiry"]["put_below"] == 1 and s["expiry"]["pain_below"] == 1 and s["expiry"]["call_below"] == 0
