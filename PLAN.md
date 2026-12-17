# 1-5 台指選擇權結算日釘住：實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal：** 量出 2012-11 到 2026-11-30 每個交易日 13:00–13:30 指數往 K\* 的移動 m，比較結算日和平常日，加上星期五改制的差異中的差異；產出靜態網站、英文論文 PDF，和一個指令就能重跑的程式。

**Architecture：** Python 分成下載（`net.py`）、選擇權資料（`options.py`）、每日量測（`measure.py`）、統計（`stats.py`）、輸出（`export.py`、`figures.py`）。
- `run.py fetch`：抓齊原始資料（盤中指數第一次要幾個小時，可中斷、可續抓）。
- `run.py check`：結算價核對和合理性檢查，不看結果。
- `run.py mde`：只用平常日算 MDE，寫 `results/mde.json`。
- `run.py`（不帶參數）：產生 `results/results.json`、`site/data.js`、SVG 圖，再編論文 PDF。

**Tech Stack：** Python 3.12（uv）、pandas、numpy、statsmodels、matplotlib、typst（PyPI）、pytest。

**Spec：** `DESIGN.md`（同資料夾，使用者 2026-12-17 確認，commit 8bb4c02）。

所有指令都在 `Work/1-5-txo-expiry-pinning/` 裡執行，測試用 `uv run python -m pytest`。1-3（`../1-3-foreign-futures-positions/`）只能讀和複製，不能改，也不能 import。

## Global Constraints

- **看結果的順序：** Task 6 的 MDE commit 之前，不能算任何結算日的 m、pull、d₁ 統計，也不能用真實資料「先跑跑看」主要或次要檢定。Task 1–5 的測試只用假資料；Task 4 的結算價核對只比 S 和官方結算價，不算 m。看到結果後不能改檢定或規格；真的要改，先問使用者，網站和論文寫明是事後加的。
- **期間：** 起點 = 第一個週選契約（代號含 `W`）在行情檔出現後的第一個交易日；終點 `DATA_END = "2026-11-30"`。行情檔抓到 `FETCH_END = "2026-12-16"`，讓終點附近的契約都看得到到期日。
- **結算規則：** S = 13:00:00 到 13:25:00（含頭尾）每一筆揭示的加權指數，加上當天最後一筆（13:30:00 收盤）的簡單平均。這是期交所公式的寫法；Task 4 用官方結算價核對，至少 95% 的結算日 |S − 官方| ≤ 1 點才往下做。
- **定義（照 DESIGN §6）：**
  - 結算日清單 = 期交所最後結算價一覽表（TXO）的日期；同一天可能有兩個契約。
  - 最近到期契約 = 到期日 ≥ T 的最早那一天到期的所有契約；K\* 用它們在 **T−1** 的未平倉量，買權加賣權、所有契約合計，取最大；同分取離 T−1 收盤指數最近的，再同分取較低的。
  - g = K\* 到相鄰履約價的最小距離（同一組契約在 T−1 列出的履約價）。
  - I₁₃₀₀ = 13:00:00 那筆，沒有就取之前最後一筆。d₀ = |I₁₃₀₀ − K\*|/g，d₁ = |S − K\*|/g。
  - m = (S − I₁₃₀₀)·sign(K\* − I₁₃₀₀)/g；pull = d₀ − d₁。
- **樣本：** 主要樣本 d₀ ≤ 2。排除：13:00–13:30 相鄰兩筆間隔超過 300 秒（或缺 13:00 前後、13:30 那筆）；T−1 沒有最近到期契約的未平倉；最近到期契約在 T−1 的未平倉合計 < 同一曆年這個數字中位數的 20%。m 的檢定另外排除 d₀ < 0.05。每種排除都分結算日／平常日報告天數。
- **檢定：** 兩個 p 值都 < 0.05 才寫「顯著」，雙尾。
  - 主要：Welch t + 年內打亂結算日標籤的置換（`N_PERM = 10000`）；95% 信賴區間用以週為單位的 bootstrap（`N_BOOT = 5000`）。
  - DiD：樣本星期一、二、五；m = a + b₁·Fri + b₂·Post + b₃·Fri×Post，標準誤以週為群組；第二個 p 值用假改制日（2018-01-01 起每週一個，改制後窗口長度和真的一樣，整段落在 2025-06-27 之前）。改制日 `REFORM = "2025-06-27"`。星期四單獨報告。
  - 劑量：只用結算日，m ~ d₀ + 集中度，集中度係數 t 檢定 + 年內打亂集中度的置換。
  - 落點：d₁ ≤ 0.5 的比例，兩比例 z 檢定 + 年內打亂標籤的置換。
  - `SEED = 20261217`。
- **穩健性（照 DESIGN §7）：** 全部交易日；pull 取代 m；只拿星期二、四當對照；K\* 換成買權最大、賣權最大、最大痛點；只看 2018 年以後；逐年；d₀ ≤ 1、d₀ ≤ 3。
- **下載：**
  - 錯誤回應一律丟錯、不寫快取：證交所 `stat` 不是 `OK`、期交所回的不是行情檔（第一欄不是 `交易日期`）、結算價頁面解析不到任何一列。
  - 證交所請求之間至少隔 3 秒；盤中指數只把 12:55:00–13:30:00 的「時間、加權指數」兩欄存成快取（每天一個小 CSV），不存整個回應。
  - SSL 只關 `VERIFY_X509_STRICT`。
  - 原始資料放 `data/raw/`，不進 git（`.gitignore`）。
- **輸出：** 網站繁體中文；論文英文，數字一律從 `results/results.json` 讀。網站圖 1 的日期固定為 2026-11 的月選結算日（2026-11-18，Task 4 用結算價表確認）。
- **可重現：** 同一份原始資料重跑，`results.json`、SVG、PDF 位元組相同（SVG 去日期、固定 `svg.hashsalt`；PDF 用固定 `PDF_TIMESTAMP`）。
- **git：** 身分已設（Droppey 的 noreply）。只做本機 commit，不 push；公開前要問使用者。

## Review Focus

1. 證交所或期交所回 HTTP 200 但內容是錯誤頁或「查無資料」：要丟錯、不寫快取，不能變成「那天沒資料」被默默排除。→ Task 1 `test_twse_error_reply_is_not_cached`、`test_taifex_html_reply_is_not_cached`
2. 假日順延讓兩個契約同一天到期，或某週沒有星期三結算：K\* 要合併兩個契約，最近到期契約要跳到正確的那天。→ Task 2 `test_two_contracts_same_day_are_merged`、`test_holiday_shifted_expiry`
3. 剛掛牌的契約在 T−1 未平倉很少或不存在：要被排除並計數，不能拿雜訊 K\*。→ Task 3 `test_low_oi_day_is_flagged`、`test_missing_oi_day_is_flagged`
4. 盤中資料中間斷掉（例如系統異常停了 10 分鐘）或是 15 秒頻率：S 照公式算，間隔超過 300 秒就排除。→ Task 3 `test_gap_over_300s_is_flagged`、`test_settlement_mean_15s_and_5s`
5. 檢定在沒有效果的資料上誤判太多：年內置換和假改制日的誤判率要接近 5%。→ Task 5 `test_main_test_size_near_5pct`、`test_did_placebo_size_near_5pct`

## 檔案

| 檔案 | 負責 |
|---|---|
| `pyproject.toml`、`.python-version`、`.gitignore` | 套件和版本（照 1-3） |
| `study/config.py` | 日期、參數、路徑 |
| `study/net.py` | 下載、快取、錯誤處理 |
| `study/options.py` | 解析選擇權行情、結算日清單、最近到期契約、T−1 未平倉 |
| `study/measure.py` | 每天的 K\*、g、集中度、最大痛點、I₁₃₀₀、S、d₀、d₁、m、pull、排除旗標 |
| `study/stats.py` | 所有檢定、bootstrap、MDE |
| `study/export.py` | 組 results.json 和 site/data.js |
| `study/figures.py` | 論文用 SVG |
| `run.py` | fetch / check / mde / 全部 / paper |
| `site/index.html`、`site/data.js` | 靜態網站 |
| `paper/main.typ`、`paper/refs.bib` | 英文論文 |
| `tests/` | 每個模組一個測試檔，`test_live.py` 標 `live` |

---

### Task 1：專案骨架和下載

**Files:**
- Create: `pyproject.toml`、`.python-version`、`.gitignore`、`study/__init__.py`、`study/config.py`、`study/net.py`
- Test: `tests/test_net.py`、`tests/test_live.py`

**Interfaces:**
- Produces:
  - `net.option_rows(year: int | None = None, month: tuple[int, int] | None = None) -> list[list[str]]`：TXO 一般時段的原始列（年度檔或某年某月），已去掉表頭。
  - `net.fsp_table(start: tuple[int, int], end: tuple[int, int]) -> list[tuple[str, str, float]]`：(日期 `YYYY-MM-DD`, 契約代號, 最後結算價)，只有 TXO。
  - `net.intraday(day: str) -> list[tuple[str, float]]`：(時間 `HH:MM:SS`, 加權指數)，只含 12:55:00–13:30:00。
  - `net.ssl_context()`、私有 `_download`、`_write` 照 1-3 的 `study/net.py`。

- [ ] **Step 1：建骨架。** `uv init` 後照 1-3 的 `pyproject.toml` 設依賴和 pytest 設定（`markers = ["live: 需要連網"]`、`addopts = "-m 'not live'"`），`.gitignore` 放 `data/raw/`、`__pycache__/`、`.venv/`。`config.py` 放 Global Constraints 的所有常數和路徑（`RAW`、`RESULTS_JSON`、`MDE_JSON`、`PAPER`、`PDF = site/txo-expiry-pinning.pdf`、`PDF_TIMESTAMP`）。
- [ ] **Step 2：寫失敗的測試**（用 monkeypatch 換掉 `_download`，假回應放在測試裡）

```python
def test_twse_error_reply_is_not_cached(tmp_raw, fake_download):
    fake_download(b'{"stat":"很抱歉，沒有符合條件的資料!"}')
    with pytest.raises(RuntimeError):
        net.intraday("2025-11-12")
    assert not list(tmp_raw.glob("*"))

def test_intraday_keeps_only_window(tmp_raw, fake_download):
    # 回應有 09:00:00、12:54:55、12:55:00、13:00:00、13:30:00 五列
    assert [t for t, _ in net.intraday("2025-11-12")] == ["12:55:00", "13:00:00", "13:30:00"]

def test_intraday_parses_thousands(...):  # "28,025.03" -> 28025.03

def test_taifex_html_reply_is_not_cached(tmp_raw, fake_download):
    fake_download(b"<html>...</html>")
    with pytest.raises(RuntimeError):
        net.option_rows(year=2013)
    assert not list(tmp_raw.glob("*"))

def test_option_rows_keeps_txo_regular_session_only(...):
    # 假檔有 TXO 一般、TXO 盤後、TEO 一般各一列 → 只剩 TXO 一般

def test_fsp_table_parses_rows(...):
    # 用 2025-11 的一小段真實 HTML 當假回應 → 含 ("2025-11-12", "202511W2", 28058.0)

def test_fsp_table_empty_raises(...)
```

- [ ] **Step 3：跑測試，確認失敗。** `uv run python -m pytest tests/test_net.py -v` → FAIL（`net` 沒有這些函式）。
- [ ] **Step 4：實作 `net.py`。**
  - 選擇權：`https://www.taifex.com.tw/cht/3/optDataDown`，年度檔 `down_type=2&his_year=YYYY`（zip，cp950），月份 `down_type=1&commodity_id=TXO&queryStartDate=YYYY/MM/01&queryEndDate=YYYY/MM/DD`。用 `csv` 讀，不用 pandas（1-3 發現年度檔每列欄位比表頭多一欄）。快取 `data/raw/taifex_opt_<name>.bin`。
  - 結算價：POST `https://www.taifex.com.tw/cht/5/optIndxFSP`，表單 `commodityIds=2&_all=on&start_year&start_month&end_year&end_month`；用正則取 `YYYY/MM/DD`、契約代號、結算價三格。一次查一年，快取 `fsp_<year>.html`。
  - 盤中：`https://www.twse.com.tw/rwd/zh/TAIEX/MI_5MINS_INDEX?date=YYYYMMDD&response=json`，`stat == "OK"` 才接受；取第 0、1 欄。快取 `data/raw/intraday/<YYYYMMDD>.csv`。每次真的下載前 sleep 3 秒。
- [ ] **Step 5：跑測試，確認通過。** 同上 → PASS。
- [ ] **Step 6：連網測試** `tests/test_live.py`（`@pytest.mark.live`）：抓 2025-11-12 盤中（13:30:00 存在）、2025-11 結算價（含 `202511W2`）、2025-11-03 到 11-07 的 TXO 月份檔（第一欄是 `交易日期`）。`uv run python -m pytest -m live -v` → PASS。
- [ ] **Step 7：Commit。** `git add -- pyproject.toml uv.lock .python-version .gitignore study tests && git commit -m "Add downloads with cache and error checks"`

### Task 2：選擇權資料和最近到期契約

**Files:**
- Create: `study/options.py`
- Test: `tests/test_options.py`

**Interfaces:**
- Consumes: `net.option_rows`、`net.fsp_table` 的回傳格式。
- Produces:
  - `options.parse(rows: list[list[str]]) -> pd.DataFrame`：欄位 `date`（Timestamp）、`contract`（str，去空白）、`strike`（float）、`cp`（`"C"`/`"P"`）、`oi`（int，`-` 當 0）。
  - `options.expiries(fsp: list[tuple[str, str, float]]) -> pd.DataFrame`：欄位 `date`、`contract`、`fsp`。
  - `options.trading_days(oi: pd.DataFrame) -> pd.DatetimeIndex`：行情檔出現過的日期。
  - `options.nearest(day: pd.Timestamp, expiries: pd.DataFrame) -> tuple[pd.Timestamp, list[str]]`：最近到期日和那天到期的所有契約。
  - `options.prior_oi(day: pd.Timestamp, contracts: list[str], oi: pd.DataFrame, days: pd.DatetimeIndex) -> pd.DataFrame | None`：T−1 這些契約的 `strike`、`call_oi`、`put_oi`（同履約價跨契約相加）；T−1 沒有任何列時回 `None`。
  - `options.start_day(oi: pd.DataFrame, days: pd.DatetimeIndex) -> pd.Timestamp`：第一個 `W` 契約出現後的第一個交易日。

- [ ] **Step 1：寫失敗的測試**

```python
def test_nearest_on_expiry_day_is_that_contract():     # 星期三 → 當天到期的 W 契約
def test_nearest_day_before_expiry():                   # 星期二 → 隔天星期三
def test_friday_weekly_after_reform():                  # 2025-07-03（四）→ 2025-07-04 的 F 契約
def test_holiday_shifted_expiry():                      # 星期三休市、順延到星期四 → 星期四當天是結算日
def test_two_contracts_same_day_are_merged():           # 同日兩契約，同履約價的未平倉相加
def test_prior_oi_uses_previous_trading_day_only():     # 改掉 T 日以後的未平倉，結果不變
def test_prior_oi_none_when_contract_not_listed():
def test_parse_dash_oi_is_zero():
def test_start_day_after_first_weekly():
```

- [ ] **Step 2：跑測試，確認失敗。** `uv run python -m pytest tests/test_options.py -v` → FAIL。
- [ ] **Step 3：實作 `options.py`。** 契約代號一律 `strip()`；`cp` 由「買權/賣權」轉；`prior_oi` 先找 `days` 裡 T 的前一個交易日，再篩契約。
- [ ] **Step 4：跑測試，確認通過。** → PASS。
- [ ] **Step 5：Commit。** `git commit -m "Add option data parsing and nearest-expiry lookup" -- study/options.py tests/test_options.py`

### Task 3：每日量測

**Files:**
- Create: `study/measure.py`
- Test: `tests/test_measure.py`

**Interfaces:**
- Consumes: `options.prior_oi` 的 DataFrame；`net.intraday` 的列；T−1 收盤指數（取 T−1 盤中最後一筆，由 Task 4 的 run.py 提供）。
- Produces:
  - `measure.k_star(oi: pd.DataFrame, prev_close: float, kind: str = "total") -> float`，`kind` ∈ `"total"`、`"call"`、`"put"`、`"max_pain"`。
  - `measure.spacing(oi: pd.DataFrame, k: float) -> float`
  - `measure.concentration(oi: pd.DataFrame, k: float) -> float`：K 的（買＋賣）未平倉 ÷ 全部。
  - `measure.settlement_mean(ticks: list[tuple[str, float]]) -> float`：Global Constraints 的 S。
  - `measure.index_at_1300(ticks) -> float`
  - `measure.max_gap_seconds(ticks) -> int`：13:00:00–13:30:00 之內相鄰兩筆的最大間隔，含 13:00 前最後一筆到 13:00:00、最後一筆到 13:30:00 的距離。
  - `measure.day_row(day, is_expiry, oi, prev_close, ticks) -> dict`：一天一列，欄位 `date, expiry, weekday, k_star, g, d0, d1, m, pull, conc, total_oi, k_call, k_put, k_pain, m_call, m_put, m_pain, gap_flag, missing_oi`（不同 K\* 版本各自算 m，穩健性用）。
  - `measure.flag_low_oi(table: pd.DataFrame, share: float = 0.2) -> pd.Series`：`total_oi` < 同曆年中位數 × share。

- [ ] **Step 1：寫失敗的測試**

```python
def test_k_star_tie_nearest_to_prev_close_then_lower():
def test_max_pain_hand_example():          # 3 個履約價的小例子，手算答案寫在註解
def test_spacing_uses_neighbor_strikes():  # 履約價 100 間距但 K* 旁邊有 50 → 50
def test_settlement_mean_15s_and_5s():     # 手做 15 秒、5 秒兩組 ticks，平均 = 13:00:00..13:25:00 加最後一筆
def test_index_at_1300_falls_back_to_previous_tick():
def test_gap_over_300s_is_flagged():
def test_m_sign():                         # I=100, K*=110, S=105, g=5 → m=+1；S=95 → m=-1
def test_pull():                           # 同上 d0=2, d1=1 → pull=1
def test_low_oi_day_is_flagged():          # 同年中位數 1000，某天 150 → True；250 → False
def test_missing_oi_day_is_flagged():      # oi=None → missing_oi=True，其他數值為 NaN
```

- [ ] **Step 2：跑測試，確認失敗。** → FAIL。
- [ ] **Step 3：實作 `measure.py`。** 最大痛點 = 使 Σ call_oi·max(K−k,0) + Σ put_oi·max(k−K,0) 最小的履約價 K（k 跑遍所有履約價）；同分規則和 K\* 一樣。
- [ ] **Step 4：跑測試，確認通過。** → PASS。
- [ ] **Step 5：Commit。** `git commit -m "Add per-day pinning measures" -- study/measure.py tests/test_measure.py`

### Task 4：抓齊資料、建每日表、結算價核對

**Files:**
- Create: `run.py`
- Test: `tests/test_run.py`

**Interfaces:**
- Consumes: Task 1–3 全部。
- Produces:
  - `run.build_days() -> pd.DataFrame`：起點到 `DATA_END` 每個交易日一列（`measure.day_row` 的欄位，加 `low_oi`、`fsp`）。每次從快取重算，不另外存檔。
  - `run.check(days) -> None`：不通過就丟錯。

- [ ] **Step 1：寫失敗的測試**（用假的 `days` 表）

```python
def test_check_fails_when_settlement_mismatch_over_5pct():   # 6% 的結算日 |S−fsp| > 1 → raise
def test_check_fails_when_weekly_expiry_count_wrong():      # 某年只有 30 個結算日 → raise
def test_check_lists_post_reform_fridays_as_expiry():
```

- [ ] **Step 2：跑測試，確認失敗。** → FAIL。
- [ ] **Step 3：實作 `run.py fetch`。** 年度檔 2012–2025、2026-01 到 2026-12（12 月只到 `FETCH_END`）、結算價 2012–2026、起點到 `DATA_END` 每個交易日的盤中指數，外加起點前一天（給 T−1 收盤）。進度每 100 天印一次；中斷後重跑從快取續抓。
- [ ] **Step 4：實作 `build_days` 和 `check`。** 檢查：(1) ≥ 95% 結算日 |S − fsp| ≤ 1，超過的印出日期和差距；(2) 2013–2024 每年結算日數在 48–56 之間；2025-06-27 以後，沒有休市的完整週都要剛好 2 個結算日，不符的週超過 10% 就丟錯；(3) 每個結算價表的日期都在交易日裡；(4) 每個到期契約在行情檔最後出現的日期 = 結算價表日期。結算日的排除天數、平常日的排除天數各印一次。**不印、不算任何 m、pull、d₁ 的統計。**
- [ ] **Step 5：跑測試，確認通過。** → PASS。
- [ ] **Step 6：真的抓資料。** `uv run python run.py fetch`（背景執行，約 3–4 小時；中斷就重跑）。完成條件：印出「盤中 N/N 天」且 N 約 3,400。
- [ ] **Step 7：跑核對。** `uv run python run.py check` → 印「檢查通過」。如果 |S − fsp| ≤ 1 不到 95%：先只比較「13:00:00 算不算進去」「13:25:00 算不算進去」兩個寫法在結算日的符合率（這只碰 S 和官方結算價，不碰 m），挑符合率最高的、寫進 `config.py` 和 DESIGN.md 的「事後技術修正」一行，再重跑；還是不到 95% 就停下來問使用者。另外確認 2026-11-18 在結算價表裡。
- [ ] **Step 8：Commit。** `git commit -m "Add data build and settlement check" -- run.py tests/test_run.py study/config.py`

### Task 5：統計

**Files:**
- Create: `study/stats.py`
- Test: `tests/test_stats.py`

**Interfaces:**
- Consumes: `run.build_days()` 的表（測試裡用假表）。
- Produces（每個都回傳 dict：`effect, ci_low, ci_high, p1, p2, significant, n_expiry, n_other`，沒有的鍵給 `None`）：
  - `stats.main_test(df, col="m", control_weekdays=None) -> dict`：p1 = Welch，p2 = 年內置換；CI = 以週（ISO 年週）為單位的 bootstrap。
  - `stats.did(df, col="m") -> dict`：p1 = 群組修正 t，p2 = 假改制日。另外回傳 `thursday`（星期四對星期一、二的同一條迴歸）。
  - `stats.dose(df) -> dict`：結算日 m ~ d₀ + conc。
  - `stats.landing(df) -> dict`：d₁ ≤ 0.5 比例。
  - `stats.mde(df_other, power=0.8, alpha=0.05) -> float`：只用平常日。重抽和真實資料同數量的「假結算日」與「假平常日」，在假結算日的 m 加上固定量 δ，跑主要檢定（兩個 p 都 < 0.05 才算測到），δ 從 0 往上以 0.01 g 遞增，第一個測到率 ≥ 80% 的 δ 就是 MDE。每個 δ 模擬 500 次，置換次數在 MDE 模擬裡降到 1,000（寫進 config 的 `MDE_SIMS`、`MDE_PERM`）。
  - `stats.all_tests(df) -> list[dict]`：主要、三個次要和所有穩健性，每筆加 `role`（`main` / `secondary` / `robust`）和 `label`。

- [ ] **Step 1：寫失敗的測試**

```python
def test_main_test_size_near_5pct():        # 300 組無效果假資料 → 顯著比例在 1%–10%
def test_main_test_recovers_known_effect(): # 結算日 m 加 0.3，雜訊 sd 1，n 夠大 → 顯著
def test_permutation_stays_within_year():   # 打亂後每年結算日數不變
def test_bootstrap_resamples_whole_weeks():
def test_did_placebo_size_near_5pct():
def test_did_recovers_known_effect():
def test_did_placebo_dates_end_before_reform(): # 每個假窗口都在 2025-06-27 之前結束
def test_dose_sign():
def test_landing_counts_d1_le_half():
def test_all_tests_roles_and_labels():       # main 1 筆、secondary 3 筆、robust 照 Global Constraints 清單
def test_same_seed_same_numbers():
```

- [ ] **Step 2：跑測試，確認失敗。** → FAIL。
- [ ] **Step 3：實作 `stats.py`。** Welch 用 statsmodels 的 `ttest_ind(usevar="unequal")`（不加 scipy 依賴），兩比例用 `statsmodels.stats.proportion.proportions_ztest`，DiD 用 `statsmodels` OLS `cov_type="cluster"`。所有亂數從 `np.random.default_rng(SEED)` 來。
- [ ] **Step 4：跑測試，確認通過。** → PASS（模擬測試可能要一兩分鐘）。
- [ ] **Step 5：Commit。** `git commit -m "Add tests: main, DiD, dose, landing, MDE" -- study/stats.py tests/test_stats.py`

### Task 6：MDE，先於結果

**Files:**
- Modify: `run.py`（加 `mde`）
- Create: `results/mde.json`

- [ ] **Step 1：實作 `run.py mde`。** 只把平常日（`expiry == False`，主要樣本，排除規則都套用）傳給 `stats.mde`，寫 `{"mde_g": ..., "n_expiry_assumed": ..., "n_other": ...}`。程式裡不碰結算日的 m。
- [ ] **Step 2：跑。** `uv run python run.py mde` → 印 MDE（單位：g）。
- [ ] **Step 3：Commit（這就是凍結點）。** `git add -- run.py results/mde.json && git commit -m "Record MDE before looking at expiry days"`

### Task 7：結果、results.json、圖

**Files:**
- Create: `study/export.py`、`study/figures.py`
- Modify: `run.py`（預設流程）
- Test: `tests/test_export.py`、`tests/test_figures.py`

**Interfaces:**
- Produces: `results/results.json`（鍵：`meta`（期間、天數、排除天數）、`mde`、`tests`（`stats.all_tests` 的列表）、`by_year`、`example_day`（2026-11-18 的 13:00–13:30 ticks 和 K\*）、`distribution`（結算日、平常日 m 的直方圖）、`did_series`（星期五和星期一、二每月平均 m））；`site/data.js` = `window.DATA = <同一份 JSON>;`；`paper/fig1_example.svg`、`fig2_distribution.svg`、`fig3_did.svg`、`fig4_by_year.svg`。

- [ ] **Step 1：寫失敗的測試。** `test_results_json_has_all_keys`、`test_data_js_matches_results_json`、`test_svg_is_deterministic`（畫兩次位元組相同）、`test_clean_rounds_and_has_no_nan`（NaN 轉 `null`）。
- [ ] **Step 2：跑測試，確認失敗。** → FAIL。
- [ ] **Step 3：實作。** 結構照 1-3 的 `export.py`、`figures.py`；圖照 dataviz skill 的規範。
- [ ] **Step 4：跑測試，確認通過。** → PASS。
- [ ] **Step 5：第一次看結果。** `uv run python run.py`，把每個檢定的效果、CI、兩個 p、顯著與否印出來。把主要檢定結果、MDE、DiD 結果原樣回報使用者，不改任何規格。
- [ ] **Step 6：Commit。** `git add -- study results site/data.js paper/*.svg run.py tests && git commit -m "Add results"`

### Task 8：網站

**Files:**
- Create: `site/index.html`
- Test: `tests/test_site.py`

- [ ] **Step 1：起草一句話結論**，每個數字都能在圖或表裡找到；給使用者確認後才放上去。不顯著時寫成「沒有偵測到」並附 MDE；就算顯著，也只說「結算時段指數往 K\* 靠」，不說是誰拉的；主要檢定的結論寫「結算日（多數是星期三）」。
- [ ] **Step 2：寫測試** `tests/test_site.py`：頁面只讀 `data.js`、沒有外部資源（無 `http` 的 `src`/`href`，除了論文 PDF 的相對連結）、每張圖有文字摘要、有「不是投資建議」、有論文 PDF 連結。
- [ ] **Step 3：做頁面。** 版面照 DESIGN §8；先用 impeccable skill 決定視覺，圖照 dataviz；繁體中文、淺深色跟系統、手機好讀、雙擊檔案能開。
- [ ] **Step 4：跑測試、用瀏覽器實際打開看一次（淺色、深色、手機寬度）。** → PASS。
- [ ] **Step 5：Commit。** `git commit -m "Add site" -- site/index.html tests/test_site.py`

### Task 9：論文

**Files:**
- Create: `paper/main.typ`、`paper/refs.bib`
- Modify: `run.py`（`paper` 子指令）
- Test: `tests/test_paper.py`

- [ ] **Step 1：寫測試。** 論文編得出來；PDF 位元組在兩次編譯間相同；`main.typ` 裡沒有手打的結果數字（只出現從 `results.json` 讀的變數）。
- [ ] **Step 2：寫論文。** 英文，結構照 1-3 的 working paper：Introduction（交易員說法、台灣結算規則）、Institutional background（2008 起的 30 分鐘平均、2012 週選、2025-06-27 週五週選）、Data、Method（m 的定義和為什麼不用距離變化、星期三的限制）、Results、Robustness、Limitations。參考文獻每篇都要實際打開過，附 DOI 或 URL（例如 Ni, Pearson & Poteshman 2005 的 pinning 研究）。
- [ ] **Step 3：編譯。** `uv run python run.py paper` → `site/txo-expiry-pinning.pdf`。
- [ ] **Step 4：跑測試，確認通過。** → PASS。
- [ ] **Step 5：Commit。** `git commit -m "Add working paper" -- paper run.py tests/test_paper.py site/txo-expiry-pinning.pdf`

### Task 10：收尾

**Files:**
- Create: `README.md`
- Create: `.github/workflows/pages.yml`（照 1-3，先不 push）

- [ ] **Step 1：README。** 給外人看：問題、一句話結論、怎麼重跑（`uv run python run.py fetch`、`run.py`）、資料來源、授權（程式 MIT，照 3-4）。
- [ ] **Step 2：重現檢查。** 刪掉 `results/`、SVG、PDF 後重跑 `uv run python run.py`，`git status` 不能有差異。
- [ ] **Step 3：全部測試。** `uv run python -m pytest` 和 `uv run python -m pytest -m live` → PASS。
- [ ] **Step 4：獨立審查。** 派一個新的審查者看整個 repo 對照 DESIGN.md，修完再交給使用者。
- [ ] **Step 5：Commit。** 公開（建 GitHub repo、push、開 Pages）要先問使用者。
