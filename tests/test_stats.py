import numpy as np
import pandas as pd
import pytest

from study import stats


def fake(effect=0.0, did_effect=0.0, seed=0, start="2013-01-01", end="2026-11-30", sd=1.0, drift=0.0):
    """Business days; Wednesdays are expiry days, and Fridays too from 2025-07-11. m is pure noise plus effects."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(start, end)
    wd = dates.day_of_week
    post = dates >= pd.Timestamp("2025-07-11")
    expiry = (wd == 2) | ((wd == 4) & post)
    side = rng.choice([-1.0, 1.0], len(dates))  # +1: K* above the 13:00 index
    # m = (S − I)·side; an upward drift on expiry afternoons adds drift·side to m
    m = rng.normal(0, sd, len(dates)) + effect * expiry + did_effect * ((wd == 4) & post) + drift * expiry * side
    d0 = rng.uniform(0.05, 2, len(dates))
    d1 = np.abs(d0 - m)
    return pd.DataFrame({"date": dates, "expiry": expiry, "weekday": wd, "m": m, "pull": d0 - d1, "d0": d0, "d1": d1,
                         "conc": rng.uniform(0.05, 0.3, len(dates)), "m_call": m, "m_put": m, "m_pain": m,
                         "i1300": 100.0, "k_star": 100.0 + side, "monthly": expiry & (dates.day <= 7),
                         "m_local": m, "d0_local": d0, "m_bps": m * 50,
                         "gap_flag": False, "missing_oi": False, "low_oi": False})


def test_main_test_size_near_5pct():
    hits = [stats.main_test(fake(seed=s), n_perm=200, n_boot=0)["significant"] for s in range(300)]
    assert 0.01 <= np.mean(hits) <= 0.10


def test_main_test_recovers_known_effect():
    r = stats.main_test(fake(effect=0.3, seed=1), n_perm=500, n_boot=200)
    assert r["significant"] and r["ci_low"] < 0.3 < r["ci_high"] and r["effect"] == pytest.approx(0.3, abs=0.1)


def test_main_test_counts():
    df = fake(seed=2)
    r = stats.main_test(df, n_perm=10, n_boot=0)
    assert r["n_expiry"] == df.expiry.sum() and r["n_other"] == (~df.expiry).sum()


def test_main_test_control_weekdays():
    df = fake(seed=2)
    r = stats.main_test(df, control_weekdays=(1, 3), n_perm=10, n_boot=0)
    assert r["n_other"] == (~df.expiry & df.weekday.isin([1, 3])).sum()


def test_permutation_stays_within_year():
    df = fake(seed=3)
    years = df.date.dt.year.to_numpy()
    labels = stats.permute_within(df.expiry.to_numpy(), years, n=5, rng=np.random.default_rng(0))
    for row in labels:
        assert all(row[years == y].sum() == df.expiry[years == y].sum() for y in np.unique(years))


def test_week_ids_group_iso_weeks():
    dates = pd.to_datetime(["2024-12-30", "2025-01-03", "2025-01-06"])  # Mon, Fri of ISO week 2025-W01, then W02
    w = stats.week_ids(pd.Series(dates))
    assert w[0] == w[1] != w[2]


def test_bootstrap_resamples_whole_weeks():
    # Each week's two days move together: +x on the expiry day, -x on the other day, x different every week.
    # Row-level resampling would break the pairs; whole-week resampling keeps every draw's effect at 2·mean(x).
    dates = pd.bdate_range("2020-01-06", periods=200, freq="B")
    df = pd.DataFrame({"date": dates, "weekday": dates.day_of_week})
    df = df[df.weekday.isin([1, 2])].reset_index(drop=True)
    x = np.repeat(np.arange(1, len(df) // 2 + 1, dtype=float), 2)
    df["expiry"] = df.weekday == 2
    df["m"] = np.where(df.expiry, x, -x)
    r = stats.main_test(df, n_perm=10, n_boot=300)
    assert r["ci_high"] - r["ci_low"] > 1          # weeks differ, so the effect varies across draws
    assert r["ci_low"] > 0                          # but each draw keeps whole weeks, so it never flips sign


def test_did_placebo_size_near_5pct():
    hits = [stats.did(fake(seed=s))["significant"] for s in range(200)]
    assert 0.01 <= np.mean(hits) <= 0.10


def test_did_recovers_known_effect():
    r = stats.did(fake(did_effect=0.6, seed=5))
    assert r["significant"] and r["effect"] == pytest.approx(0.6, abs=0.25)


def test_did_placebo_dates_end_before_reform():
    df = fake(seed=6)
    fakes, length = stats.placebo_reforms(df.date)
    assert all(f + length < pd.Timestamp("2025-07-11") for f in fakes) and fakes[0] >= pd.Timestamp("2018-01-01")


def test_did_has_thursday_report():
    r = stats.did(fake(seed=7))
    assert {"effect", "p1", "p2"} <= r["thursday"].keys()


def test_dose_sign():
    df = fake(seed=8)
    df.loc[df.expiry, "m"] += 5 * df.loc[df.expiry, "conc"]
    r = stats.dose(df, n_perm=300)
    assert r["effect"] > 0 and r["significant"]


def test_landing_counts_d1_le_half():
    df = fake(seed=9)
    r = stats.landing(df, n_perm=10, n_boot=0)
    exp_share = (df.loc[df.expiry, "d1"] <= 0.5).mean()
    oth_share = (df.loc[~df.expiry, "d1"] <= 0.5).mean()
    assert r["effect"] == pytest.approx(exp_share - oth_share)


def test_sample_rules():
    df = fake(seed=10)
    df.loc[0, "gap_flag"] = True
    df.loc[1, "low_oi"] = True
    df.loc[2, "d0"] = 0.01
    df.loc[3, "d0"] = 2.5
    s = stats.sample(df)
    assert not set(df.index[:4]) & set(s.index)
    assert 2 in stats.sample(df, min_d0=0).index  # landing keeps d0 < 0.05


def test_all_tests_roles_and_labels():
    out = stats.all_tests(fake(seed=11), n_perm=20, n_boot=20)
    roles = [t["role"] for t in out]
    assert roles.count("main") == 1 and roles.count("secondary") == 3
    assert [t["label"] for t in out if t["role"] == "robust"] == list(stats.ROBUST)
    assert [t["label"] for t in out if t["role"] == "exploratory"] == list(stats.EXPLORATORY)


def test_same_seed_same_numbers():
    a = stats.main_test(fake(seed=12), n_perm=100, n_boot=100)
    b = stats.main_test(fake(seed=12), n_perm=100, n_boot=100)
    assert a == b


def test_mde_finds_planted_size():
    other = fake(seed=13)
    other = other[~other.expiry]
    mde = stats.mde(other, n_expiry=600, sims=40, n_perm=100, step=0.05)
    assert 0.05 <= mde <= 0.4   # sd 1, n 600 vs 2,600 → about 0.13 by the usual formula


def test_net_of_drift_removes_an_upward_drift():
    r = stats.net_of_drift(fake(drift=0.5, seed=14), n_perm=200)
    assert r["drift"]["effect"] == pytest.approx(0.5, abs=0.1) and r["drift"]["p1"] < 0.05
    assert abs(r["effect"]) < 0.1 and not r["significant"]


def test_net_of_drift_keeps_a_real_pull():
    r = stats.net_of_drift(fake(effect=0.4, drift=0.5, seed=15), n_perm=200)
    assert r["effect"] == pytest.approx(0.4, abs=0.1) and r["significant"]


def test_net_of_drift_weights_both_sides_equally():
    df = fake(seed=16)
    r = stats.net_of_drift(df, n_perm=10)
    above = df.k_star > df.i1300
    cell = lambda e, a: df.m[(df.expiry == e) & (above == a)].mean()
    assert r["effect"] == pytest.approx((cell(True, True) + cell(True, False) - cell(False, True) - cell(False, False)) / 2)


def test_sample_can_filter_on_the_local_distance():
    df = fake(seed=17)
    df.loc[0, "d0_local"] = 0.01
    assert 0 not in stats.sample(df, d0_max=None, col="d0_local").index and 0 in stats.sample(df).index


def test_monthly_and_weekly_rows_split_the_expiry_days():
    out = {t["label"]: t for t in stats.all_tests(fake(seed=18), n_perm=10, n_boot=0)}
    main = out["main"]
    assert out["monthly_expiry"]["n_expiry"] + out["weekly_expiry"]["n_expiry"] == main["n_expiry"]
    assert out["monthly_expiry"]["n_other"] == out["weekly_expiry"]["n_other"] == main["n_other"]


def test_did_leaves_holiday_shifted_expiries_out_of_the_controls():
    df = fake(seed=3)
    shifted = df.index[(df["weekday"] == 0) & (df["date"] >= "2025-07-11")][:3]
    base = stats.did(df)
    df.loc[shifted, "expiry"] = True
    df.loc[shifted, "m"] = 50.0  # would move the estimate a lot if it stayed a control day
    r = stats.did(df)
    assert r["n_other"] == base["n_other"] - 3 and r["effect"] == pytest.approx(stats.did(df.drop(shifted))["effect"])


def test_did_thursday_excludes_holiday_shifted_expiries():
    df = fake(seed=3)
    pre_thu = df.index[(df["weekday"] == 3) & (df["date"] < pd.Timestamp("2025-07-10"))][:2]
    post_thu = df.index[(df["weekday"] == 3) & (df["date"] >= pd.Timestamp("2025-07-10"))][:2]
    pre_fri = df.index[(df["weekday"] == 4) & (df["date"] < pd.Timestamp("2025-07-11"))][:2]
    shifted = pre_thu.union(post_thu).union(pre_fri)
    base = stats.did(df)
    df.loc[shifted, "expiry"] = True
    df.loc[shifted, "m"] = 50.0
    r = stats.did(df)
    dropped = stats.did(df.drop(shifted))
    assert r["thursday"]["n_expiry"] == base["thursday"]["n_expiry"] - len(post_thu)
    assert r["thursday"]["effect"] == pytest.approx(dropped["thursday"]["effect"])
    assert r["effect"] == pytest.approx(dropped["effect"])


def test_did_thursday_starts_post_on_day_before_reform():
    df = fake(seed=3)
    base = stats.did(df)["thursday"]
    expected_n = int(((df["weekday"] == 3) & (df["date"] >= pd.Timestamp("2025-07-10")) & ~df["expiry"]).sum())
    assert base["n_expiry"] == expected_n
    df.loc[df["date"] == pd.Timestamp("2025-07-10"), "m"] += 100.0
    shifted = stats.did(df)["thursday"]
    assert shifted["effect"] - base["effect"] == pytest.approx(100.0 / expected_n)


def test_did_guards_cells_with_fewer_than_two_observations():
    df = fake(seed=3)
    post_fri = df.index[(df["weekday"] == 4) & (df["date"] >= pd.Timestamp("2025-07-11"))]
    one = stats.did(df.drop(post_fri[1:]))
    assert one["n_expiry"] == 1 and one["effect"] is not None and np.isfinite(one["effect"])
    assert one["ci_low"] is None and one["ci_high"] is None and one["p1"] is None and one["significant"] is False
    zero = stats.did(df.drop(post_fri))
    assert zero["n_expiry"] == 0 and zero["effect"] is None and zero["p1"] is None and zero["p2"] is None
    assert zero["ci_low"] is None and zero["ci_high"] is None and zero["significant"] is False
    post_ctrl = df.index[df["weekday"].isin([0, 1]) & (df["date"] >= pd.Timestamp("2025-07-11"))]
    one_ctrl = stats.did(df.drop(post_ctrl[1:]))
    assert one_ctrl["ci_low"] is None and one_ctrl["ci_high"] is None and one_ctrl["p1"] is None and one_ctrl["significant"] is False
