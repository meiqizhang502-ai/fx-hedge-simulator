# 訂單有賺，收款還會虧嗎？

出口商匯率避險模擬器。可在本機試算 90 天後才收款的美元訂單，比較不同避險比例的歷史風險。

**[開啟公開模擬器](https://acthkbatupbw29zben3nvt.streamlit.app/)** · 可免登入使用。

## 安裝開發環境

在 macOS 終端機進入專案根目錄。本機測試已在 Python 3.13.2 和 3.14.7 通過。下方依原有的 Python 3.13 環境示範。
第一次設定時執行以下指令。已有 `.venv` 時，可直接使用下方的啟動指令。

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pip check
```

`venv` 建立專案專用的 Python 環境。`pip install -r` 依照檔案安裝指定版本，
而 `pip check` 檢查已安裝套件的依賴是否相容。
`requirements-dev.txt` 一併載入網站執行依賴 `requirements.txt`。

## 啟動本機網站

```bash
.venv/bin/python -m streamlit run app.py --server.address localhost
```

在瀏覽器開啟 [http://localhost:8501](http://localhost:8501)。
若 8501 已被占用，可在啟動指令後加上 `--server.port 8502`，並使用終端機顯示的本機網址。
回到執行指令的終端機，按 **Ctrl+C** 停止網站。

從側欄調整訂單與虧損門檻，或按「載入預設案例」重設。在手機尺寸可從左上角展開側欄。
圖表上可查看單點的虧損占比與最差 5% 平均損益，並在圖表下方打開一筆歷史情境查看配對日期與損益。

開發與驗收紀錄見 [docs/DEV_LOG.md](docs/DEV_LOG.md)。

## 重建 2016–2025 匯率資料

在專案根目錄執行下列指令。第一行下載本機缺少的央行原始檔，將官方 CSV 與十份年度網頁表格逐筆核對。第二行用原始檔離線重建，第三行執行資料與情境測試。

```bash
.venv/bin/python -m scripts.prepare_data
.venv/bin/python -m scripts.prepare_data --offline
.venv/bin/python -m pytest tests/test_data.py -q
```

清理結果存為 `data/processed/fx_daily.csv`，原始檔留在 `data/raw/`。若下載失敗，指令會列出該官方網址與原始檔的儲存路徑。可從該網址下載後，依指令顯示的檔名存檔，再重跑。每個來源的本機儲存日期、列數、SHA-256 與網址見 [sources.csv](data/sources.csv)。
90 天情境可由 `src.data.build_scenarios` 從清理檔重建，到期時採當日或之後第一筆實際報價。逐年筆數、休市間隔與配對抽查見 [資料品質報告](docs/DATA_QUALITY.md)。

資料提供機關為中央銀行。使用資料為 2016–2025 年「銀行間市場新臺幣對美元收盤匯率（日資料）」，原始資料由台北外匯經紀股份有限公司提供，依政府資料開放授權條款第 1 版利用並標示來源。[政府資料集](https://data.gov.tw/dataset/7232) · [授權條款](https://data.gov.tw/license)

## 執行財金模型與預設案例

在專案根目錄執行以下指令。第一行跑完資料與模型測試，第二行重新試算預設訂單，並產生 [results.json](docs/results.json)。

```bash
.venv/bin/python -m pytest -q -W error
.venv/bin/python -m scripts.analyze
```

`src/model.py` 將每筆歷史匯率變動套用到接單匯率，再按避險比例合計鎖匯與未鎖匯部分的台幣收入，最後扣除台幣成本。模型逐一檢查 0% 至 100% 的整數百分點，依原始虧損筆數除以情境總數來比較門檻。虧損判定將絕對值不超過 NT$0.0000001 的浮點誤差視為打平。最差 5% 平均損益取排序後最差的 `ceil(0.05 × 情境數)` 筆，保留損益正負號。

歷史情境可能重疊，結果描述這批情境在指定成本與假設鎖匯報價下的表現。預設模型以固定成本及如期收款計算，費用與授信條件未納入。

## Streamlit Community Cloud 部署

原始碼位於 [GitHub 公開專案](https://github.com/meiqizhang502-ai/fx-hedge-simulator)，已部署至 [Streamlit Community Cloud](https://acthkbatupbw29zben3nvt.streamlit.app/)。

部署來源為 `main` 分支的 `app.py`，Cloud 使用 Python 3.14，依賴使用根目錄的 `requirements.txt`。網站讀取已提交的 `data/processed/fx_daily.csv`，部署時的 Secrets 欄位留空。部署流程見 [Streamlit 官方文件](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)。

已在 Chrome 無痕視窗驗證可免登入開啟並操作。預設歷史虧損占比為 8.65%，最低達標比例為 34%。套用 34% 後，歷史虧損占比為 4.93%。在 5% 門檻下將假設鎖匯報價改為 30.80，會顯示無可行比例並停用套用按鈕。
