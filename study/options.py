"""TXO open interest by strike, the expiry calendar, and which contract is nearest to expiry on each day."""
import pandas as pd

CP = {"買權": "C", "賣權": "P"}


def parse(rows: list[list[str]]) -> pd.DataFrame:
    """net.option_rows rows → date, contract, strike, cp, oi ("-" means no open interest)."""
    df = pd.DataFrame({
        "date": pd.to_datetime([r[0] for r in rows], format="%Y/%m/%d"),
        "contract": pd.Categorical([r[1] for r in rows]),
        "strike": [float(r[2]) for r in rows],
        "cp": pd.Categorical([CP[r[3]] for r in rows]),
        "oi": [0 if r[4] in ("", "-") else int(r[4].replace(",", "")) for r in rows],
    })
    return df.astype({"oi": "int64"})


def expiries(fsp: list[tuple[str, str, float]]) -> pd.DataFrame:
    df = pd.DataFrame(fsp, columns=["date", "contract", "fsp"])
    df["date"] = pd.to_datetime(df["date"])
    return df.sort_values(["date", "contract"], ignore_index=True)


def expiries_from_oi(oi: pd.DataFrame, fsp: list[tuple[str, str, float]]) -> pd.DataFrame:
    """Each contract expires on the last day it appears; contracts still trading on the last day are left out.

    The official settlement price is attached where the TAIFEX page has one (some quarters it has none).
    """
    last = oi.groupby("contract", observed=True)["date"].max()
    last = last[last < oi["date"].max()]
    exp = pd.DataFrame({"date": last.to_numpy(), "contract": last.index.astype(str)})
    official = expiries(fsp)[["contract", "fsp"]] if fsp else pd.DataFrame(columns=["contract", "fsp"])
    exp = exp.merge(official, on="contract", how="left")
    return exp.astype({"fsp": "float64"}).sort_values(["date", "contract"], ignore_index=True)


def is_monthly(contracts: list[str]) -> bool:
    """Monthly contracts are plain YYYYMM; weeklies carry W or F."""
    return any(c.isdigit() for c in contracts)


def trading_days(oi: pd.DataFrame) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(sorted(oi["date"].unique()))


def nearest(day: pd.Timestamp, expiries: pd.DataFrame) -> tuple[pd.Timestamp, list[str]]:
    """The first expiry date on or after day, and every contract that expires then."""
    date = expiries.loc[expiries["date"] >= day, "date"].min()
    return date, sorted(expiries.loc[expiries["date"] == date, "contract"])


def prior_oi(day: pd.Timestamp, contracts: list[str], oi: pd.DataFrame,
             days: pd.DatetimeIndex) -> pd.DataFrame | None:
    """Open interest at the previous trading day's close, summed per strike across the given contracts."""
    before = days[days < day]
    if before.empty:
        return None
    rows = oi[(oi["date"] == before[-1]) & oi["contract"].isin(contracts)]
    if rows.empty:
        return None
    wide = rows.pivot_table(index="strike", columns="cp", values="oi", aggfunc="sum", fill_value=0)
    wide = wide.reindex(columns=["C", "P"], fill_value=0).rename(columns={"C": "call_oi", "P": "put_oi"})
    return wide.reset_index().rename_axis(columns=None).astype({"call_oi": "int64", "put_oi": "int64"})


def start_day(oi: pd.DataFrame, days: pd.DatetimeIndex) -> pd.Timestamp:
    """The first trading day after a weekly contract was first listed, so its T−1 open interest exists."""
    first = oi.loc[oi["contract"].str.contains("W"), "date"].min()
    return days[days > first][0]
