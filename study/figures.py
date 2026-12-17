"""The paper's four figures, as SVG files whose bytes do not change between runs."""
import io
from pathlib import Path

import matplotlib

matplotlib.use("svg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

BLUE = "#257de0"   # categorical slot 1
ORANGE = "#f47230" # categorical slot 2 (below 3:1 on white, so it is always named by the legend and dashed)
INK, INK2 = "#191919", "#666666"
GRID, AXIS = "#e7e7e7", "#c2c2c2"
DASH = (0, (6, 4))
STYLE = {
    "svg.hashsalt": "txo-expiry-pinning", "svg.fonttype": "path",
    "font.family": "DejaVu Sans", "font.size": 8.5, "text.color": INK,
    "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "axes.linewidth": 0.8,
    "xtick.color": INK2, "ytick.color": INK2, "xtick.major.size": 0, "ytick.major.size": 0,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": 0.8,
    "lines.solid_capstyle": "round", "lines.solid_joinstyle": "round",
    "legend.frameon": False, "legend.fontsize": 8,
}


def _save(fig, out: Path) -> None:
    buf = io.BytesIO()
    fig.savefig(buf, format="svg", metadata={"Date": None}, bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_bytes(buf.getvalue().replace(b"\r\n", b"\n"))


def example_range(values: list[float], k_star: float, g: float) -> tuple[float, float, bool]:
    """Y limits for figure 1; K* is drawn only if it lies within five strike gaps of the path."""
    lo, hi = min(values), max(values)
    show = lo - 5 * g <= k_star <= hi + 5 * g
    if show:
        lo, hi = min(lo, k_star), max(hi, k_star)
    pad = (hi - lo) * 0.08
    return lo - pad, hi + pad, show


def example(res: dict, out: Path) -> None:
    """Figure 1: one expiry day's index path 12:55–13:30, the averaging window, the settlement mean and K*."""
    ex = res["example_day"]
    t = ex["ticks"]
    minutes = [(int(h) * 60 + int(m) + int(s) / 60) - 13 * 60 for h, m, s in (x[0].split(":") for x in t)]
    values = [x[1] for x in t]
    lo, hi, show = example_range(values + [ex["s"]], ex["k_star"], ex["g"])
    with plt.rc_context(STYLE):
        fig, ax = plt.subplots(figsize=(6.5, 2.8))
        ax.axvspan(0, 25, color=GRID, linewidth=0)
        ax.text(0.4, 1.0, "averaging window", transform=ax.get_xaxis_transform(), va="top", color=INK2, fontsize=7.5)
        ax.plot(minutes, values, color=BLUE, linewidth=1.5)
        ax.axhline(ex["s"], color=INK2, linewidth=1, linestyle=DASH)
        ax.text(29.8, ex["s"], f"settlement {ex['s']:,.1f}", va="bottom", ha="right", color=INK2)
        title = f"TAIEX on {ex['date']}, 12:55–13:30"
        if show:
            ax.axhline(ex["k_star"], color=INK, linewidth=1)
            ax.text(-4.8, ex["k_star"], f"K* = {ex['k_star']:,.0f}", va="bottom", color=INK)
        else:
            side = "below" if ex["k_star"] < ex["i1300"] else "above"
            title += f"; K* = {ex['k_star']:,.0f} is {abs(ex['i1300'] - ex['k_star']):,.0f} points {side} the 13:00 index"
        ax.set_ylim(lo, hi)
        ax.set_xlim(-5, 30)
        ax.set_xticks([-5, 0, 5, 10, 15, 20, 25, 30],
                      ["12:55", "13:00", "13:05", "13:10", "13:15", "13:20", "13:25", "13:30"])
        ax.set_title(title, loc="left", fontsize=8.5)
        _save(fig, out)


def distribution(res: dict, out: Path) -> None:
    """Figure 2: share of days by move toward K*, expiry days vs other days."""
    d = res["distribution"]
    edges = np.array(d["edges"])
    with plt.rc_context(STYLE):
        fig, ax = plt.subplots(figsize=(6.5, 2.8))
        ax.stairs(d["other"], edges, color=ORANGE, linewidth=2, linestyle=DASH, label="Other days")
        ax.stairs(d["expiry"], edges, color=BLUE, linewidth=2, label="Expiry days")
        ax.axvline(0, color=AXIS, linewidth=0.8)
        ax.set_xlabel("Move toward K*, 13:00 to settlement (strike gaps; > 0 = toward)")
        ax.set_title("Share of days", loc="left", fontsize=8.5)
        ax.legend(loc="upper right")
        _save(fig, out)


def did(res: dict, out: Path) -> None:
    """Figure 3: monthly mean move toward K*, Fridays vs Mondays and Tuesdays, around the Friday-expiry reform."""
    s = res["did_series"]
    x = pd.to_datetime(s["month"])
    as_float = lambda v: np.array([np.nan if a is None else a for a in v], dtype=float)  # noqa: E731
    with plt.rc_context(STYLE):
        fig, ax = plt.subplots(figsize=(6.5, 2.8))
        ax.axhline(0, color=AXIS, linewidth=0.8)
        ax.plot(x, as_float(s["mon_tue"]), color=ORANGE, linewidth=2, linestyle=DASH, label="Mondays and Tuesdays")
        ax.plot(x, as_float(s["friday"]), color=BLUE, linewidth=2, label="Fridays")
        reform = pd.Timestamp(res["meta"]["reform"])
        ax.axvline(reform, color=INK2, linewidth=1)
        ax.text(reform, 1.0, "  Friday weeklies start", transform=ax.get_xaxis_transform(), va="top", color=INK2)
        ax.set_title("Monthly mean move toward K* (strike gaps)", loc="left", fontsize=8.5)
        ax.legend(loc="lower left")
        _save(fig, out)


THIN = 20  # years with fewer expiry days than this are drawn hollow and labelled with n, as on the site


def thin_years(rows: list[dict]) -> list[int]:
    return [r["year"] for r in rows if r["n_expiry"] < THIN]


def by_year(res: dict, out: Path) -> None:
    """Figure 4: expiry-day minus other-day mean move, by year; thin years hollow, with their n."""
    rows = res["by_year"]
    thin = thin_years(rows)
    with plt.rc_context(STYLE):
        fig, ax = plt.subplots(figsize=(6.5, 2.6))
        ax.axhline(0, color=AXIS, linewidth=0.8)
        ax.plot([r["year"] for r in rows], [r["effect"] for r in rows], color=BLUE, linewidth=1, linestyle=DASH)
        full = [r for r in rows if r["year"] not in thin]
        ax.plot([r["year"] for r in full], [r["effect"] for r in full], color=BLUE, linewidth=2, marker="o",
                markersize=5, markeredgecolor="white", markeredgewidth=1.5)
        ys = [r["effect"] for r in rows]
        for i, r in enumerate(rows):
            if r["year"] in thin:
                ax.plot(r["year"], r["effect"], marker="o", markersize=5, color="white", markeredgecolor=BLUE,
                        markeredgewidth=1.5)
                dip = all(ys[j] > ys[i] for j in (i - 1, i + 1) if 0 <= j < len(ys))  # lines leave upward: label below
                ax.annotate(str(r["n_expiry"]), (r["year"], r["effect"]), textcoords="offset points",
                            xytext=(0, -12 if dip else 6), ha="center", fontsize=7.5, color=INK2)
        ax.margins(y=0.15)
        ax.set_xticks([r["year"] for r in rows], [str(r["year"])[2:] for r in rows])
        ax.set_title("Expiry-day minus other-day mean move toward K*, by year (strike gaps)", loc="left", fontsize=8.5)
        _save(fig, out)


def draw_all(res: dict, folder: Path) -> None:
    example(res, Path(folder) / "fig1_example.svg")
    distribution(res, Path(folder) / "fig2_distribution.svg")
    did(res, Path(folder) / "fig3_did.svg")
    by_year(res, Path(folder) / "fig4_by_year.svg")
