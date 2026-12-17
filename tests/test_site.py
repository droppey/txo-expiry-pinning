import json
import re

from study.config import ROOT

HTML = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
JS = (ROOT / "site" / "data.js").read_text(encoding="utf-8")
DATA = json.loads(JS.removeprefix("window.DATA = ").removesuffix(";\n"))
TESTS = {t["label"]: t for t in DATA["tests"]}


def test_site_reads_only_data_js():
    assert '<script src="data.js"></script>' in HTML
    assert not re.search(r'<(script|img|link|iframe)[^>]+(src|href)="(https?:)?//', HTML)
    assert "@import" not in HTML and "fetch(" not in HTML and "XMLHttpRequest" not in HTML


def test_lang_viewport_and_dark_mode():
    assert '<html lang="zh-Hant">' in HTML and 'name="viewport"' in HTML and "prefers-color-scheme" in HTML


def test_every_figure_has_a_text_summary():
    figures = re.findall(r'<figure class="exhibit" id="(fig\d)">(.*?)</figure>', HTML, re.S)
    assert [f for f, _ in figures] == ["fig1", "fig2", "fig3", "fig4"]
    assert all('class="summary"' in body for _, body in figures)


def test_not_advice_and_paper_link():
    assert "不是投資建議" in HTML and 'href="txo-expiry-pinning.pdf"' in HTML


def test_headline_matches_the_main_test():
    head = re.search(r'<h1 class="headline">(.*?)</h1>', HTML, re.S).group(1)
    assert TESTS["main"]["significant"] is False and "沒有偵測到" in head
    assert not re.search(r"\d", head.replace("2012–2026", ""))  # 標題的數字只有期間，其他數字由 data.js 填入


def test_exploratory_and_unanswerable_friday_test_are_labeled():
    assert TESTS["friday_did"]["n_expiry"] <= 5 and "事後探索" in HTML and "答不了" in HTML
    assert TESTS["friday_did_all_days"]["role"] == "exploratory"


def test_readme_numbers_match_data():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    m = TESTS["main"]
    for x in (-m["effect"], m["p1"], m["p2"]):
        assert f"{x:.3f}" in readme
    assert f"−{-m['ci_low']:.3f} 到 +{m['ci_high']:.3f}" in readme and f"{DATA['mde']['mde_g']:.2f} 個間距" in readme
    assert f"{DATA['meta']['n_days']:,} 個交易日" in readme
