# 開發紀錄

## 2026-12-16｜階段 0：開發環境與最小網站

### 環境與變更

- 在既有專案根目錄讀完 `AGENTS.md`、`PROJECT_PLAN.md`。開始時只有這兩份文件與 `.DS_Store`，兩份規格文件皆保留原樣。
- 本機為 macOS 26.5.1（25F80）、Apple Silicon（arm64）、zsh。Git 為 2.39.5（Apple Git-154）。
- `python3` 指向 Python 3.13.2。`python3.12 --version` 回報找不到指令，`uv python list --only-installed` 也未列出 3.12。本階段採用現有的 Python 3.13.2。日後部署規劃可選擇 Community Cloud 的 Python 3.13，雲端環境留待部署階段實測。[Streamlit Python 版本設定](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)
- 新增 `app.py`、`README.md`、`.gitignore`、`requirements.txt`、`requirements-dev.txt`、`docs/DEV_LOG.md`。在本機建立 `.venv/` 與 `.git/`，Git 初始分支為 `main`。

### 實際執行的主要指令

| 指令 | 作用與結果 |
|---|---|
| `pwd`、`rg --files`、`ls -la`、`cat AGENTS.md`、`cat PROJECT_PLAN.md` | 確認專案位置、盤點檔案與讀取規格。 |
| `sw_vers`、`uname -m`、`command -v python3 python3.12 git uv`、`python3 --version`、`python3.12 --version`、`uv python list --only-installed`、`git --version` | 查作業系統、CPU 架構、安裝路徑和版本。 |
| `git status --short --branch`、`git init -b main` | 初次狀態檢查顯示沒有版本庫，因此在專案目錄建立本機 Git。 |
| `python3.13 -m venv .venv` | 用現有 Python 建立隔離的專案環境。 |
| `.venv/bin/python -m pip install --upgrade pip` | 將虛擬環境內的 pip 由 24.3.1 升級到 26.3.1。 |
| `.venv/bin/python -m pip install streamlit pandas numpy plotly pytest requests lxml` | 安裝七個直接依賴。將實際版本固定到兩份依賴檔。 |
| `.venv/bin/python -m pip install -r requirements-dev.txt -q`、`.venv/bin/python -m pip check` | 固定版本安裝指令執行成功，依賴檢查回傳 `No broken requirements found.`。接著以 `python -c` 匯入全部七個套件，均成功。 |
| `.venv/bin/python -m streamlit run app.py --server.address localhost --server.port 8501 --server.headless true --browser.gatherUsageStats false` | 在本機 8501 連接埠啟動網站。用瀏覽器開啟後，讀到頁面標題「訂單有賺，收款還會虧嗎？」和副標「出口商匯率避險模擬器」。 |
| `curl --fail --silent --show-error http://localhost:8501/_stcore/health` | 對本機服務發出 HTTP 健康檢查，回傳 `ok`。 |
| `Ctrl+C`、`lsof -nP -iTCP:8501 -sTCP:LISTEN` | Streamlit 顯示 `Stopping...` 並以代碼 0 結束。其後確認 8501 無監聽程序。 |
| `git status --short --branch --untracked-files=all`、`git check-ignore`、`git remote` | 檢查檔案與忽略規則。`.venv`、快取、`.DS_Store`、`.env`、Streamlit secrets 路徑符合忽略規則。版本庫尚無提交與遠端。 |

停止後首次檢查連接埠的 zsh 指令因使用唯讀變數 `status` 而中止。將變數改名為 `listener_check_code` 後重跑，確認 8501 無監聽程序。Streamlit 另顯示可選用 Watchdog 改善檔案監看效能，網站已通過本階段驗收，現有環境即可啟動。

### 驗收與下一步

- 本機環境、依賴、瀏覽器顯示與正常停止均已驗證。無需另外安裝軟體、登入或授權。
- 從專案根目錄執行 `.venv/bin/python -m streamlit run app.py --server.address localhost`，在瀏覽器開啟 [http://localhost:8501](http://localhost:8501)。測試用的伺服器已停止。
- 階段 0 無待解的阻礙。等使用者確認後，再開始階段 1 的官方匯率資料取得、清理及情境生成。

## 2026-12-17｜階段 1：取得資料、清理及情境生成

### 來源與變更

- 重讀兩份規格與階段 0 紀錄。沿用 Python 3.13.2 與既有開發套件。
- 從政府資料開放平臺第 7232 號資料集確認央行日資料 CSV 和政府資料開放授權條款第 1 版。原始報價由台北外匯經紀股份有限公司提供。用央行十個年度頁面逐筆比對 CSV 內的 2016–2025 日期與匯率。[政府資料集](https://data.gov.tw/dataset/7232) · [授權條款](https://data.gov.tw/license)
- 新增 `scripts/prepare_data.py`、`src/__init__.py`、`src/data.py`、`tests/test_data.py`、`data/processed/fx_daily.csv`、`data/sources.csv` 與 `docs/DATA_QUALITY.md`。更新 README 的使用與來源說明，並將 `data/raw/` 納入 Git 忽略規則以保留本機原檔。
- 11 份原始檔包含 1 份 CSV 與 10 份網頁表格。清理結果以實際報價日保存。情境由程式依需要產生，網站可直接使用同一份清理 CSV。

### 指令與實測

| 指令 | 作用與結果 |
|---|---|
| `cat AGENTS.md PROJECT_PLAN.md docs/DEV_LOG.md`、`git status --short --branch`、`.venv/bin/python --version` | 核對規格、階段紀錄與本機環境。 |
| `.venv/bin/python -m scripts.prepare_data` | 下載央行檔案，清理欄位、逐年核對、建立報告。官方 CSV 4,710 列，期間外 2,235 列，無相同重複列或匯率衝突。 |
| `.venv/bin/python -W error -m scripts.prepare_data --offline`、`shasum -a 256` | 從本機原檔重建。清理 CSV、來源清單與品質報告重建前後的 SHA-256 全數相同。 |
| `.venv/bin/python -m pytest tests/test_data.py -q -W error` | 最終 17 項測試全數通過（0.45 秒）。涵蓋資料異常、保留週六、到期同日與順延、尾端排除、兩段分期邊界，以及以獨立日期搜尋逐筆核對 2,415 個情境。 |
| `.venv/bin/python -m pip check`、`git check-ignore data/raw/FTDOpenData015.csv` | 依賴檢查通過，確認原始檔符合忽略規則。 |
| `.venv/bin/python -` 執行來源雜湊及月份覆蓋檢查 | 11 份本機原始檔的 SHA-256 均和來源清單一致，樣本內 120 個月份均有報價。 |

首次下載及清理碰到 pandas 的舊星期屬性警告，已改用 `day_of_week`。第一次測試為 16 通過、1 失敗。無效日期已被拒絕，但 pandas 原有訊息未列出該日期。加上明確的日期驗證訊息後，重跑測試並將警告視為錯誤，全部通過。

### 驗收與下一步

- 乾淨日匯率共 2,475 筆，區間 2016-01-04 至 2025-12-31。90 天有效情境 2,415 筆，尾端排除 60 筆。跨年、缺報價順延、最長間隔與分期邊界詳見 [DATA_QUALITY.md](DATA_QUALITY.md)。
- 階段 1 無待解阻礙。等使用者明確指示後，再進入階段 2 財金模型與自動測試。

## 2026-12-17｜階段 2：財金模型及自動測試

### 實作與驗收

- 重讀專案規格及階段 1 紀錄。新增 `src/model.py`、`tests/test_model.py`、`scripts/analyze.py` 與由腳本產生的 `docs/results.json`，並更新 README 的操作和方法說明。
- 獨立模型以 NumPy 計算各情境的收款匯率及台幣損益，輸出虧損筆數、虧損占比與最差 5% 平均損益。掃描全部 101 個整數百分點，依原始虧損筆數除以情境數判斷達標，無解時回傳 `None`。
- 採用規格建議的絕對容差 NT$0.0000001，只在虧損判定時視為打平。個別情境與最差 5% 平均損益皆保留未取整的損益。
- `.venv/bin/python -m pytest -q` 與加上 `-W error` 的測試均為 58 通過（含 41 項模型測試，分別耗時 0.61 與 1.18 秒）。涵蓋手算、打平、避險兩端、邊界門檻、無解、全部比例、報價過差時提高避險可能變差、最差 5% 取整及異常輸入。
- `.venv/bin/python -m scripts.analyze` 從清理後的央行日資料產生全樣本分析。連續執行兩次並以 `shasum -a 256` 比對，JSON 檔逐位元一致。
- 另用 Python `decimal.Decimal` 獨立計算 101 個比例的 2,415 筆損益。所有虧損筆數及最差 5% 筆數均一致，平均損益相差皆小於 NT$0.00000001。`.venv/bin/python -m pip check` 通過。

### 預設案例實測

貨款 USD 100,000，固定成本 NT$3,100,000，接單匯率 32.00，假設鎖匯報價 31.60，兩者單位為 TWD/USD。接單估算利潤 NT$100,000，損益兩平匯率 31.00。央行資料涵蓋 2016-01-04 至 2025-12-31，最後一筆情境起點為 2025-10-02。用全部 2,415 筆有效 90 天情境計算，最差 5% 取 121 筆。下表百分比與金額僅在呈現時取整。

| 避險比例 | 虧損筆數 | 歷史虧損占比 | 最差 5% 平均損益（TWD） |
|---:|---:|---:|---:|
| 0% | 209 | 8.65% | −132,489 |
| 33% | 123 | 5.09% | −68,967 |
| 34% | 119 | 4.93% | −67,043 |
| 50% | 88 | 3.64% | −36,244 |
| 100% | 0 | 0.00% | +60,000 |

最低達標比例為 34%，對應鎖匯 USD 34,000。模型中的假設鎖匯報價高於 31.00 的損益兩平點，因而在這組條件下減少不利匯率造成的虧損。34% 達到虧損占比門檻，最差一批情境的平均損益仍為負值。結果使用假設的鎖匯報價與歷史即期變動。

階段 2 無待解阻礙。等使用者明確指示，再進入階段 3 的核心網站。

## 2026-12-17｜階段 3A：本機互動網站

### 變更

- 改寫 `app.py`，加入可重設的訂單與避險側欄、目前與 0% 基準的風險卡、達標或無解提示、歷史情境選單與資料來源及方法。有效的最低比例可一鍵套用。網站讀取階段 1 的乾淨 CSV，快取資料與情境並使用階段 2 模型計算。
- 新增 `src/charts.py`，以 Plotly 畫出 101 個整數百分點、門檻虛線、目前選擇及可行時的最低達標標記。新增 `src/settings.py`，讓 `app.py` 與 `scripts/analyze.py` 共用資料期間與預設值。
- 新增 `tests/test_app.py` 的 6 個驗收測試，更新 README 的本機操作說明。

### 指令與自動測試

| 指令 | 作用與結果 |
|---|---|
| `git status --short --branch`、`lsof -nP -iTCP:8501 -sTCP:LISTEN` | 確認專案狀態，發現 8501 已有服務。本階段另用 8502 啟動驗收。 |
| `.venv/bin/python -m pytest -q -W error`、`.venv/bin/python -m pytest -q` | 兩種模式均 64 項通過。6 項 Streamlit AppTest 涵蓋輸入、圖表點數與標記、預設、套用、重設、無解和資料缺失或無效。最終耗時分別是 1.79 秒與 1.66 秒。 |
| `.venv/bin/python -m scripts.analyze` | 重新確認共用設定後的分析輸出。初次位元比對發現預設貨款與成本從 JSON 整數被寫成浮點數。保留共用設定的整數格式，僅在 Streamlit 欄位轉為浮點數，恢復原格式與結果。 |
| `.venv/bin/python -m pip check` | 無相依套件衝突。 |
| `.venv/bin/python -m streamlit run app.py --server.address localhost --server.port 8502 --server.headless true --browser.gatherUsageStats false` | 成功啟動本機網站，完成桌面與窄螢幕驗收。驗收後按 Ctrl+C，伺服器正常回傳代碼 0。 |
| `curl --fail --silent --show-error http://localhost:8502/_stcore/health` | 本機健康檢查回傳 `ok`。 |

### 瀏覽器實測

- 預設 0% 時歷史虧損占比 8.65%，最低達標比例 34%。滑桿改為 50% 時顯示 3.64%、−NT$36,244。100% 時顯示 0.00%、NT$60,000。套用最低比例後顯示 34%、4.93%，圖上提示同時顯示避險比例、虧損占比與最差 5% 平均損益。
- 鎖匯報價從 31.60 降至 31.20 時，最低達標比例升至 61%。降至 30.80 時顯示無解，套用按鈕停用。門檻提高至 10% 後，最低達標比例改為 0%。第一次等待達標提示時，當前比例仍為 34%，因此查找超時。核對畫面後套用新的 0% 比例，確認顯示達標。重設恢復預設報價、門檻與滑桿。
- 390 × 844 瀏覽器視窗中，指標卡換行，側欄可展開並套用比例，圖表與圖例可完整查看。測試歷史情境從 2025-04-07 切換到 2025-04-08 起算，確認日期與數值更新。方法區顯示 2,415 筆情境與最差 5% 採用的 121 筆。最後已還原測試視窗尺寸。

階段 3A 無待解阻礙。等使用者確認後，再開始階段 3B 公開部署。

## 2026-12-17｜階段 3B：部署前檢查與帳號授權

- 使用者已同意公開部署。核對專案規格與 Git 狀態，本機分支為 `main`，尚無提交與遠端。提交者將在登入後以授權的 GitHub 帳號設定本機 Git 身分。
- 以 `git add` 明確選取 22 個專案檔案，執行 `git diff --cached --stat`、`git ls-files` 及 `git diff --cached --check`。第一次格式檢查發現 `.gitignore` 有尾端空白行，修正後重跑通過。檢查候選檔案沒有本機絕對路徑、個人電郵、常見 GitHub 權杖或私鑰格式。候選檔包含已標明來源與授權的官方 CSV，共 2,475 筆日匯率，原始下載檔及虛擬環境均由 Git 忽略。
- `.venv/bin/python -m pytest -q -W error` 初次部署檢查 64 項通過（1.83 秒），`.venv/bin/python -m pip check` 通過。
- 系統原先找不到 `gh`。從 GitHub CLI 官方版本 2.108.0 下載 Apple Silicon 執行檔並核對 SHA-256，僅放在本機 `.venv/bin/gh`。`.venv/bin/gh auth status --hostname github.com` 顯示目前尚未登入。
- README 已補上雲端設定與預設及無解案例的驗收值。下一步需要使用者透過 `.venv/bin/gh auth login --hostname github.com --git-protocol https --web` 完成 GitHub 登入與授權，並在 Streamlit Community Cloud 登入及連結 GitHub。等待授權期間，提交、推送、雲端部署及無痕驗收均待執行。

### GitHub 推送與 Cloud 登入

- 授權後以 `.venv/bin/gh auth status --hostname github.com` 確認登入，並用 `.venv/bin/gh api user` 核對推送帳號。Git 身分只設定於此版本庫，提交信箱使用 GitHub 提供的 noreply 地址。
- 重新執行 `.venv/bin/python -m pytest -q -W error`，64 項通過（2.14 秒）。`.venv/bin/python -m pip check` 通過。
- 以 `git commit` 建立首筆提交 `64c81f1`。使用 `gh repo create` 建立公開版本庫，接上 `origin` 並用 `git push -u origin main` 推送成功。macOS 的 Git 版本提示無法替短期權杖設置不可快取標記，本次推送的指令只使用 GitHub CLI 提供憑證。
- 以 `git ls-remote` 確認遠端 `main` 指向首筆提交。以未帶登入資訊的 HTTP 請求讀取 GitHub 的 `app.py`、`requirements.txt` 及 `data/processed/fx_daily.csv`，三份檔案均與本機版本逐位元相同。
- 另以 `git clone --depth 1` 取得公開版到暫存目錄，用既有 Python 環境執行 `pytest -q -W error`，64 項全數通過（2.14 秒）。本機 AppTest 也再次核對 0%、34%、50%、100% 與無解案例，供無痕測試對照。
- Chrome 進入 Streamlit 登入時，GitHub 先顯示「Authorize Streamlit Community Cloud」，要求唯讀電子郵件地址權限。第一道登入授權已通過。瀏覽器隨後顯示第二道「Authorize Streamlit」，要求公開儲存庫存取、管理 webhook 與服務、管理 Codespaces，以及組織、團隊與電子郵件地址的唯讀權限。第二道畫面留給帳號持有人確認。Cloud 部署與無痕驗收待進入已登入的工作區後執行。

### Cloud 公開部署與無痕驗收

- 使用者完成第二道 GitHub 授權後，在 Streamlit 工作區使用 GitHub 專案 `meiqizhang502-ai/fx-hedge-simulator` 的 `main` 分支與 `app.py` 建立服務。Cloud 分配的實際網址為 [公開模擬器](https://acthkbatupbw29zben3nvt.streamlit.app/)，管理者的分享設定顯示「Make this app public」已勾選。
- Cloud 的 Python 下拉選單無法透過原生瀏覽器控制成功改為 3.13。為保有同版本的本機驗證，用 `uv venv --python /opt/miniconda3/bin/python3.14 .venv/cloud-python314` 建立本機 Python 3.14.7 虛擬環境，再以 `uv pip install --python .venv/cloud-python314/bin/python -r requirements-dev.txt` 安裝相同的固定依賴。既有 Python 3.13.2 環境仍可執行專案。
- `.venv/cloud-python314/bin/python -m pytest -q -W error` 全部 64 項測試通過（11.30 秒）。同版本的本機分析重算確認 0%、34%、50%、100% 的風險數值與先前結果相同。
- 採用已驗證的 Python 3.14 部署。Cloud 建置日誌確認成功複製 GitHub 版本庫，實際執行 Python 3.14.11，並安裝 Streamlit 1.68.0、pandas 3.1.2、NumPy 2.5.5、Plotly 7.2.0。
- 在全新 Chrome 無痕視窗直接開啟公開網址，未登入即顯示網站及圖表。預設 0% 時，歷史虧損占比 8.65%、最差 5% 平均損益 −NT$132,489、最低達標比例 34%。套用 34% 後，鎖匯金額 US$34,000、虧損占比 4.93%、最差 5% 平均損益 −NT$67,043，和本機一致。
- 在 5% 門檻下將假設鎖匯報價調為 30.80，公開版顯示「在目前訂單條件與報價下，無可行比例」，並停用「套用最低達標比例」。按「載入預設案例」後恢復 31.60 報價、0% 避險與 8.65% 虧損占比。上述操作和本機 AppTest 結果一致。
- 將公開網址及驗收結果寫入 README，並同步到 GitHub。階段 3B 驗收完成，等使用者確認後再開始階段 4。

## 2026-12-17｜階段 4：分期歷史情境檢查與 Demo 案例

- 分期只保留起點和實際配對日落在同一段的 90 天情境，從 2,415 筆全樣本排除 64 筆跨段情境。2016–2022 年用 1,673 筆掃描全部 101 個整數百分點，2023–2025 年用 678 筆驗證，固定使用前期選出的比例。
- 預設訂單的前期最低達標比例是 13%。12% 時虧損 85 筆，占 5.08%。13% 時前期虧損 79 筆，占 4.72%，最差 5% 平均損益為 −NT$19,717。後期固定 13% 時虧損 75 筆，占 11.06%，最差 5% 平均損益為 −NT$190,097，超過 5% 門檻。原有全樣本 34% 和所有既有分析欄位相同。
- 在網站加上「分期歷史情境檢查」，與全樣本主圖各自顯示。變更訂單或門檻會重算，後期仍固定套用當次的前期比例。前期無解時，後期顯示無可驗證比例。
- `.venv/cloud-python314/bin/python -m scripts.analyze` 根據實際資料產生 [results.json](results.json) 與 [DEMO.md](DEMO.md)。最大跌幅情境為 2025-04-07 至 2025-07-07，33.055 降至 29.048 TWD/USD（−12.12%）。無解案例使用假設鎖匯報價 30.80 TWD/USD 及原有 5% 門檻。
- `.venv/bin/python -m pytest -q -W error` 與 `.venv/cloud-python314/bin/python -m pytest -q -W error` 均全數通過，共 70 項，耗時分別為 1.63 秒與 1.37 秒。新增測試涵蓋跨段排除、後期固定比例、無解、網站與生成結果一致。另用日期二分搜尋和十進位運算獨立核對兩段樣本及損益。依賴檢查與 `git diff --check` 也通過。
- 驗收後將程式、測試與生成輸出提交為 `74370a3`，用 `git push` 更新既有的 Streamlit Community Cloud 網站。在未登入的瀏覽器開啟 [公開版](https://acthkbatupbw29zben3nvt.streamlit.app/)，首次按鈕定位因 Cloud 將應用程式放在內嵌框架而未匹配，改在應用程式框架內操作後通過。
- 公開版實測前後期樣本數、13% 固定比例、4.72% 與 11.06% 的虧損占比及最差 5% 平均損益都與本機相同，全樣本最低達標比例維持 34%。並核對最大跌幅情境的起訖日期與 0% 損益 −NT$287,911、50% 損益 −NT$113,956。報價改為 30.80 時，全樣本顯示無解，套用按鈕停用，分期區顯示後期無可驗證比例。重設後恢復預設結果。
- 階段 4 驗收完成，暫無待解阻礙。等使用者確認後，再進入階段 5 的 A4 摘要與三分鐘 Demo 交付。
