import pytest

from study import net

pytestmark = pytest.mark.live


@pytest.fixture
def tmp_raw(tmp_path, monkeypatch):
    monkeypatch.setattr(net, "RAW", tmp_path)


def test_intraday_live(tmp_raw):
    ticks = net.intraday("2025-11-12")
    assert ticks[-1][0] == "13:30:00" and 20000 < ticks[-1][1] < 40000


def test_fsp_live(tmp_raw):
    assert ("2025-11-12", "202511W2", 28058.0) in net.fsp_table(2025)


def test_option_month_live(tmp_raw):
    rows = net.option_rows(month=(2025, 11))
    assert rows and {r[0] for r in rows} >= {"2025/11/03", "2025/11/28"}
