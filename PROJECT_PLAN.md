# 出口商匯率避險模擬器 | Codex 開發規格

## 1. 專案目標與交付

名稱：訂單有賺，收款還會虧嗎？（FX Hedging Simulator）

研究問題：台灣出口商今日承接美元訂單、90 天後收款，在不超過 5% 歷史虧損占比的條件下，最低要先鎖住多少美元貨款？

交付：公開 Streamlit 網站、可重現的 GitHub 專案、資料來源及方法說明、模型測試、分期驗證（核心版完成後）、一頁 A4 PDF executive summary、三分鐘 Demo 流程。老師可無需登入直接開啟網站。

範圍：Python、pandas、NumPy、Plotly、Streamlit、pytest、Git/GitHub、Streamlit Community Cloud。不需外部資料庫或即時 API。Python 3.12 為優先選擇，若現有環境或雲端版本不合則選雙方支援的版本並記錄；依賴版本以實際安裝、測試成功後的版本為準。

預設案例：貨款 USD 100,000；成本 TWD 3,100,000；接單即期 32.00 TWD/USD；假設鎖匯報價 31.60 TWD/USD；可接受歷史虧損占比 5%；初始避險比例 0%；90 日固定。接單估算利潤 100,000 TWD；損益兩平匯率 31.00。

## 2. 預期目錄結構（按階段建立）

```text
fx-hedge-simulator/
  AGENTS.md                  # Codex 持續遵循的開發規則
  PROJECT_PLAN.md            # 本規格
  README.md                  # 安裝、啟動、資料、方法及部署
  .gitignore
  requirements.txt           # 網站執行所需的已測試版本
  requirements-dev.txt       # pytest 與資料下載/解析所需套件等
  app.py                     # Streamlit 入口
  src/
    __init__.py
    data.py                  # 讀取與驗證乾淨資料、生成情境
    model.py                 # 損益、風險指標、比例求解
    charts.py                # Plotly 主圖
  scripts/
    prepare_data.py          # 官方資料取得/清理，可離線重跑清理
    analyze.py               # 可重現輸出預設案例與分期結果
  data/
    raw/                     # 原始資料（依來源利用條件處理）
    processed/fx_daily.csv   # 網站執行時唯一必要的資料檔
    sources.csv              # 來源、日期、年度、檔名等
  tests/
    test_data.py
    test_model.py
    test_app.py              # 可行時使用 Streamlit AppTest
  docs/
    DEV_LOG.md
    DATA_QUALITY.md
    results.json             # 由實際模型產生，不手填
    DEMO.md
    executive_summary.pdf    # 最後才產生
```

上述是建議結構，避免為了空目錄或未來功能創建不必要的檔案。所有路徑以專案根目錄為基準，Python 讀檔宜用 pathlib 與檔案位置，不依賴個人絕對路徑。

## 3. 階段 0：開發環境與最小網站

任務：確認作業系統、目前工作目錄、Python 版本、Git 版本、是否已有 repo，建立虛擬環境、依賴檔、gitignore、README 基本操作、DEV_LOG；做出最簡單的 Streamlit 測試頁。若已有專案先檢查，不重建覆蓋。若尚未初始化 Git 可執行 git init，不替使用者設定全域身份。

macOS/Linux 參考指令（由 Codex 依環境選擇執行）：

```bash
python3 --version
git --version
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install streamlit pandas numpy plotly pytest requests lxml
.venv/bin/python -m streamlit hello
.venv/bin/python -m streamlit run app.py
```

Windows PowerShell：

```powershell
py -3.12 --version
git --version
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install streamlit pandas numpy plotly pytest requests lxml
.\.venv\Scripts\python.exe -m streamlit run app.py
```

若 3.12 不存在，先確認已安裝 Python 與雲端支援版本。不要盲目重複安裝。以上使用虛擬環境的 Python 絕對或相對路徑，無需啟用 shell。後續文件的 `python` 表示此虛擬環境的 Python。

開發依賴與部署依賴分開，將實際測試版本固定；部署用 requirements.txt 至少含 streamlit、pandas、numpy、plotly，只有網站執行需要的套件才列入。用 `python -m pip check` 驗證。README 記錄 `python -m pip install -r requirements-dev.txt`（dev 檔引用 `-r requirements.txt`）。gitignore 排除 .venv、__pycache__、.pytest_cache、.env、secrets、OS 暫存等。

驗收：本機 Streamlit 啟動並由瀏覽器開啟 http://localhost:8501（若使用其他 port，以終端顯示為準）；可見專案標題；使用 Ctrl+C 正常停止。若環境無法顯示瀏覽器，只能報告伺服器/測試結果並讓使用者實際確認。

## 4. 階段 1：取得資料、清理及情境生成

官方來源：
- 歷史資料：https://www.cbc.gov.tw/tw/sp-nd-list-862-1-1-20.html
- 日資料清單：https://www.cbc.gov.tw/tw/np-2151-1.html
- 2016 年：https://www.cbc.gov.tw/tw/cp-2151-58589-27292-1.html
- 2025 年：https://www.cbc.gov.tw/tw/cp-2151-188471-bc29b-1.html
- 下載說明：https://www.cbc.gov.tw/tw/cp-2139-100102-5d889-1.html

逐年核實 2016–2025 的官方連結、涵蓋日期和內容格式。優先使用官方下載檔；若只有官方 HTML 表格，依 Date / NTD/USD 欄位辨識，使用 requests + pandas.read_html 等可重現方式，控制請求頻率、timeout、錯誤處理。不能假設每年欄位格式或附件相同。遇到網路限制請使用者下載至 data/raw，提供清楚的年度和檔案清單，不以第三方資料冒充央行。

記錄原始檔名、年度、實際來源網址、下載日期、列數，宜附 SHA-256；先確認資料再利用/公開發佈條件。若未能確認可公開再利用，停止公開資料的操作並列為部署阻礙，不私自改用其他資料。原始檔保留但無須全部公開提交。

乾淨 CSV 格式：`date,rate_twd_per_usd`。ISO 日期 YYYY-MM-DD、數值有限且 > 0，按日期升序，日期唯一。完全相同重複列可去重並記錄；同日不同匯率、無法解析、缺漏年度、超長日期間隔等需追查，不可靜默丟棄。不要自行補假日、插值或硬刪週六。輸出 DATA_QUALITY.md 列出各年度首末日、筆數、問題及處理、實際覆蓋期與來源。

情境生成建議介面：

```python
load_daily_rates(path) -> pd.DataFrame
build_scenarios(rates, horizon_days=90, period_start=None, period_end=None) -> pd.DataFrame
```

每個報價日期為起點，target_date = start_date + 90 個日曆天，從排序後報價中找最早 >= target_date 的 end_date（可用 merge_asof direction='forward' 或 searchsorted）。若到期無有效報價則排除。對期間分析先限制資料日期，或再檢查起訖日均在期間內。保留 start_date, target_date, end_date, start_rate, end_rate, fx_return = end_rate/start_rate - 1。報價日可能含週六。空樣本需明確報錯或提示。

執行示例：`python scripts/prepare_data.py`（實際 CLI 介面由 Codex 實作並寫入 README；支援使用現有原始檔重跑）、`python -m pytest tests/test_data.py -q`。

驗收：逐年完整性報告；至少抽查首筆、尾端被排除、跨年、目標日無報價、若目標日有報價則直接配對，以及分期邊界。合成資料測試固定 90 日而非 90 筆、下一個報價日、尾端排除及資料異常。確認真實清理檔已存在，報告實際列數與情境筆數，不預設數字。

## 5. 階段 2：財金模型及自動測試

核心函式建議：

```python
simulate_receipt_rates(spot, fx_returns)
calculate_profit(usd_amount, twd_cost, forward_rate, hedge_ratio, receipt_rates)
calculate_metrics(profits)
sweep_hedge_ratios(usd_amount, twd_cost, forward_rate, receipt_rates)
find_minimum_hedge(sweep, loss_limit)
```

比例統一用 0–1，小數百分比僅在 UI 轉換；避險掃描用 0..100 整數 / 100。報價與貨款須有限且 >0，成本有限且 >=0，比例及風險門檻介於 0 和 1。損益值不先行四捨五入；為避免二進位浮點誤差造成數學零被判虧損，僅使用明確且有測試的微小絕對容差（例如 TWD 1e-7；如調整需記錄）。使用原始虧損計數 / N 判斷達標，不比較顯示後的百分比。

S_i = 接單即期 × (1 + 歷史變動率)。P_i(h) = USD × [h×F + (1-h)×S_i] − TWD成本。loss_share = count(P_i<0)/N。worst5_mean = 最小 max(1, ceil(0.05*N)) 筆損益平均，保留正負號。逐一計算 101 比例的 loss_share、worst5_mean，最小達標比例可能為 0 或 100，無解用 None，不回傳 100 假裝有解。即使 100% 不達標，也要掃描全部比例。可額外輸出鎖匯美元金額 USD×h 與損益兩平匯率 cost/USD。

最低必要單元測試：
- 手算 S=30.50，0%=-50,000、50%=5,000、100%=60,000 TWD；接單估算利潤=100,000。
- S=31.00 且 0% 打平，虧損占比為 0%；F=31.00 且 100% 全部打平。
- 0% 不受 F 影響，100% 不受 S_i 影響。
- S=[30,32]、F=32、成本/貨款=31、門檻 0%，最低比例為 50%。
- S=[32,33]、F=30、門檻 0%，最低為 0%，即使高比例變差；驗證非固定下降假設。
- S=[30,30.5]、F=30.8、門檻 5%，全部無解。
- S=[30,32]、F=31、門檻 0%，只有 100% 達標；門檻恰好 50% 時 0% 達標。
- P=[-20,-10,0,10,20]，worst5_mean=-20、loss_share=40%；21 筆情境最差 5% 取兩筆。
- 空陣列、NaN/inf、無效輸入及 101 比例完整性。

執行 `python -m pytest -q`，必須回報實際結果。純模型不 import streamlit；不使用硬編碼真實樣本結果。完成後用 `scripts/analyze.py` 生成預設案例實際結果（資料未完成不得填寫），記錄全樣本的日期、N、0/50/100% 指標與最低比例。

## 6. 階段 3：Streamlit 核心網站及公開部署

### 3A：本機網站

繁體中文、單頁、桌面/手機基本可讀。使用 Streamlit widgets，不需自製前端。app.py 設定頁面標題與版面；左側欄（或窄螢幕自然堆疊）為貨款、成本、即期、假設鎖匯報價、門檻及避險滑桿 0–100。預設 0%。「載入預設案例」重置全部設定；「套用最低達標比例」只有可行時才可操作。使用 callback 或 widget 建立前更新 session_state，避免 widget 已建立後直接修改其 key。

主區域顯示接單估算利潤、損益兩平匯率、目前鎖匯美元金額；三張主卡：目前歷史虧損占比、目前最差 5% 平均損益、最低達標避險比例（及金額），與 0% 基準比較。達標判斷對應原始數值；無解文字「在目前訂單條件與報價下，無可行比例」。

Plotly 主圖：x=0–100% 避險比例，y=歷史虧損占比；101 點，門檻水平虛線，目前選擇的標記，最低達標標記（無解不畫），hover 顯示比例、虧損占比、最差 5% 平均損益。線段僅連接已計算點，不宣稱連續比例求解。百分比格式一致；視圖能呈現上升、下降、水平等各種情形。

「打開一筆歷史情境」使用真實情境選單，預設選擇歷史匯率跌幅最大的一筆（確定性排序，並標示選擇規則）；顯示起訖日、理論到期日、實際匯率與變動、模擬收款匯率、避險前後損益。可從真實資料另選 demo 例子，不可將 30.50 手算示例冒充真實資料。

「資料來源與方法」顯示實際樣本日期/筆數、到期日規則、公式、最差 5% 取整、重疊視窗、假設報價及限制（手續費、授信、提前/延後收款、固定成本、歷史不代表未來）。所有 widget 變更同步更新卡片、圖、情境、達標狀態。快取乾淨資料與歷史情境；不要在每次 rerun 時連線下載。檔案缺少/資料無效需顯示友善錯誤而不是假結果。

本機命令：`python -m streamlit run app.py`、`python -m pytest -q`。能使用 AppTest 時測試頁面無 exception、重設、數值變更、無解提示；Plotly 互動與排版用人工瀏覽器確認。驗收：逐一操作預設、50%、100%、鎖匯報價變差、無解、門檻改變、重設；核對模型輸出，確認行動裝置可用。

### 3B：GitHub 與 Streamlit Community Cloud

先 `git status`、`git diff`、`git diff --cached` 檢查改動、測試、授權及是否誤含私人資訊。GitHub 帳號/公開 repo 由使用者確認建立；如果已有 Git repo，不重新初始化、不盲目改 remote。新 repo 且使用者同意後，參考：

```bash
git add AGENTS.md PROJECT_PLAN.md README.md .gitignore requirements.txt requirements-dev.txt app.py src scripts tests docs data/processed data/sources.csv
git diff --cached --stat
git commit -m "Build tested FX hedging simulator MVP"
git branch -M main
git remote add origin https://github.com/<YOUR_USERNAME>/fx-hedge-simulator.git
git push -u origin main
```

依實際檔案存在與資料發布條件調整 git add 清單。遠端已設定時不要重複 add。先由使用者授權 GitHub 帳號（必要時使用 GitHub Desktop/CLI 登入），不要求把密碼或 token 貼到聊天。

使用者在 https://share.streamlit.io 登入，連接 GitHub，Create app，選 repo、main branch、app.py，Advanced settings 選與本機一致且受支援的 Python 版本，選可用 subdomain，Deploy。確認分享設定為公開。官方：https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy 及 https://docs.streamlit.io/deploy/streamlit-community-cloud/share-your-app 。

驗收：檢查雲端 build logs、依賴、路徑（Linux 大小寫）、GitHub 有乾淨資料檔；以無痕未登入視窗開啟真實 URL，操作預設及無解、確認可互動且數值同本機。將實測網址寫入 README。無權限或部署未完成就如實記錄，絕不編造 URL 或聲稱已上線。之後每次更新測試通過再 commit，經同意後 push，確認雲端更新。

## 7. 階段 4：分期驗證及展示案例

訓練段 2016-01-01 至 2022-12-31，驗證段 2023-01-01 至 2025-12-31。兩段均限制起訖日，排除跨界視窗。以同一訂單、同一假設報價與門檻，在前段掃描得到 h_train；固定 h_train 在後段計算 loss_share、worst5_mean，不能重新選比例後冒稱驗證。前段無解時後段標示無可驗證比例，不任意選 100%。

頁面進階區顯示前期/後期實際 N、前期最低比例、前期達標情況與後期風險；與全樣本主圖最低比例分開。明確稱為分期歷史情境檢查（不是當時實際訂單或前瞻交易績效）。重疊視窗非獨立，不做不具根據的機率推論。

新增 `scripts/analyze.py` 或完善現有檔，產生實際資料的 results.json，並挑出一筆真實下跌情境及會造成無解的報價/訂單組合，寫入 DEMO.md。所有結果由程式計算，同步到網站及摘要。重新測試、部署並核對。若時間不足保留 MVP，先不加熱圖；熱圖僅在核心及分期均驗收後考慮，且不更動主圖或定義。

## 8. 階段 5：交付摘要與 Demo

README：專案動機、公開網址、環境與指令、資料來源及再利用說明、模型與限制、範例、測試、部署方式、第三方程式或資料授權/引用（若有）。

一頁 A4 PDF executive summary：上段研究問題、預設訂單、可點擊公開網址；中段唯一主圖（真實資料，標記基準、門檻、最低達標點）；下段資料來源、樣本期/情境筆數、方法、實際全樣本結果與分期檢查、限制。若分期未完成，如實省略或標示未完成。摘要與網站必須使用同一版模型/數據。摘要語言若教師另有指定則遵從，否則先用繁體中文、保留英文標題與術語，交付前確認課程要求。可用可重現的 Python 匯出或其他實際可用方式，確認中文字型、單頁 A4、連結、圖表清晰、不溢出。未確認公開 URL 或實際結果前不當作正式繳交版。

三分鐘 Demo：0:00–0:25 問題及訂單；0:25–0:55 0% 與真實情境；0:55–1:45 50% 與最低達標比例；1:45–2:30 改報價展示無解及分期結果（如有）；2:30–3:00 業務決策及限制。以真實結果撰稿；實際投影彩排，備妥截圖並提前喚醒可能休眠的雲端 App。

最終驗收：新環境依 README 安裝、pytest 通過、本機/公開 URL 一致、無痕免登入、圖表和 PDF 數字一致、無敏感資訊、引用完整、可在 3 分鐘內講完。更新 DEV_LOG 與交付清單，區分實際完成、未完成與必須由使用者完成的事項。
