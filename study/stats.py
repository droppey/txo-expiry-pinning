"""Every test in DESIGN.md §7. Each returns effect, 95% CI, two p-values and whether both are below 0.05.

Functions take an already-sampled table; `sample` applies the exclusion rules and `all_tests` picks the samples.
"""
import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.stats.proportion import proportions_ztest
from statsmodels.stats.weightstats import ttest_ind

from study.config import (DATA_END, LANDING, MAIN_D0, MDE_PERM, MDE_SIMS, MDE_STEP, MIN_D0, N_BOOT, N_PERM,
                          REFORM, SEED)

ALPHA = .05
PLACEBO_FROM = "2018-01-01"
ROBUST = ("all_days", "pull", "tue_thu_control", "k_call", "k_put", "k_max_pain", "since_2018", "d0_le_1", "d0_le_3")
# 事後探索：外部審閱後加的（2026-12-18），定義在算結果之前寫進程式；不改事前登記的結論
EXPLORATORY = ("friday_did_all_days", "net_of_drift", "monthly_expiry", "weekly_expiry", "local_k", "friday_did_local",
               "main_bps")
CHUNK = 500


def sample(df: pd.DataFrame, d0_max: float | None = MAIN_D0, min_d0: float = MIN_D0, col: str = "d0") -> pd.DataFrame:
    keep = ~df["gap_flag"] & ~df["missing_oi"] & ~df["low_oi"] & (df[col] >= min_d0)
    if d0_max is not None:
        keep &= df[col] <= d0_max
    return df[keep]


def week_ids(dates: pd.Series) -> np.ndarray:
    iso = pd.to_datetime(dates).dt.isocalendar()
    return pd.factorize((iso["year"] * 100 + iso["week"]).to_numpy())[0]


def permute_within(labels: np.ndarray, groups: np.ndarray, n: int, rng: np.random.Generator) -> np.ndarray:
    """n shuffles of labels, each one only moving labels inside their own group (year)."""
    out = np.empty((n, len(labels)), dtype=labels.dtype)
    for g in np.unique(groups):
        at = np.flatnonzero(groups == g)
        out[:, at] = labels[at][rng.random((n, len(at))).argsort(axis=1)]
    return out


def _perm_p(values: np.ndarray, labels: np.ndarray, years: np.ndarray, observed: float, n: int,
            rng: np.random.Generator) -> float:
    n1, n0 = labels.sum(), (~labels).sum()
    extreme = 0
    for start in range(0, n, CHUNK):  # chunks keep the label matrix small
        lab = permute_within(labels, years, min(CHUNK, n - start), rng)
        eff = (lab @ values) / n1 - ((~lab) @ values) / n0
        extreme += int((np.abs(eff) >= abs(observed) - 1e-12).sum())
    return (1 + extreme) / (1 + n)


def _boot_ci(values: np.ndarray, labels: np.ndarray, weeks: np.ndarray, n: int,
             rng: np.random.Generator) -> tuple[float, float]:
    """Percentile CI of the difference in means, resampling whole weeks."""
    w = weeks.max() + 1
    s1 = np.bincount(weeks, values * labels, w)
    c1 = np.bincount(weeks, labels.astype(float), w)
    s0 = np.bincount(weeks, values * ~labels, w)
    c0 = np.bincount(weeks, (~labels).astype(float), w)
    eff = []
    for start in range(0, n, CHUNK):
        draw = rng.integers(0, w, (min(CHUNK, n - start), w))
        eff.append(s1[draw].sum(1) / c1[draw].sum(1) - s0[draw].sum(1) / c0[draw].sum(1))
    eff = np.concatenate(eff)
    eff = eff[np.isfinite(eff)]
    return float(np.percentile(eff, 2.5)), float(np.percentile(eff, 97.5))


def _result(effect, ci, p1, p2, n1, n0) -> dict:
    return {
        "effect": None if effect is None else float(effect),
        "ci_low": None if ci[0] is None else float(ci[0]),
        "ci_high": None if ci[1] is None else float(ci[1]),
        "p1": None if p1 is None else float(p1),
        "p2": None if p2 is None else float(p2),
        "significant": bool(p1 is not None and p2 is not None and p1 < ALPHA and p2 < ALPHA),
        "n_expiry": int(n1),
        "n_other": None if n0 is None else int(n0),
    }


def _two_groups(d: pd.DataFrame, values: np.ndarray, p1_of, n_perm: int, n_boot: int, seed: int) -> dict:
    rng = np.random.default_rng(seed)
    lab = d["expiry"].to_numpy(bool)
    effect = values[lab].mean() - values[~lab].mean()
    p1 = p1_of(values, lab)
    p2 = _perm_p(values, lab, d["date"].dt.year.to_numpy(), effect, n_perm, rng)
    ci = _boot_ci(values, lab, week_ids(d["date"]), n_boot, rng) if n_boot else (None, None)
    return _result(effect, ci, p1, p2, lab.sum(), (~lab).sum())


def _welch(values: np.ndarray, lab: np.ndarray) -> float:
    return ttest_ind(values[lab], values[~lab], usevar="unequal")[1]


def main_test(df: pd.DataFrame, col: str = "m", control_weekdays: tuple[int, ...] | None = None,
              n_perm: int = N_PERM, n_boot: int = N_BOOT, seed: int = SEED) -> dict:
    d = df if control_weekdays is None else df[df["expiry"] | df["weekday"].isin(control_weekdays)]
    return _two_groups(d, d[col].to_numpy(float), _welch, n_perm, n_boot, seed)


def landing(df: pd.DataFrame, n_perm: int = N_PERM, n_boot: int = N_BOOT, seed: int = SEED) -> dict:
    def ztest(v, lab):
        return proportions_ztest([v[lab].sum(), v[~lab].sum()], [lab.sum(), (~lab).sum()])[1]
    return _two_groups(df, (df["d1"] <= LANDING).to_numpy(float), ztest, n_perm, n_boot, seed)


def placebo_reforms(dates: pd.Series) -> tuple[list[pd.Timestamp], pd.Timedelta]:
    """Fake reform dates, one a week from 2018, each with a post window as long as the real one, all before it."""
    length = pd.Timestamp(DATA_END) - pd.Timestamp(REFORM)
    fakes = [f for f in pd.date_range(PLACEBO_FROM, REFORM, freq="7D") if f + length < pd.Timestamp(REFORM)]
    return fakes, length


def _did_means(y, treated, post) -> float:
    cells = (y[treated & post], y[treated & ~post], y[~treated & post], y[~treated & ~post])
    if any(len(c) == 0 for c in cells):
        return float("nan")
    return (cells[0].mean() - cells[1].mean()) - (cells[2].mean() - cells[3].mean())


def _did(d: pd.DataFrame, col: str, treated_day: int) -> dict:
    # 星期四在改制前一天（2025-07-10）就已改以星期五週選為最近契約
    cut = pd.Timestamp(REFORM) - pd.Timedelta(days=1 if treated_day == 3 else 0)
    treated = (d["weekday"] == treated_day).to_numpy()
    post = (d["date"] >= cut).to_numpy()
    # 假日順延的結算日不能留在非結算日的格子（對照組、改制前星期五、以及所有星期四）；只有改制後的星期五本身是結算日
    expiry = d["expiry"].to_numpy(bool)
    keep = np.where(treated & post, True, ~expiry) if treated_day == 4 else ~expiry
    d, treated, post = d[keep], treated[keep], post[keep]
    cells = [int((treated & post).sum()), int((treated & ~post).sum()),
             int((~treated & post).sum()), int((~treated & ~post).sum())]
    n_post, n_other = cells[0], int((~(treated & post)).sum())
    if min(cells) == 0:
        return _result(None, (None, None), None, None, n_post, n_other)
    y = d[col].to_numpy(float)
    if min(cells) < 2:
        # 任一格子不到兩天時，飽和模型在該格的殘差必為零，群聚標準誤無法估計該格變異
        effect = _did_means(y, treated, post)
        ci, p1 = (None, None), None
    else:
        x = sm.add_constant(np.column_stack([treated, post, treated & post]).astype(float))
        fit = sm.OLS(y, x).fit(cov_type="cluster", cov_kwds={"groups": week_ids(d["date"])})
        effect, se = fit.params[3], fit.bse[3]
        ci, p1 = (float(effect - 1.96 * se), float(effect + 1.96 * se)), fit.pvalues[3]
    dates = d["date"].to_numpy()
    fakes, length = placebo_reforms(d["date"])
    before = dates < np.datetime64(cut)
    fake_b = []
    for f in fakes:
        win = before & (dates < np.datetime64(f + length))
        fp = dates >= np.datetime64(f)
        fake_b.append(_did_means(y[win], treated[win], fp[win]))
    fake_b = np.array(fake_b)
    fake_b = fake_b[np.isfinite(fake_b)]  # 樣本太少時假改制日的格子是空的，不能留在分母
    p2 = None if len(fake_b) == 0 else (1 + int((np.abs(fake_b) >= abs(effect) - 1e-12).sum())) / (1 + len(fake_b))
    return _result(effect, ci, p1, p2, n_post, n_other)


def did(df: pd.DataFrame, col: str = "m") -> dict:
    """Fridays vs Mondays and Tuesdays, before and after Friday weeklies; Thursdays reported on their own."""
    out = _did(df[df["weekday"].isin([0, 1, 4])], col, 4)
    out["thursday"] = _did(df[df["weekday"].isin([0, 1, 3])], col, 3)
    return out


def dose(df: pd.DataFrame, n_perm: int = N_PERM, seed: int = SEED) -> dict:
    """Expiry days only: m on d0 and concentration; the concentration slope, with a within-year shuffle of it."""
    e = df[df["expiry"]]
    y, c = e["m"].to_numpy(float), e["conc"].to_numpy(float)
    x = sm.add_constant(np.column_stack([e["d0"].to_numpy(float), c]))
    fit = sm.OLS(y, x).fit(cov_type="HC1")
    effect, se = fit.params[2], fit.bse[2]
    # Frisch–Waugh: slope = (M c)·(M y) / |M c|², with M removing the constant and d0
    base = x[:, :2]
    annihilate = np.eye(len(y)) - base @ np.linalg.pinv(base)
    ry = annihilate @ y
    rng = np.random.default_rng(seed)
    years = e["date"].dt.year.to_numpy()
    extreme = 0
    for start in range(0, n_perm, CHUNK):
        rc = permute_within(c, years, min(CHUNK, n_perm - start), rng) @ annihilate
        slopes = (rc @ ry) / (rc * rc).sum(1)
        extreme += int((np.abs(slopes) >= abs(effect) - 1e-12).sum())
    p2 = (1 + extreme) / (1 + n_perm)
    return _result(effect, (float(effect - 1.96 * se), float(effect + 1.96 * se)), fit.pvalues[2], p2, len(e), None)


def net_of_drift(df: pd.DataFrame, n_perm: int = N_PERM, seed: int = SEED) -> dict:
    """Split an expiry-afternoon drift from a move toward K*.

    With side = sign(K* − I) and the raw move r = m·side, regress r on expiry, side and expiry·side. The expiry
    coefficient is the drift; the product's coefficient is the move toward K*, which equals the expiry-minus-other
    difference in m with days above and below K* weighted equally. The second p-value shuffles expiry within years.
    """
    side = np.sign(df["k_star"] - df["i1300"]).to_numpy(float)
    d = df[side != 0]
    side, e = side[side != 0], d["expiry"].to_numpy(bool)
    m = d["m"].to_numpy(float)
    x = sm.add_constant(np.column_stack([e, side, e * side]).astype(float))
    fit = sm.OLS(m * side, x).fit(cov_type="cluster", cov_kwds={"groups": week_ids(d["date"])})
    effect, se = fit.params[3], fit.bse[3]
    up = side > 0
    rng = np.random.default_rng(seed)
    years = d["date"].dt.year.to_numpy()
    extreme = 0
    for start in range(0, n_perm, CHUNK):
        lab = permute_within(e, years, min(CHUNK, n_perm - start), rng)
        cell = [((lab == flag) & mask) for flag in (True, False) for mask in (up, ~up)]
        mean = [(c @ m) / c.sum(1) for c in cell]
        eff = (mean[0] + mean[1] - mean[2] - mean[3]) / 2
        extreme += int((np.abs(eff) >= abs(effect) - 1e-12).sum())
    p2 = (1 + extreme) / (1 + n_perm)
    out = _result(effect, (float(effect - 1.96 * se), float(effect + 1.96 * se)), fit.pvalues[3], p2, e.sum(), (~e).sum())
    b, sb = fit.params[1], fit.bse[1]
    out["drift"] = {"effect": float(b), "ci_low": float(b - 1.96 * sb), "ci_high": float(b + 1.96 * sb),
                    "p1": float(fit.pvalues[1])}
    return out


def mde(other: pd.DataFrame, n_expiry: int, sims: int = MDE_SIMS, n_perm: int = MDE_PERM, step: float = MDE_STEP,
        seed: int = SEED, power: float = .8, cap: float = 5.0) -> float:
    """Smallest added move δ (in strike gaps) the main test finds 80% of the time, from ordinary days only.

    Fake expiry and fake ordinary days are drawn with replacement from the ordinary days, keeping their years.
    """
    m = other["m"].to_numpy(float)
    years = other["date"].dt.year.to_numpy()
    n_other = len(other)
    delta = 0.0
    while delta <= cap:
        rng = np.random.default_rng(seed)  # reset per δ; draws diverge across δ only after a run that reached the permutation test
        hits = 0
        for _ in range(sims):
            pick = np.concatenate([rng.integers(0, n_other, n_expiry), rng.integers(0, n_other, n_other)])
            lab = np.arange(len(pick)) < n_expiry
            y = m[pick] + delta * lab
            if _welch(y, lab) >= ALPHA:  # both p-values must pass, so the slow one is only needed if this does
                continue
            effect = y[lab].mean() - y[~lab].mean()
            hits += _perm_p(y, lab, years[pick], effect, n_perm, rng) < ALPHA
        if hits / sims >= power:
            return round(delta, 10)
        delta += step
    raise RuntimeError(f"no δ up to {cap} reaches {power:.0%} power")


def by_year(df: pd.DataFrame) -> list[dict]:
    out = []
    for year, d in df.groupby(df["date"].dt.year):
        e, o = d.loc[d["expiry"], "m"], d.loc[~d["expiry"], "m"]
        out.append({"year": int(year), "effect": float(e.mean() - o.mean()), "n_expiry": len(e), "n_other": len(o)})
    return out


def all_tests(df: pd.DataFrame, n_perm: int = N_PERM, n_boot: int = N_BOOT, seed: int = SEED) -> list[dict]:
    main = sample(df)
    kw = {"n_perm": n_perm, "n_boot": n_boot, "seed": seed}
    out = [{"role": "main", "label": "main"} | main_test(main, **kw),
           {"role": "secondary", "label": "friday_did"} | did(main),
           {"role": "secondary", "label": "dose"} | dose(main, n_perm=n_perm, seed=seed),
           {"role": "secondary", "label": "landing"} | landing(sample(df, min_d0=0), **kw)]
    robust = {
        "all_days": lambda: main_test(sample(df, d0_max=None), **kw),
        "pull": lambda: main_test(main, col="pull", **kw),
        "tue_thu_control": lambda: main_test(main, control_weekdays=(1, 3), **kw),
        "k_call": lambda: main_test(main, col="m_call", **kw),
        "k_put": lambda: main_test(main, col="m_put", **kw),
        "k_max_pain": lambda: main_test(main, col="m_pain", **kw),
        "since_2018": lambda: main_test(main[main["date"] >= "2018-01-01"], **kw),
        "d0_le_1": lambda: main_test(sample(df, d0_max=1), **kw),
        "d0_le_3": lambda: main_test(sample(df, d0_max=3), **kw),
    }
    out += [{"role": "robust", "label": label} | robust[label]() for label in ROBUST]
    local = sample(df, d0_max=None, col="d0_local")
    post_hoc = {
        # 主要樣本裡改制後的星期五幾乎都被 d0 ≤ 2 排除，改用全部日子；看過結果才加的
        "friday_did_all_days": lambda: did(sample(df, d0_max=None)),
        # 以下是外部審閱後加的
        "net_of_drift": lambda: net_of_drift(main, n_perm=n_perm, seed=seed),
        "monthly_expiry": lambda: main_test(main[~main["expiry"] | main["monthly"]], **kw),
        "weekly_expiry": lambda: main_test(main[~main["expiry"] | ~main["monthly"]], **kw),
        "local_k": lambda: main_test(local, col="m_local", **kw),
        "friday_did_local": lambda: did(local, col="m_local"),
        "main_bps": lambda: main_test(main, col="m_bps", **kw),
    }
    return out + [{"role": "exploratory", "label": label} | post_hoc[label]() for label in EXPLORATORY]
