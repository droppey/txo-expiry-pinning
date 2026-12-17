import io
import json
import zipfile

import pytest

from study import net

HEADER = "交易日期,契約,到期月份(週別),履約價,買賣權,開盤價,最高價,最低價,收盤價,成交量,結算價,未沖銷契約數,最後最佳買價,最後最佳賣價,歷史最高價,歷史最低價,是否因訊息面暫停交易,交易時段,漲跌價,漲跌%,"


@pytest.fixture
def tmp_raw(tmp_path, monkeypatch):
    monkeypatch.setattr(net, "RAW", tmp_path)
    monkeypatch.setattr(net, "TWSE_PAUSE", 0)
    return tmp_path


@pytest.fixture
def fake_download(monkeypatch):
    calls = []

    def install(body: bytes):
        def fake(url, form=None):
            calls.append((url, form))
            return body
        monkeypatch.setattr(net, "_download", fake)
        return calls
    return install


def twse(rows, stat="OK"):
    return json.dumps({"stat": stat, "fields": ["時間", "發行量加權股價指數"], "data": rows}).encode()


def test_twse_error_reply_is_not_cached(tmp_raw, fake_download):
    fake_download(json.dumps({"stat": "很抱歉，沒有符合條件的資料!"}).encode())
    with pytest.raises(RuntimeError):
        net.intraday("2025-11-12")
    assert not list(tmp_raw.rglob("*.csv"))


def test_intraday_keeps_only_window(tmp_raw, fake_download):
    fake_download(twse([["09:00:00", "1.00"], ["12:54:55", "2.00"], ["12:55:00", "3.00"],
                        ["13:00:00", "4.00"], ["13:30:00", "5.00"]]))
    assert [t for t, _ in net.intraday("2025-11-12")] == ["12:55:00", "13:00:00", "13:30:00"]


def test_intraday_parses_thousands(tmp_raw, fake_download):
    fake_download(twse([["13:00:00", "28,025.03"]]))
    assert net.intraday("2025-11-12") == [("13:00:00", 28025.03)]


def test_intraday_reads_cache_second_time(tmp_raw, fake_download):
    calls = fake_download(twse([["13:00:00", "28,025.03"]]))
    net.intraday("2025-11-12")
    net.intraday("2025-11-12")
    assert len(calls) == 1


def test_taifex_html_reply_is_not_cached(tmp_raw, fake_download):
    fake_download("<html><body>系統忙碌</body></html>".encode("cp950"))
    with pytest.raises(RuntimeError):
        net.option_rows(year=2013)
    assert not list(tmp_raw.glob("*"))


def test_option_rows_keeps_txo_regular_session_only(tmp_raw, fake_download):
    body = "\r\n".join([
        HEADER,
        "2013/01/02,TXO,201301W2,7600,買權,-,-,-,-,0,100,5,-,-,-,-,,一般,-,-,",
        "2013/01/02,TXO,201301W2,7600,買權,-,-,-,-,0,-,-,-,-,-,-,,盤後,-,-,",
        "2013/01/02,TEO,201301,300,買權,-,-,-,-,0,1,5,-,-,-,-,,一般,-,-,",
    ]).encode("cp950")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("2013_opt.csv", body)
    fake_download(buf.getvalue())
    rows = net.option_rows(year=2013)
    # only the five fields the study reads are kept: date, contract, strike, call/put, open interest
    assert rows == [["2013/01/02", "201301W2", "7600", "買權", "5"]]


HEADER16 = "交易日期,契約,到期月份(週別),履約價,買賣權,開盤價,最高價,最低價,收盤價,成交量,結算價,未沖銷契約數,最後最佳買價,最後最佳賣價,歷史最高價,歷史最低價"


def test_option_rows_reads_every_file_in_the_zip(tmp_raw, fake_download):
    # From 2016 the yearly zip holds one csv per month (some months split in two).
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for m in (1, 2):
            z.writestr(f"2016_opt_{m}.csv", (HEADER + f"\r\n2016/{m}/4,TXO,20160{m},8000,買權,-,-,-,-,0,1,3,-,-,-,-,,一般,-,-,").encode("cp950"))
    fake_download(buf.getvalue())
    assert [r[0] for r in net.option_rows(year=2016)] == ["2016/1/4", "2016/2/4"]


def test_option_rows_without_session_column_are_regular(tmp_raw, fake_download):
    # Before the 2017 night session the files have no 交易時段 column.
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("2012_opt.csv", (HEADER16 + "\r\n2012/11/28,TXO,201212W1,7500,買權,0,0,0,0,0,12,7,0,0,0,0").encode("cp950"))
    fake_download(buf.getvalue())
    assert len(net.option_rows(year=2012)) == 1


def test_option_rows_month_query(tmp_raw, fake_download):
    calls = fake_download((HEADER + "\r\n2026/02/03,TXO,202602W1,30000,賣權,1,1,1,1,1,1,9,-,-,-,-,,一般,-,-,").encode("cp950"))
    rows = net.option_rows(month=(2026, 2))
    assert len(rows) == 1
    assert calls[0][1]["queryStartDate"] == "2026/02/01" and calls[0][1]["queryEndDate"] == "2026/02/28"


# Shape copied from the live page: upper-case tags, and the first row's <TR> is never closed.
FSP_HTML = """<tbody> <TR bgcolor="#FFFFFF" class="12bk"> <TD width="14%" align=middle>2025/11/14</TD>
<TD width="10%" align=middle>202511F2</TD> <TD width="10%" align=right>27455</TD>
<TR bgcolor="#FFFFFF" class="12bk"> <TD width="14%" align=middle>2025/11/12</TD>
<TD width="10%" align=middle>202511W2 </TD> <TD width="10%" align=right>28,058</TD> </TR> </tbody>"""


def test_fsp_table_parses_rows(tmp_raw, fake_download):
    fake_download(FSP_HTML.encode("utf-8"))
    rows = net.fsp_table(2025)
    assert ("2025-11-12", "202511W2", 28058.0) in rows and len(rows) == 8  # same fake page for all four quarters


def test_fsp_table_empty_raises(tmp_raw, fake_download):
    fake_download("<table><tr><th>最後結算日</th></tr></table>".encode("utf-8"))
    with pytest.raises(RuntimeError):
        net.fsp_table(2025)
    assert not list(tmp_raw.glob("*"))


def test_fsp_table_asks_one_quarter_at_a_time(tmp_raw, monkeypatch):
    # The page returns only the last three months of a longer range, so a year takes four queries.
    def fake(url, form=None):
        m = int(form["start_month"])
        assert int(form["end_month"]) == m + 2 and form["start_year"] == form["end_year"] == "2025"
        return (f'<TD>2025/{m:02}/15</TD><TD>2025{m:02}W3</TD><TD>100</TD>').encode()
    monkeypatch.setattr(net, "_download", fake)
    assert [r[0] for r in net.fsp_table(2025)] == ["2025-01-15", "2025-04-15", "2025-07-15", "2025-10-15"]


def test_fsp_table_can_start_mid_year(tmp_raw, monkeypatch):
    asked = []
    def fake(url, form=None):
        asked.append(form["start_month"])
        return f'<TD>2012/{int(form["start_month"]):02}/15</TD><TD>x</TD><TD>1</TD>'.encode()
    monkeypatch.setattr(net, "_download", fake)
    net.fsp_table(2012, from_month=10)
    assert asked == ["10"]


EMPTY_FSP = "<table><tbody> </tbody></table><p>註：</p><li>臺指選擇權(TXO)資料自2002年1月開始；</li>"


def test_fsp_quarter_the_site_leaves_empty_is_no_rows(tmp_raw, fake_download):
    # The page really has no rows for some quarters (2012-Q2, 2025-Q2) but is otherwise a normal page.
    fake_download(EMPTY_FSP.encode("utf-8"))
    assert net.fsp_table(2025) == []


def test_fsp_months_are_zero_padded(tmp_raw, monkeypatch):
    # The page silently ignores "4" and answers with another quarter; "04" works.
    asked = []
    def fake(url, form=None):
        asked.append((form["start_month"], form["end_month"]))
        return f'<TD>2025/{form["start_month"]}/15</TD><TD>x</TD><TD>1</TD>'.encode()
    monkeypatch.setattr(net, "_download", fake)
    net.fsp_table(2025)
    assert asked == [("01", "03"), ("04", "06"), ("07", "09"), ("10", "12")]


def test_download_retries_reset_connections_and_5xx(monkeypatch):
    import urllib.error
    waits, calls = [], []

    class Reply:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b"ok"

    def fake_urlopen(req, timeout, context):
        calls.append(1)
        if len(calls) == 1:
            raise urllib.error.URLError(ConnectionResetError(10054, "reset"))
        if len(calls) == 2:
            raise urllib.error.HTTPError("u", 520, "", {}, None)
        return Reply()
    monkeypatch.setattr(net.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(net.time, "sleep", waits.append)
    assert net._download("https://example.invalid") == b"ok"
    assert len(calls) == 3 and waits == sorted(waits) and waits[-1] > waits[0]


def test_download_does_not_retry_404(monkeypatch):
    import urllib.error
    def fake_urlopen(req, timeout, context):
        raise urllib.error.HTTPError("u", 404, "", {}, None)
    monkeypatch.setattr(net.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(net.time, "sleep", lambda s: None)
    with pytest.raises(urllib.error.HTTPError):
        net._download("https://example.invalid")
