"""Downloads with a local cache, so a rerun never asks the same server twice.

Every reply is checked before it is cached: an error page must raise, never be read back later as "no data".
"""
import calendar
import csv
import http.client
import io
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from study.config import RAW, TWSE_PAUSE

TAIFEX_OPT = "https://www.taifex.com.tw/cht/3/optDataDown"
TAIFEX_FSP = "https://www.taifex.com.tw/cht/5/optIndxFSP"
TWSE_INTRADAY = "https://www.twse.com.tw/rwd/zh/TAIEX/MI_5MINS_INDEX"
WINDOW = ("12:55:00", "13:30:00")


def ssl_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    # TW exchange certs lack a Subject Key Identifier; Python 3.13+ strict mode rejects them.
    ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT
    return ctx


WAITS = (1, 10, 30, 60, 120)  # seconds before each try; servers that reset connections need minutes, not seconds


def _download(url: str, form: dict | None = None) -> bytes:
    body = urllib.parse.urlencode(form).encode() if form else None
    req = urllib.request.Request(url, data=body, headers={"User-Agent": "Mozilla/5.0"})
    for attempt, wait in enumerate(WAITS):
        time.sleep(wait)
        try:
            with urllib.request.urlopen(req, timeout=120, context=ssl_context()) as r:
                return r.read()
        except urllib.error.HTTPError as e:  # a subclass of URLError, so it comes first
            if e.code < 500 or attempt == len(WAITS) - 1:
                raise
        except (urllib.error.URLError, http.client.IncompleteRead, ConnectionError, TimeoutError):
            # TAIFEX drops yearly files halfway; TWSE resets the connection when asked too often
            if attempt == len(WAITS) - 1:
                raise


def _write(cache: Path, data: bytes) -> None:
    cache.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache.with_name(cache.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, cache)  # an interrupted write never leaves half a file behind


def _option_csv(body: bytes, what: str) -> list[list[str]]:
    if body[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(body)) as z:  # from 2016 one csv per month, some months in two
            parts = [z.read(name) for name in sorted(z.namelist())]
    else:
        parts = [body]
    out = []
    for part in parts:
        # csv, not pandas: yearly files have one more field per row than in the header
        rows = [r for r in csv.reader(io.StringIO(part.decode("cp950", "replace"))) if len(r) > 1]
        if not rows or rows[0][0].strip() != "交易日期":
            raise RuntimeError(f"TAIFEX {what}: the reply is not an option price file")
        # Files before the 2017 night session have no 交易時段 column: every row is the regular session.
        # Keep only date, contract, strike, call/put, open interest: whole rows for 14 years do not fit in memory.
        out += [[r[0].strip(), r[2].strip(), r[3].strip(), r[4].strip(), r[11].strip()] for r in rows[1:]
                if r[1].strip() == "TXO" and (len(r) <= 17 or r[17].strip() == "一般")]
        del rows
    return out


def option_rows(year: int | None = None, month: tuple[int, int] | None = None) -> list[list[str]]:
    """TXO regular-session [date, contract, strike, call/put, open interest] of one yearly file, or one month."""
    if year is not None:
        name, form = f"{year}", {"down_type": "2", "his_year": str(year)}
    else:
        y, m = month
        name = f"{y}-{m:02}"
        form = {"down_type": "1", "commodity_id": "TXO", "queryStartDate": f"{y}/{m:02}/01",
                "queryEndDate": f"{y}/{m:02}/{calendar.monthrange(y, m)[1]:02}"}
    cache = RAW / f"taifex_opt_{name}.bin"
    body = cache.read_bytes() if cache.exists() else _download(TAIFEX_OPT, form)
    rows = _option_csv(body, name)
    if not cache.exists():
        _write(cache, body)
    return rows


FSP_ROW = re.compile(r"<TD[^>]*>\s*(\d{4})/(\d{2})/(\d{2})\s*</TD>\s*<TD[^>]*>\s*([^<]+?)\s*</TD>\s*"
                     r"<TD[^>]*>\s*([\d,]+(?:\.\d+)?)\s*</TD>", re.I)


SITE_NOTE = "臺指選擇權(TXO)資料自2002年1月開始"  # footnote on every real page, error pages lack it


def _fsp_rows(html: str, what: str) -> list[tuple[str, str, float]]:
    rows = [(f"{y}-{m}-{d}", c, float(v.replace(",", ""))) for y, m, d, c, v in FSP_ROW.findall(html)]
    # The site really has no rows for some quarters (2012-Q2, 2025-Q2); that page still has its table and notes.
    if not rows and not ("<tbody>" in html and SITE_NOTE in html):
        raise RuntimeError(f"TAIFEX final settlement prices {what}: the reply is not the price page")
    return rows


def fsp_table(year: int, from_month: int = 1) -> list[tuple[str, str, float]]:
    """(date, contract, final settlement price) of every TXO contract that expired in that calendar year.

    The page returns only the last three months of a longer range, so each quarter is its own query.
    from_month skips earlier quarters (the site has no rows at all for 2012-Q2, before the study starts).
    """
    out = []
    for first in (q for q in (1, 4, 7, 10) if q + 2 >= from_month):
        what = f"{year}-Q{(first + 2) // 3}"
        cache = RAW / f"fsp_{what}.html"
        if cache.exists():
            rows = _fsp_rows(cache.read_text(encoding="utf-8"), what)
        else:
            body = _download(TAIFEX_FSP, {"commodityIds": "2", "_all": "on", "start_year": str(year),
                                          "start_month": f"{first:02}", "end_year": str(year),
                                          "end_month": f"{first + 2:02}"})  # unpadded months are ignored
            rows = _fsp_rows(body.decode("utf-8", "replace"), what)
            _write(cache, body)
        out += sorted(rows)
    return out


def intraday(day: str) -> list[tuple[str, float]]:
    """(time, TAIEX) from 12:55:00 to 13:30:00 of one trading day; day is YYYY-MM-DD."""
    cache = RAW / "intraday" / f"{day.replace('-', '')}.csv"
    if not cache.exists():
        time.sleep(TWSE_PAUSE)  # TWSE blocks clients that ask too fast
        payload = json.loads(_download(f"{TWSE_INTRADAY}?date={day.replace('-', '')}&response=json"))
        if payload.get("stat") != "OK" or not payload.get("data"):
            raise RuntimeError(f"TWSE intraday {day}: stat={payload.get('stat')!r}")
        rows = [(r[0], r[1].replace(",", "")) for r in payload["data"] if WINDOW[0] <= r[0] <= WINDOW[1]]
        if not rows:
            raise RuntimeError(f"TWSE intraday {day}: nothing between {WINDOW[0]} and {WINDOW[1]}")
        _write(cache, "".join(f"{t},{v}\n" for t, v in rows).encode())
    return [(t, float(v)) for t, v in (line.split(",") for line in cache.read_text().splitlines())]
