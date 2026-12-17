"""以央行 2016–2025 年的日匯率執行預設訂單分析。"""

import json
from pathlib import Path

from src.data import build_scenarios, load_daily_rates, rank_scenarios, split_validation_scenarios
from src.model import (
    ZERO_PROFIT_TOLERANCE_TWD,
    calculate_profit,
    find_minimum_hedge,
    simulate_receipt_rates,
    sweep_hedge_ratios,
    validate_fixed_hedge,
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
    TRAIN_PERIOD,
    VALIDATION_PERIOD,
)


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = ROOT / "docs" / "results.json"
DEMO_PATH = ROOT / "docs" / "DEMO.md"


def build_demo_cases(scenarios, receipt_rates, training, validation, usd_amount, twd_cost,
                     spot, forward_rate, loss_limit):
    worst = rank_scenarios(scenarios).iloc[0]
    worst_rate = simulate_receipt_rates(spot, [worst.fx_return])
    no_solution_forward = 30.80
    no_solution_sweep = sweep_hedge_ratios(usd_amount, twd_cost, no_solution_forward, receipt_rates)
    no_solution_periods = validate_fixed_hedge(
        usd_amount, twd_cost, no_solution_forward, spot, loss_limit,
        training["fx_return"], validation["fx_return"],
    )
    return {
        "historical_decline": {
            "start_date": worst.start_date.date().isoformat(),
            "target_date": worst.target_date.date().isoformat(),
            "end_date": worst.end_date.date().isoformat(),
            "start_rate": float(worst.start_rate),
            "end_rate": float(worst.end_rate),
            "fx_return": float(worst.fx_return),
            "simulated_receipt_rate": float(worst_rate[0]),
            "profit_unhedged_twd": float(calculate_profit(usd_amount, twd_cost, forward_rate, 0, worst_rate)[0]),
            "profit_half_hedged_twd": float(calculate_profit(usd_amount, twd_cost, forward_rate, 0.5, worst_rate)[0]),
        },
        "no_solution": {
            "assumed_forward_twd_per_usd": no_solution_forward,
            "minimum_hedge_ratio": find_minimum_hedge(no_solution_sweep, loss_limit),
            "training_minimum_hedge_ratio": no_solution_periods["minimum_hedge_ratio"],
            "lowest_loss_share": min(row["loss_share"] for row in no_solution_sweep),
            "full_hedge_loss_share": no_solution_sweep[-1]["loss_share"],
            "full_hedge_profit_twd": float(
                calculate_profit(usd_amount, twd_cost, no_solution_forward, 1, [spot])[0]
            ),
        },
    }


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
    training, validation = split_validation_scenarios(scenarios)
    phase_check = validate_fixed_hedge(
        usd_amount, twd_cost, forward_rate, spot, loss_limit,
        training["fx_return"], validation["fx_return"],
    )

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
        "period_validation": {
            "training_sample": {
                "period_start": TRAIN_PERIOD[0],
                "period_end": TRAIN_PERIOD[1],
                "scenario_count": len(training),
            },
            "validation_sample": {
                "period_start": VALIDATION_PERIOD[0],
                "period_end": VALIDATION_PERIOD[1],
                "scenario_count": len(validation),
            },
            **phase_check,
        },
        "demo_cases": build_demo_cases(
            scenarios, receipt_rates, training, validation,
            usd_amount, twd_cost, spot, forward_rate, loss_limit,
        ),
    }


def write_demo_guide(results):
    order = results["order"]
    phase = results["period_validation"]
    ratio = phase["minimum_hedge_ratio"]
    early = phase["training_metrics"]
    late = phase["validation_metrics"]
    decline = results["demo_cases"]["historical_decline"]
    no_solution = results["demo_cases"]["no_solution"]
    # 這份講稿展示已驗證的預設訂單及指定報價，資料更新後應確認故事仍成立。
    if (
        ratio is None
        or no_solution["minimum_hedge_ratio"] is not None
        or no_solution["training_minimum_hedge_ratio"] is not None
    ):
        raise ValueError("展示條件已變動，請重新選擇 Demo 案例。")
    validation_status = "達標" if phase["validation_passes_limit"] else "未達標"
    return f"""# 匯率避險模擬器 Demo 案例

從 [公開模擬器](https://acthkbatupbw29zben3nvt.streamlit.app/) 按「載入預設案例」開始。貨款 USD {order['usd_amount']:,}，固定成本 NT${order['twd_cost']:,}，
接單匯率 {order['spot_twd_per_usd']:.2f}、假設鎖匯報價 {order['assumed_forward_twd_per_usd']:.2f} TWD/USD，
虧損門檻 {order['loss_limit']:.0%}。全樣本最低達標比例為 {results['minimum_hedge_ratio']:.0%}。

## 真實下跌情境

打開「打開一筆歷史情境」，保留預設的最大跌幅情境。央行收盤匯率從 {decline['start_date']} 的
**{decline['start_rate']:.3f}** 降至 {decline['end_date']} 的 **{decline['end_rate']:.3f}** TWD/USD，變動 **{decline['fx_return']:+.2%}**。
理論到期日為 {decline['target_date']}，實際配對到 {decline['end_date']}。

將這段變動套用至預設訂單後，模擬收款匯率為 **{decline['simulated_receipt_rate']:.4f} TWD/USD**。
在 0% 避險時，訂單損益為 **{decline['profit_unhedged_twd']:,.0f} TWD**。
把避險滑桿拉到 50%，同一個情境的損益改善至 **{decline['profit_half_hedged_twd']:,.0f} TWD**。
兩筆損益都來自假設訂單，匯率的起訖報價來自央行歷史資料。

## 分期歷史情境檢查

展開「分期歷史情境檢查」。2016–2022 年的 {early['scenario_count']:,} 筆情境選出最低達標比例 **{ratio:.0%}**。
前期虧損 {early['loss_count']:,} 筆，占 **{early['loss_share']:.2%}**，最差 5% 平均損益為 **{early['worst5_mean']:,.0f} TWD**。
用相同的 **{ratio:.0%}** 跑 2023–2025 年的 {late['scenario_count']:,} 筆情境，後期虧損 {late['loss_count']:,} 筆，占 **{late['loss_share']:.2%}**，
最差 5% 平均損益為 **{late['worst5_mean']:,.0f} TWD**，相對 {order['loss_limit']:.0%} 門檻**{validation_status}**。

## 無解案例

按「載入預設案例」，只把假設鎖匯報價改成 **{no_solution['assumed_forward_twd_per_usd']:.2f} TWD/USD**。全樣本掃描的最低虧損占比仍為
**{no_solution['lowest_loss_share']:.2%}**，比門檻高。畫面會顯示「在目前訂單條件與報價下，無可行比例」並停用套用按鈕。
若把滑桿拉到 100%，固定損益為 **{no_solution['full_hedge_profit_twd']:,.0f} TWD**，歷史虧損占比為 **{no_solution['full_hedge_loss_share']:.2%}**。
分期區會顯示「前期未找到達標的避險比例，後期無可驗證比例」。

結果由 `python -m scripts.analyze` 以央行日匯率產生。[分析輸出](results.json) · [央行資料集]({results['source']})
"""


def main():
    results = analyze_default_order()
    report = json.dumps(results, indent=2, ensure_ascii=False, allow_nan=False)
    demo_guide = write_demo_guide(results)
    OUTPUT_PATH.write_text(report + "\n", encoding="utf-8")
    DEMO_PATH.write_text(demo_guide, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
