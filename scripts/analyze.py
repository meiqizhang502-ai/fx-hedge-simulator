"""以央行 2016–2025 年的日匯率執行預設訂單分析。"""

import json
from pathlib import Path

from src.data import build_scenarios, load_daily_rates
from src.model import (
    ZERO_PROFIT_TOLERANCE_TWD,
    calculate_profit,
    find_minimum_hedge,
    simulate_receipt_rates,
    sweep_hedge_ratios,
)


from src.settings import (
    DATA_PATH,
    DEFAULT_FORWARD_RATE,
    DEFAULT_LOSS_LIMIT,
    DEFAULT_SPOT,
    DEFAULT_TWD_COST,
    DEFAULT_USD_AMOUNT,
    HORIZON_DAYS,
    PERIOD_END,
    PERIOD_START,
    SOURCE_URL,
)


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = ROOT / "docs" / "results.json"


def analyze_default_order():
    usd_amount = DEFAULT_USD_AMOUNT
    twd_cost = DEFAULT_TWD_COST
    spot = DEFAULT_SPOT
    forward_rate = DEFAULT_FORWARD_RATE
    loss_limit = DEFAULT_LOSS_LIMIT
    horizon_days = HORIZON_DAYS

    rates = load_daily_rates(DATA_PATH)
    scenarios = build_scenarios(
        rates, horizon_days=horizon_days, period_start=PERIOD_START, period_end=PERIOD_END
    )
    receipt_rates = simulate_receipt_rates(spot, scenarios["fx_return"])
    sweep = sweep_hedge_ratios(usd_amount, twd_cost, forward_rate, receipt_rates)
    minimum = find_minimum_hedge(sweep, loss_limit)

    minimum_metrics = None
    previous_metrics = None
    if minimum is not None:
        minimum_index = round(minimum * 100)
        minimum_metrics = sweep[minimum_index]
        if minimum_index > 0:
            previous_metrics = sweep[minimum_index - 1]

    return {
        "source": SOURCE_URL,
        "sample": {
            "date_from": scenarios["start_date"].min().date().isoformat(),
            "date_to": scenarios["end_date"].max().date().isoformat(),
            "last_scenario_start": scenarios["start_date"].max().date().isoformat(),
            "scenario_count": len(scenarios),
        },
        "order": {
            "usd_amount": usd_amount,
            "twd_cost": twd_cost,
            "spot_twd_per_usd": spot,
            "assumed_forward_twd_per_usd": forward_rate,
            "horizon_days": horizon_days,
            "loss_limit": loss_limit,
            "estimated_profit_at_spot_twd": float(
                calculate_profit(usd_amount, twd_cost, forward_rate, 0, [spot])[0]
            ),
            "break_even_rate_twd_per_usd": twd_cost / usd_amount,
        },
        "zero_profit_tolerance_twd": ZERO_PROFIT_TOLERANCE_TWD,
        "benchmark_ratios": [sweep[0], sweep[50], sweep[100]],
        "minimum_hedge_ratio": minimum,
        "minimum_hedge_usd": None if minimum is None else round(usd_amount * minimum, 2),
        "minimum_hedge_metrics": minimum_metrics,
        "previous_ratio_metrics": previous_metrics,
    }


def main():
    results = analyze_default_order()
    report = json.dumps(results, indent=2, ensure_ascii=False, allow_nan=False)
    OUTPUT_PATH.write_text(report + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
