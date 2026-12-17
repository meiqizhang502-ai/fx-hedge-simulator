"""外匯避險模型。匯率為 TWD/USD，金額損益為 TWD，比例介於 0 和 1。"""

from math import isfinite
from numbers import Real

import numpy as np


ZERO_PROFIT_TOLERANCE_TWD = 1e-7


def _finite_number(value, name):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a finite number.")
    try:
        converted = float(value)
    except OverflowError as error:
        raise ValueError(f"{name} must be a finite number.") from error
    if not isfinite(converted):
        raise ValueError(f"{name} must be a finite number.")
    return converted


def _finite_array(values, name):
    try:
        array = np.asarray(values)
        if np.iscomplexobj(array):
            raise ValueError("Complex values are unsupported.")
        array = array.astype(float, copy=False)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError(f"{name} must contain numeric values.") from error
    if array.ndim != 1 or array.size == 0 or not np.isfinite(array).all():
        raise ValueError(f"{name} must be a nonempty one-dimensional array of finite values.")
    return array


def _proportion(value, name):
    value = _finite_number(value, name)
    if not 0 <= value <= 1:
        raise ValueError(f"{name} must be between 0 and 1.")
    return value


def simulate_receipt_rates(spot, fx_returns):
    """將每筆歷史匯率變動率套用在接單即期匯率。"""
    spot = _finite_number(spot, "spot")
    changes = _finite_array(fx_returns, "fx_returns")
    if spot <= 0 or np.any(changes <= -1):
        raise ValueError("spot must be positive and all fx_returns must be greater than -1.")
    with np.errstate(over="ignore", under="ignore"):
        rates = spot * (1 + changes)
    if not np.isfinite(rates).all() or np.any(rates <= 0):
        raise ValueError("Simulated receipt rates must be finite and positive.")
    return rates


def calculate_profit(usd_amount, twd_cost, forward_rate, hedge_ratio, receipt_rates):
    """回傳各收款情境的台幣損益，保留未取整數值。"""
    usd_amount = _finite_number(usd_amount, "usd_amount")
    twd_cost = _finite_number(twd_cost, "twd_cost")
    forward_rate = _finite_number(forward_rate, "forward_rate")
    hedge_ratio = _proportion(hedge_ratio, "hedge_ratio")
    receipt_rates = _finite_array(receipt_rates, "receipt_rates")
    if usd_amount <= 0 or forward_rate <= 0 or np.any(receipt_rates <= 0):
        raise ValueError("usd_amount, forward_rate and receipt_rates must be positive.")
    if twd_cost < 0:
        raise ValueError("twd_cost must be nonnegative.")

    with np.errstate(over="ignore"):
        effective_rate = hedge_ratio * forward_rate + (1 - hedge_ratio) * receipt_rates
        profits = usd_amount * effective_rate - twd_cost
    if not np.isfinite(profits).all():
        raise ValueError("Calculated profits must be finite.")
    return profits


def calculate_metrics(profits):
    """計算歷史虧損占比及最差 ceil(N/20) 筆損益的平均值。"""
    profits = _finite_array(profits, "profits")
    scenario_count = profits.size
    loss_count = int(np.count_nonzero(profits < -ZERO_PROFIT_TOLERANCE_TWD))
    # 整數運算等同 ceil(0.05 * N)，且非空樣本至少取一筆。
    worst5_count = (scenario_count + 19) // 20
    worst_profits = np.sort(profits)[:worst5_count]
    # 先縮放至 [-1, 1] 再取平均，可避免有限的大額損益相加時溢位。
    scale = np.max(np.abs(worst_profits))
    worst5_mean = 0.0 if scale == 0 else float(scale * np.mean(worst_profits / scale))
    return {
        "scenario_count": scenario_count,
        "loss_count": loss_count,
        "loss_share": loss_count / scenario_count,
        "worst5_count": worst5_count,
        "worst5_mean": worst5_mean,
    }


def sweep_hedge_ratios(usd_amount, twd_cost, forward_rate, receipt_rates):
    """逐一計算從 0% 到 100% 的各個整數百分點。"""
    sweep = []
    for percent in range(101):
        ratio = percent / 100
        profits = calculate_profit(usd_amount, twd_cost, forward_rate, ratio, receipt_rates)
        sweep.append({"hedge_ratio": ratio, **calculate_metrics(profits)})
    return sweep


def find_minimum_hedge(sweep, loss_limit):
    """回傳符合虧損門檻的最低避險比例。無可行比例時回傳 None。"""
    loss_limit = _proportion(loss_limit, "loss_limit")
    return min(
        (row["hedge_ratio"] for row in sweep if row["loss_share"] <= loss_limit),
        default=None,
    )


def validate_fixed_hedge(usd_amount, twd_cost, forward_rate, spot, loss_limit,
                         training_returns, validation_returns):
    """只從前期選比例，並用同一比例評估後期的歷史情境。"""
    training_rates = simulate_receipt_rates(spot, training_returns)
    sweep = sweep_hedge_ratios(usd_amount, twd_cost, forward_rate, training_rates)
    minimum = find_minimum_hedge(sweep, loss_limit)
    if minimum is None:
        return {
            "minimum_hedge_ratio": None,
            "training_metrics": None,
            "previous_training_metrics": None,
            "validation_metrics": None,
            "validation_passes_limit": None,
        }

    index = round(minimum * 100)
    validation_rates = simulate_receipt_rates(spot, validation_returns)
    validation_profits = calculate_profit(usd_amount, twd_cost, forward_rate, minimum, validation_rates)
    validation_metrics = calculate_metrics(validation_profits)
    return {
        "minimum_hedge_ratio": minimum,
        "training_metrics": sweep[index],
        "previous_training_metrics": sweep[index - 1] if index > 0 else None,
        "validation_metrics": validation_metrics,
        "validation_passes_limit": validation_metrics["loss_share"] <= loss_limit,
    }
