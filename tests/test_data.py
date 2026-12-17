from bisect import bisect_left
from pathlib import Path

import pandas as pd
import pytest

from scripts.prepare_data import normalize_quotes
from src.data import RATE_COLUMNS, build_scenarios, load_daily_rates, split_validation_scenarios


DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "processed" / "fx_daily.csv"


def test_uses_calendar_days_and_keeps_saturday_quotes():
    # 合成資料，包含同日配對、順延和週六交易日。
    rates = pd.DataFrame([
        ("2024-01-02", 32),
        ("2024-01-03", 32),
        ("2024-01-06", 32),
        ("2024-04-01", 31),
        ("2024-04-03", 30),
        ("2024-04-06", 33),
    ], columns=RATE_COLUMNS)

    scenarios = build_scenarios(rates)

    assert scenarios["start_date"].dt.strftime("%Y-%m-%d").tolist() == [
        "2024-01-02", "2024-01-03", "2024-01-06"
    ]
    assert scenarios["target_date"].dt.strftime("%Y-%m-%d").tolist() == [
        "2024-04-01", "2024-04-02", "2024-04-05"
    ]
    assert scenarios["end_date"].dt.strftime("%Y-%m-%d").tolist() == [
        "2024-04-01", "2024-04-03", "2024-04-06"
    ]
    assert scenarios["fx_return"].tolist() == pytest.approx([31 / 32 - 1, 30 / 32 - 1, 33 / 32 - 1])


@pytest.mark.parametrize(("lines", "message"), [
    ("2024-01-01,30\n2024-01-01,31\n", "unique"),
    ("2024-01-02,30\n2024-01-01,31\n", "sorted"),
    ("2024/01/01,30\n", "YYYY-MM-DD"),
    ("2024-02-30,30\n", "2024-02-30"),
    ("2024-01-01,\n", "finite and positive"),
    ("2024-01-01,inf\n", "finite and positive"),
    ("2024-01-01,0\n", "finite and positive"),
    ("2024-01-01,-30\n", "finite and positive"),
    ("", "must contain"),
])
def test_load_rejects_invalid_rows(tmp_path, lines, message):
    path = tmp_path / "rates.csv"
    path.write_text("date,rate_twd_per_usd\n" + lines, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        load_daily_rates(path)


def test_source_normalization_sorts_and_counts_only_identical_duplicates():
    raw = pd.DataFrame({
        "Date": ["2024/1/3", "2024/1/2", "2024/1/3"],
        "NTD/USD": ["30.10", "32.0", "30.100"],
    })
    clean, duplicates = normalize_quotes(raw, "Date", "%Y/%m/%d", r"[0-9]{4}/[0-9]{1,2}/[0-9]{1,2}")
    assert duplicates == 1
    assert clean.to_dict("records") == [
        {"date": "2024-01-02", "rate_twd_per_usd": 32.0},
        {"date": "2024-01-03", "rate_twd_per_usd": 30.1},
    ]


def test_source_normalization_rejects_conflicting_same_day_prices():
    raw = pd.DataFrame({"日期": ["20240102", "20240102"], "NTD/USD": ["30", "31"]})
    with pytest.raises(ValueError, match="2024-01-02"):
        normalize_quotes(raw, "日期", "%Y%m%d", r"[0-9]{8}")


def test_empty_period_and_no_maturity_quote_are_explicit():
    rates = pd.DataFrame([("2024-01-02", 32)], columns=RATE_COLUMNS)
    with pytest.raises(ValueError, match="No exchange rates"):
        build_scenarios(rates, period_start="2025-01-01")
    with pytest.raises(ValueError, match="No scenarios"):
        build_scenarios(rates)


@pytest.fixture(scope="module")
def official_rates():
    return load_daily_rates(DATA_PATH)


def test_official_data_covers_every_year_and_preserves_weekend_quotes(official_rates):
    quotes = official_rates["date"]
    assert quotes.dt.year.value_counts().sort_index().to_dict() == {
        2016: 246, 2017: 248, 2018: 249, 2019: 247, 2020: 250,
        2021: 248, 2022: 249, 2023: 247, 2024: 245, 2025: 246,
    }
    assert quotes.iloc[0] == pd.Timestamp("2016-01-04")
    assert quotes.iloc[-1] == pd.Timestamp("2025-12-31")
    assert quotes.dt.day_of_week.ge(5).sum() == 25


def test_every_official_scenario_matches_first_available_quote(official_rates):
    scenarios = build_scenarios(official_rates)
    dates = official_rates["date"].tolist()
    values = official_rates["rate_twd_per_usd"].tolist()
    by_start = {row.start_date: row for row in scenarios.itertuples(index=False)}

    assert len(scenarios) == len(by_start) == 2415
    for start_date, start_rate in zip(dates, values):
        target = start_date + pd.Timedelta(days=90)
        expected_index = bisect_left(dates, target)
        if expected_index == len(dates):
            assert start_date not in by_start
            continue

        scenario = by_start[start_date]
        assert scenario.target_date == target
        assert scenario.end_date == dates[expected_index]
        assert scenario.start_rate == start_rate
        assert scenario.end_rate == values[expected_index]
        assert scenario.fx_return == pytest.approx(values[expected_index] / start_rate - 1)


@pytest.mark.parametrize(("start", "end", "expected_count", "last_start", "last_end"), [
    ("2016-01-01", "2022-12-31", 1673, "2022-09-30", "2022-12-29"),
    ("2023-01-01", "2025-12-31", 678, "2025-10-02", "2025-12-31"),
])
def test_period_boundaries(official_rates, start, end, expected_count, last_start, last_end):
    scenarios = build_scenarios(official_rates, period_start=start, period_end=end)
    assert len(scenarios) == expected_count
    for column in ("start_date", "end_date"):
        assert scenarios[column].between(pd.Timestamp(start), pd.Timestamp(end)).all()
    assert scenarios["start_date"].max() == pd.Timestamp(last_start)
    assert scenarios["end_date"].max() == pd.Timestamp(last_end)


def test_split_validation_excludes_cross_boundary_windows(official_rates):
    all_scenarios = build_scenarios(official_rates)
    training, validation = split_validation_scenarios(all_scenarios)
    assert len(training) == 1673
    assert len(validation) == 678
    assert len(all_scenarios) - len(training) - len(validation) == 64
    assert training["end_date"].max() <= pd.Timestamp("2022-12-31")
    assert validation["start_date"].min() >= pd.Timestamp("2023-01-01")
