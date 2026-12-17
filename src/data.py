"""讀取每日匯率，並以實際報價日期配對歷史情境。"""

from numbers import Integral

import numpy as np
import pandas as pd

from src.settings import TRAIN_PERIOD, VALIDATION_PERIOD


RATE_COLUMNS = ["date", "rate_twd_per_usd"]


def validate_daily_rates(rates):
    """回傳日期與匯率已轉型的表格，拒絕無效或未排序的資料。"""
    if list(rates.columns) != RATE_COLUMNS or rates.empty:
        raise ValueError("Daily rates must contain date and rate_twd_per_usd rows.")

    dates = rates["date"].astype("string")
    if not dates.str.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", na=False).all():
        raise ValueError("Dates must use YYYY-MM-DD.")
    parsed_dates = pd.to_datetime(dates, format="%Y-%m-%d", errors="coerce")
    if parsed_dates.isna().any():
        invalid = dates.loc[parsed_dates.isna()].unique()
        raise ValueError(f"Invalid calendar dates: {', '.join(invalid)}")
    values = pd.to_numeric(rates["rate_twd_per_usd"], errors="raise").astype(float)
    if not np.isfinite(values).all() or not values.gt(0).all():
        raise ValueError("Exchange rates must be finite and positive.")
    if parsed_dates.duplicated().any() or not parsed_dates.is_monotonic_increasing:
        raise ValueError("Dates must be unique and sorted.")
    return pd.DataFrame({"date": parsed_dates, "rate_twd_per_usd": values})


def load_daily_rates(path):
    """載入 ISO 日期、排序且每日一筆的 TWD/USD CSV。"""
    return validate_daily_rates(pd.read_csv(path, dtype="string"))


def build_scenarios(rates, horizon_days=90, period_start=None, period_end=None):
    """配對到期同日或下一筆報價，且起訖日皆在指定期間內。"""
    if isinstance(horizon_days, bool) or not isinstance(horizon_days, Integral) or horizon_days < 1:
        raise ValueError("horizon_days must be a positive integer.")
    rates = validate_daily_rates(rates)
    if period_start is not None:
        rates = rates.loc[rates["date"] >= pd.Timestamp(period_start)]
    if period_end is not None:
        rates = rates.loc[rates["date"] <= pd.Timestamp(period_end)]
    if rates.empty:
        raise ValueError("No exchange rates within the requested period.")

    starts = rates.rename(columns={"date": "start_date", "rate_twd_per_usd": "start_rate"})
    starts["target_date"] = starts["start_date"] + pd.to_timedelta(horizon_days, unit="D")
    ends = rates.rename(columns={"date": "end_date", "rate_twd_per_usd": "end_rate"})
    scenarios = pd.merge_asof(
        starts, ends, left_on="target_date", right_on="end_date", direction="forward"
    ).dropna(subset=["end_date"])
    if scenarios.empty:
        raise ValueError("No scenarios with a quoted rate on or after maturity within the period.")
    scenarios["fx_return"] = scenarios["end_rate"] / scenarios["start_rate"] - 1
    return scenarios[["start_date", "target_date", "end_date", "start_rate", "end_rate", "fx_return"]]


def split_validation_scenarios(scenarios):
    """劃分前後期，起點和實際配對日皆須在同一期間。"""
    periods = []
    for start, end in (TRAIN_PERIOD, VALIDATION_PERIOD):
        inside = scenarios["start_date"].between(start, end) & scenarios["end_date"].between(start, end)
        periods.append(scenarios.loc[inside])
    return tuple(periods)


def rank_scenarios(scenarios):
    """依匯率變動由低到高排序，同幅度時先列較早的情境。"""
    return scenarios.sort_values(["fx_return", "start_date"]).reset_index(drop=True)
