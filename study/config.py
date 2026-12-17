"""Dates and parameters fixed in DESIGN.md (commit 8bb4c02) before any result was seen."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"

DATA_END = "2026-11-30"
FETCH_END = "2026-12-16"    # option files run past DATA_END so contracts near the end show their expiry
REFORM = "2025-07-11"       # first Friday weekly expiry (Friday weeklies listed 2025-06-27)
EXAMPLE_DAY = "2026-11-18"  # figure 1, fixed before looking: the 2026-11 monthly expiry

MAIN_D0 = 2.0               # main sample: d0 <= 2 strike gaps
MIN_D0 = 0.05               # below this the direction toward K* means nothing
LOW_OI_SHARE = 0.2          # drop days whose nearest-contract OI < 20% of that year's median
MAX_GAP = 300               # seconds between ticks in 13:00-13:30
LANDING = 0.5               # d1 <= half a gap counts as landing on K*
LOCAL_GAPS = 5              # post hoc: the local target is the max-OI strike within 5 gaps of the 13:00 index
SETTLE_TOL = 1.0            # own S vs official FSP, index points
SETTLE_SHARE = 0.95

N_PERM = 10_000
N_BOOT = 5_000
MDE_SIMS = 500
MDE_PERM = 1_000
MDE_STEP = 0.01
SEED = 20261217
TWSE_PAUSE = 2              # plus the 1 s every download waits: 3 s between TWSE requests

PAPER = ROOT / "paper"
RESULTS_JSON = ROOT / "results" / "results.json"
MDE_JSON = ROOT / "results" / "mde.json"
PDF = ROOT / "site" / "txo-expiry-pinning.pdf"
PDF_TIMESTAMP = 1797465600  # 2026-12-17 00:00 UTC, so the PDF bytes do not change between runs
