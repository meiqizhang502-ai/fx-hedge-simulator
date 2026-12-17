import numpy as np
import pytest

from src.model import (
    ZERO_PROFIT_TOLERANCE_TWD,
    calculate_metrics,
    calculate_profit,
    find_minimum_hedge,
    simulate_receipt_rates,
    sweep_hedge_ratios,
    validate_fixed_hedge,
)


def test_simulated_receipt_rates_apply_relative_fx_changes():
    assert simulate_receipt_rates(32, [-0.04, 0, 0.05]) == pytest.approx([30.72, 32, 33.60])


@pytest.mark.parametrize(("hedge_ratio", "expected"), [
    (0, -50_000), (0.5, 5_000), (1, 60_000),
])
def test_order_profit_matches_hand_calculation(hedge_ratio, expected):
    profits = calculate_profit(100_000, 3_100_000, 31.60, hedge_ratio, [30.50])
    assert profits.tolist() == pytest.approx([expected])


def test_estimated_profit_at_order_date_spot():
    assert calculate_profit(100_000, 3_100_000, 31.60, 0, [32])[0] == 100_000


@pytest.mark.parametrize(("hedge_ratio", "forward_rate", "receipt_rates"), [
    (0, 31.60, [31]),
    (1, 31, [30, 31, 32]),
])
def test_break_even_is_not_a_loss(hedge_ratio, forward_rate, receipt_rates):
    profits = calculate_profit(100_000, 3_100_000, forward_rate, hedge_ratio, receipt_rates)
    assert calculate_metrics(profits)["loss_share"] == 0


def test_unhedged_ignores_forward_rate_and_full_hedge_ignores_receipt_rates():
    baseline = calculate_profit(100_000, 3_100_000, 32, 0, [30, 31, 32])
    np.testing.assert_array_equal(
        baseline, calculate_profit(100_000, 3_100_000, 29, 0, [30, 31, 32])
    )
    locked = calculate_profit(100_000, 3_100_000, 32, 1, [30, 31, 32])
    np.testing.assert_array_equal(
        locked, calculate_profit(100_000, 3_100_000, 32, 1, [33, 35, 36])
    )


@pytest.mark.parametrize(("rates", "forward_rate", "loss_limit", "expected"), [
    ([30, 32], 32, 0, 0.50),
    ([32, 33], 30, 0, 0.00),
    ([30, 30.5], 30.8, 0.05, None),
    ([30, 32], 31, 0, 1.00),
    ([30, 32], 31, 0.50, 0.00),
])
def test_minimum_hedge_handles_boundaries_and_no_solution(rates, forward_rate, loss_limit, expected):
    sweep = sweep_hedge_ratios(100_000, 3_100_000, forward_rate, rates)
    assert find_minimum_hedge(sweep, loss_limit) == expected


def test_sweep_visits_every_percentage_even_when_full_hedge_is_worse():
    sweep = sweep_hedge_ratios(100_000, 3_100_000, 30, [32, 33])
    assert [row["hedge_ratio"] for row in sweep] == [percent / 100 for percent in range(101)]
    assert sweep[0]["loss_share"] == 0
    assert sweep[-1]["loss_share"] == 1
    assert find_minimum_hedge(sweep, 0) == 0


def test_loss_limit_uses_unrounded_share():
    sweep = sweep_hedge_ratios(100_000, 3_100_000, 32, [30] + [32] * 999)
    assert sweep[0]["loss_share"] == 0.001
    assert round(100 * 0.00099, 2) == round(100 * sweep[0]["loss_share"], 2)
    assert find_minimum_hedge(sweep, 0.00099) == 0.50


def test_loss_share_and_worst_five_percent_metrics():
    assert calculate_metrics([-20, -10, 0, 10, 20]) == {
        "scenario_count": 5,
        "loss_count": 2,
        "loss_share": 0.4,
        "worst5_count": 1,
        "worst5_mean": -20,
    }
    metrics = calculate_metrics(list(reversed(range(-10, 11))))
    assert metrics["worst5_count"] == 2
    assert metrics["worst5_mean"] == pytest.approx(-9.5)
    assert calculate_metrics([10, 20])["worst5_mean"] == 10


def test_only_floating_point_near_zero_is_treated_as_break_even():
    tolerance = ZERO_PROFIT_TOLERANCE_TWD
    near_zero_profit = calculate_profit(0.1, 0.07, 0.70, 0, [0.70])[0]
    assert -tolerance < near_zero_profit < 0
    assert calculate_metrics([near_zero_profit, -tolerance, 0])["loss_count"] == 0
    metrics = calculate_metrics([-2 * tolerance, -tolerance, 0, 0.01])
    assert metrics["loss_count"] == 1
    assert metrics["worst5_mean"] == -2 * tolerance
    assert calculate_profit(1, 31, 32, 0, [30.995])[0] == pytest.approx(-0.005)


def test_worst_five_percent_mean_handles_large_finite_values():
    max_float = np.finfo(float).max
    metrics = calculate_metrics([-max_float] * 21)
    assert metrics["worst5_count"] == 2
    assert metrics["worst5_mean"] == -max_float


@pytest.mark.parametrize("values", [[], [np.nan], [np.inf], [[1]], [1j]])
def test_rejects_invalid_scenario_arrays(values):
    with pytest.raises(ValueError):
        calculate_metrics(values)
    with pytest.raises(ValueError):
        calculate_profit(1, 0, 31, 0, values)
    with pytest.raises(ValueError):
        simulate_receipt_rates(32, values)


@pytest.mark.parametrize(("spot", "changes"), [(0, [0]), (np.inf, [0]), (32, [-1]), (32, [-1.1])])
def test_rejects_invalid_spot_or_fx_change(spot, changes):
    with pytest.raises(ValueError):
        simulate_receipt_rates(spot, changes)


@pytest.mark.parametrize("inputs", [
    (0, 0, 31, 0, [30]),
    (np.nan, 0, 31, 0, [30]),
    (1, -1, 31, 0, [30]),
    (1, np.inf, 31, 0, [30]),
    (1, 0, 0, 0, [30]),
    (1, 0, np.inf, 0, [30]),
    (1, 0, 31, -0.01, [30]),
    (1, 0, 31, 1.01, [30]),
    (1, 0, 31, np.nan, [30]),
    (1, 0, 31, 0, [0]),
])
def test_rejects_invalid_order_inputs(inputs):
    with pytest.raises(ValueError):
        calculate_profit(*inputs)


@pytest.mark.parametrize("limit", [-0.01, 1.01, np.nan, np.inf])
def test_rejects_invalid_loss_limit(limit):
    with pytest.raises(ValueError):
        find_minimum_hedge([], limit)


def test_split_validation_uses_training_ratio_even_when_validation_fails():
    check = validate_fixed_hedge(
        100_000, 3_100_000, 32, 32, 0,
        [30 / 32 - 1, 0], [29 / 32 - 1, 0],
    )

    assert check["minimum_hedge_ratio"] == 0.50
    assert check["previous_training_metrics"]["loss_share"] == 0.5
    assert check["training_metrics"]["loss_share"] == 0
    assert check["validation_metrics"]["loss_share"] == 0.5
    assert check["validation_metrics"]["worst5_mean"] == pytest.approx(-50_000)
    assert check["validation_passes_limit"] is False


def test_split_validation_reports_no_metrics_when_training_has_no_solution():
    check = validate_fixed_hedge(100_000, 3_100_000, 30.8, 32, 0.05, [30 / 32 - 1], [0.1])

    assert check == {
        "minimum_hedge_ratio": None,
        "training_metrics": None,
        "previous_training_metrics": None,
        "validation_metrics": None,
        "validation_passes_limit": None,
    }
