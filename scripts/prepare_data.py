"""從央行日資料 CSV 產出乾淨匯率，並逐年與央行網頁核對。"""

import argparse
from datetime import datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import time
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests

from src.data import RATE_COLUMNS, build_scenarios, validate_daily_rates


ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
CSV_URL = "https://www.cbc.gov.tw/public/data/OpenData/外匯局/FTDOpenData015.csv"
DATASET_URL = "https://data.gov.tw/dataset/7232"
ANNUAL_PAGES = {
    2016: "58589-27292",
    2017: "63271-4B5C9",
    2018: "79504-CA168",
    2019: "105060-6aca0",
    2020: "126104-07dc7",
    2021: "145247-6b2b7",
    2022: "157266-0b864",
    2023: "165071-58ddd",
    2024: "178553-efe4c",
    2025: "188471-bc29b",
}
SOURCE_COLUMNS = [
    "year", "source_url", "raw_file", "local_save_date", "sha256",
    "raw_rows", "sample_rows", "duplicate_rows_removed",
]


def read_source(session, url, filename, offline):
    path = RAW_DIR / filename
    if path.exists():
        return path.read_bytes()
    if offline:
        raise ValueError(f"缺少原始檔 {path.relative_to(ROOT)}，來源為 {url}")
    try:
        response = session.get(url, timeout=(10, 30))
        response.raise_for_status()
    except requests.RequestException as error:
        raise ValueError(f"無法下載 {url}。可從該網址將原始檔存至 {path.relative_to(ROOT)}。{error}") from error
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(response.content)
    time.sleep(0.5)
    return response.content


def normalize_quotes(table, date_column, date_format, date_pattern):
    """整理來源欄位。只移除同日且匯率相同的重複記錄。"""
    table = table.rename(columns={date_column: "date", "NTD/USD": "rate_twd_per_usd"})
    if list(table.columns) != RATE_COLUMNS or table.empty:
        raise ValueError("預期來源包含日期及 NTD/USD 兩欄與至少一筆資料。")

    dates = table["date"].astype("string").str.strip()
    if not dates.str.fullmatch(date_pattern, na=False).all():
        raise ValueError("來源包含缺漏日期或無法辨識的日期格式。")
    table["date"] = pd.to_datetime(dates, format=date_format).dt.strftime("%Y-%m-%d")
    table["rate_twd_per_usd"] = pd.to_numeric(table["rate_twd_per_usd"], errors="raise").astype(float)
    values = table["rate_twd_per_usd"]
    if not np.isfinite(values).all() or not values.gt(0).all():
        raise ValueError("來源包含缺漏、非有限或非正值的匯率。")
    distinct = table.drop_duplicates()
    if distinct["date"].duplicated().any():
        dates = distinct.loc[distinct["date"].duplicated(keep=False), "date"].unique()
        raise ValueError(f"同日匯率衝突：{', '.join(dates)}")
    return distinct.sort_values("date", ignore_index=True), len(table) - len(distinct)


def source_record(filename, content, url, year, raw_rows, sample_rows, duplicates):
    saved = datetime.fromtimestamp((RAW_DIR / filename).stat().st_mtime, ZoneInfo("Asia/Taipei"))
    return {
        "year": year,
        "source_url": url,
        "raw_file": f"data/raw/{filename}",
        "local_save_date": saved.date().isoformat(),
        "sha256": sha256(content).hexdigest(),
        "raw_rows": raw_rows,
        "sample_rows": sample_rows,
        "duplicate_rows_removed": duplicates,
    }


def collect_rates(offline):
    """以開放資料 CSV 為主檔，逐年比對央行表格的每一筆報價。"""
    with requests.Session() as session:
        filename = "FTDOpenData015.csv"
        content = read_source(session, CSV_URL, filename, offline)
        raw = pd.read_csv(BytesIO(content), encoding="utf-8-sig", dtype="string")
        normalized, duplicates = normalize_quotes(raw, "日期", "%Y%m%d", r"[0-9]{8}")
        sample = normalized.loc[normalized["date"].between("2016-01-01", "2025-12-31")]
        if set(sample["date"].str[:4].astype(int)) != set(ANNUAL_PAGES):
            raise ValueError("官方 CSV 缺少至少一個指定年度。")
        records = [source_record(filename, content, CSV_URL, "2016–2025", len(raw), len(sample), duplicates)]

        for year, page in ANNUAL_PAGES.items():
            url = f"https://www.cbc.gov.tw/tw/cp-2151-{page}-1.html"
            filename = f"cbc_{year}.html"
            content = read_source(session, url, filename, offline)
            tables = pd.read_html(
                BytesIO(content), match="NTD/USD", encoding="utf-8",
                converters={0: str, 1: str}, keep_default_na=False,
            )
            if len(tables) != 1:
                raise ValueError(f"{year} 年無法唯一辨識央行日資料表格。")
            table = tables[0]
            annual, duplicates = normalize_quotes(table, "Date", "%Y/%m/%d", r"[0-9]{4}/[0-9]{1,2}/[0-9]{1,2}")
            expected = sample.loc[sample["date"].str.startswith(str(year))].reset_index(drop=True)
            if not annual.equals(expected):
                differences = expected.merge(annual, on=RATE_COLUMNS, how="outer", indicator=True)
                differences = differences.loc[differences["_merge"] != "both"]
                raise ValueError(
                    f"{year} 年的 CSV 與網頁資料不一致（left_only 是 CSV，right_only 是網頁）。\n"
                    f"{differences.head(10).to_string(index=False)}"
                )
            records.append(source_record(filename, content, url, year, len(table), len(annual), duplicates))

    return validate_daily_rates(sample).reset_index(drop=True), records


def quality_report(rates, records, scenarios):
    def formatted_date(value):
        return value.date().isoformat()

    quotes = rates["date"]
    lines = [
        "# 階段 1 資料品質報告",
        "",
        "資料提供機關為中央銀行，原始資料由台北外匯經紀股份有限公司提供。"
        "資料名稱為「銀行間市場新臺幣對美元收盤匯率（日資料）」，使用範圍為 2016–2025 年，單位為每 1 美元可換的新臺幣金額。",
        "依政府資料開放授權條款第 1 版利用，重製或使用衍生資料時須標示來源。"
        f" [政府資料集]({DATASET_URL}) · [授權條款](https://data.gov.tw/license)",
        "",
        "## 年度與涵蓋範圍",
        "",
        "| 年度 | 首筆 | 末筆 | 筆數 | 央行年度頁 |",
        "|---|---|---|---:|---|",
    ]
    for record in records[1:]:
        year = record["year"]
        dates = quotes.loc[quotes.dt.year == year]
        lines.append(f"| {year} | {formatted_date(dates.min())} | {formatted_date(dates.max())} | "
                     f"{len(dates):,} | [官方表格]({record['source_url']}) |")

    bulk_rows = records[0]["raw_rows"]
    bulk_duplicates = records[0]["duplicate_rows_removed"]
    weekend_rows = quotes.dt.day_of_week.ge(5).sum()
    lag = (scenarios["end_date"] - scenarios["target_date"]).dt.days
    gaps = quotes.diff().dt.days
    longest_gap = int(gaps.max())
    gap_pairs = [f"{formatted_date(quotes.iloc[index - 1])} → {formatted_date(quotes.iloc[index])}"
                 for index in gaps.index[gaps.eq(longest_gap)]]
    cross_year = scenarios.loc[scenarios["start_date"].dt.year != scenarios["end_date"].dt.year]
    lines.extend([
        "",
        f"官方 CSV 共 {bulk_rows:,} 筆，移除完全相同的重複列 {bulk_duplicates:,} 筆，"
        f"再排除樣本期外 {bulk_rows - bulk_duplicates - len(rates):,} 筆。"
        f"清理後 **{len(rates):,} 筆**，涵蓋 **{formatted_date(quotes.min())} 至 {formatted_date(quotes.max())}**。",
        f"十個年度逐筆核對一致。年度網頁重複列合計 "
        f"{sum(record['duplicate_rows_removed'] for record in records[1:])} 筆。"
        "各列日期有效且唯一，匯率皆為有限正值。",
        f"保留 **{weekend_rows} 筆**週末公告報價。相鄰報價最長間隔為 **{longest_gap} 天**"
        f"（{'、'.join(gap_pairs)}）。年度表格與 CSV 在這些區間的日期一致，依原始報價日保留間隔。"
        "央行公告亦確認 2023-01-19 為當年春節前最後一個營業日。"
        " [央行公告](https://www.cbc.gov.tw/tw/cp-302-157382-1a9b3-1.html)",
        "來源網址、原始檔名、本機儲存日期、列數、重複列數及 SHA-256 詳見 [sources.csv](../data/sources.csv)。",
        "",
        "## 90 天歷史情境",
        "",
        f"以每筆報價日為起點，加 90 個日曆天。到期時取當日或下一筆實際報價，"
        f"樣本尾端 **{len(rates) - len(scenarios):,} 筆**因到期無報價而排除，"
        f"共產生 **{len(scenarios):,} 筆**有效情境。",
        f"到期當日有報價 **{lag.eq(0).sum():,} 筆**，順延 **{lag.gt(0).sum():,} 筆**，"
        f"最長順延 **{lag.max()} 天**，跨年 **{len(cross_year):,} 筆**。"
        "匯率變動率以期末匯率除以期初匯率後減 1 計算。",
        "",
        "| 抽查情境 | 起點 | 理論到期日 | 實際配對日 |",
        "|---|---|---|---|",
    ])
    examples = [
        ("首筆有效", scenarios.iloc[0]),
        ("到期同日有報價", scenarios.loc[lag.eq(0)].iloc[0]),
        ("到期無報價", scenarios.loc[lag.gt(0)].iloc[0]),
        ("跨年", cross_year.iloc[0]),
        ("末筆有效", scenarios.iloc[-1]),
    ]
    for label, row in examples:
        lines.append(f"| {label} | {formatted_date(row.start_date)} | "
                     f"{formatted_date(row.target_date)} | {formatted_date(row.end_date)} |")
    first_excluded = quotes.iloc[len(scenarios)]
    lines.append(f"| 首筆尾端排除 | {formatted_date(first_excluded)} | "
                 f"{formatted_date(first_excluded + pd.Timedelta(days=90))} | 樣本尾端無報價 |")

    lines.extend(["", "### 分期邊界核對", "",
                  "| 指定期間 | 情境筆數 | 首筆起點 | 末筆起點 | 最晚實際配對日 |",
                  "|---|---:|---|---|---|"])
    for start, end in [("2016-01-01", "2022-12-31"), ("2023-01-01", "2025-12-31")]:
        period = build_scenarios(rates, period_start=start, period_end=end)
        lines.append(f"| {start} 至 {end} | {len(period):,} | {formatted_date(period.start_date.min())} | "
                     f"{formatted_date(period.start_date.max())} | {formatted_date(period.end_date.max())} |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="只用已儲存的官方原始檔。")
    args = parser.parse_args()
    try:
        rates, records = collect_rates(args.offline)
        scenarios = build_scenarios(rates)
        report = quality_report(rates, records, scenarios)
    except (OSError, ValueError) as error:
        parser.exit(status=1, message=f"資料處理失敗：{error}\n")

    output = ROOT / "data" / "processed" / "fx_daily.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    rates.to_csv(output, index=False, date_format="%Y-%m-%d")
    pd.DataFrame(records, columns=SOURCE_COLUMNS).to_csv(ROOT / "data" / "sources.csv", index=False)
    (ROOT / "docs" / "DATA_QUALITY.md").write_text(report, encoding="utf-8")
    print(f"{len(rates):,} 筆日匯率，{len(scenarios):,} 筆 90 天情境。年度明細見 docs/DATA_QUALITY.md。")


if __name__ == "__main__":
    main()
