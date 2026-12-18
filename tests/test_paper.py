import json
import re

import typst

import run
from study.config import PAPER, RESULTS_JSON, ROOT

MAIN = PAPER / "main.typ"
# Decimals main.typ may contain: set values only (test level and the d0 floor 0.05, power 0.8, landing band 0.5,
# p display floor 0.001).
SET_DECIMALS = {"0.05", "0.8", "0.5", "0.001"}
REQUIRED = {"ni2005", "golez2012", "avellaneda2003", "chow2013", "welch1947", "bertrand2004", "taifex2026"}


def _results() -> dict:
    return json.loads(RESULTS_JSON.read_text(encoding="utf-8"))


def test_results_json_matches_data_js():
    js = (ROOT / "site" / "data.js").read_text(encoding="utf-8")
    assert _results() == json.loads(js[js.index("{"):js.rindex("}") + 1])


def test_paper_compiles(tmp_path):
    out = tmp_path / "paper.pdf"
    run.paper(out)
    assert out.read_bytes().startswith(b"%PDF")


def test_pdf_is_deterministic(tmp_path):
    a, b = tmp_path / "a.pdf", tmp_path / "b.pdf"
    run.paper(a)
    run.paper(b)
    assert a.read_bytes() == b.read_bytes()


def test_every_reference_has_url_or_doi():
    entries = re.split(r"\n(?=@)", (PAPER / "refs.bib").read_text(encoding="utf-8").strip())
    keys = {re.match(r"@\w+\{([^,]+),", e).group(1) for e in entries}
    assert REQUIRED <= keys, REQUIRED - keys
    missing = [e.split(",", 1)[0] for e in entries if not re.search(r"^\s*(url|doi)\s*=", e, re.M)]
    assert not missing, missing
    used = set(re.findall(r"@([a-z]+\d{4})", MAIN.read_text(encoding="utf-8")))
    assert used == keys, (keys - used, used - keys)


def test_no_result_numbers_typed_by_hand():
    text = MAIN.read_text(encoding="utf-8")
    assert 'json("/results/results.json")' in text and 'json("/results/mde.json")' in text
    decimals = set(re.findall(r"(?<![\w.])\d*\.\d+(?![\d.]|pt|mm|cm|em|fr)", text))
    assert decimals <= SET_DECIMALS, decimals - SET_DECIMALS


def _query(label: str) -> list:
    return json.loads(typst.query(str(MAIN), f"<{label}>", root=str(ROOT), ignore_system_fonts=True))


def test_headline_verdicts_match_results():
    t = {x["label"]: x for x in _results()["tests"]}
    assert _query("headline")[0]["value"] == {"main_sig": t["main"]["significant"]}
    assert t["main"]["significant"] is False   # the site's wording: 沒有偵測到


def test_review_caveats_in_paper():
    text = MAIN.read_text(encoding="utf-8")
    assert "which did not change" not in text and "does not reward a day that overshoots" not in text
    assert "would have been found" not in text and "would most likely have been detected" not in text
    assert "not informative" in text and "as noisy as" in text and "drift" in text and "understates" in text
    assert "moving slightly _away_" not in text


def _abstract(text: str) -> str:
    return text[text.index("*Abstract.*"):text.index("*JEL:*")]


def test_outside_review_fixes_in_paper():
    from study import stats
    text = MAIN.read_text(encoding="utf-8")
    ab = _abstract(text)
    assert "must happen in that window" not in text           # a push before 13:00 also moves the average
    assert "Welch" in ab and "randomization" in ab and "index points" in ab
    assert all(f"{label}:" in text for label in stats.EXPLORATORY)  # every post hoc row has a table label
    assert "<tab-sample>" in text and "<sec-posthoc>" in text and "net short" in text
    assert "0.05 gaps of $K^*$, hence" in text                # why the landing row has more days


def test_reference_formatting():
    bib = (PAPER / "refs.bib").read_text(encoding="utf-8")
    stoll = bib[bib.index("@article{stoll1987"):]
    stoll = stoll[:stoll.index("\n}")]
    assert "16--28" in stoll and "10.2469/faj.v43.n2.16" in stoll
    assert '"{Student' not in bib                             # straight quotes inside a title print as ''
    assert 'show "?.": "?"' in MAIN.read_text(encoding="utf-8")  # hayagriva adds a period after a closing ?


def test_committed_pdf_and_figures_are_fresh(tmp_path):
    """The PDF and figures in the repo are what the current code and results build; rerun run.py if this fails."""
    from study import figures
    from study.config import PDF
    figures.draw_all(json.loads(RESULTS_JSON.read_text(encoding="utf-8")), tmp_path)
    for f in tmp_path.glob("*.svg"):
        assert f.read_bytes() == (PAPER / f.name).read_bytes(), f.name
    out = tmp_path / "paper.pdf"
    run.paper(out)
    assert out.read_bytes() == PDF.read_bytes(), "site PDF is stale"


def test_no_typst_punctuation_traps():
    """Markup that Typst renders wrongly: a semicolon right after #expr ends the expression and vanishes,
    and an apostrophe after a digit or a closing parenthesis comes out as a prime or an opening quote."""
    text = MAIN.read_text(encoding="utf-8")
    for pattern, what in ((r"#[\w.\-]+(\([^()\n]*\))?(\[[^\[\]\n]*\])*;\s", "write \\; after #expr"),
                          (r"\d'", "use ’ after a digit"), (r"\)'", "use ’ after a parenthesis")):
        hits = [m.group(0) for m in re.finditer(pattern, text)]
        assert not hits, f"{what}: {hits}"
