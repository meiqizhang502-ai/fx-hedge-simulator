"""預設訂單與歷史樣本設定，供網站和分析腳本共用。"""

from pathlib import Path


DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "processed" / "fx_daily.csv"
SOURCE_URL = "https://data.gov.tw/dataset/7232"
PERIOD_START = "2016-01-01"
PERIOD_END = "2025-12-31"
TRAIN_PERIOD = (PERIOD_START, "2022-12-31")
VALIDATION_PERIOD = ("2023-01-01", PERIOD_END)
HORIZON_DAYS = 90
DEFAULT_USD_AMOUNT = 100_000
DEFAULT_TWD_COST = 3_100_000
DEFAULT_SPOT = 32.00
DEFAULT_FORWARD_RATE = 31.60
DEFAULT_LOSS_LIMIT = 0.05
DEFAULT_HEDGE_RATIO = 0.00
