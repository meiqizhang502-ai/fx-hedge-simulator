import json
from pathlib import Path

import pytest

from scripts.analyze import analyze_default_order, write_demo_guide


def test_generated_analysis_and_demo_match_real_data():
    docs = Path(__file__).resolve().parents[1] / "docs"
    results = analyze_default_order()
    assert results == json.loads((docs / "results.json").read_text(encoding="utf-8"))
    assert write_demo_guide(results) == (docs / "DEMO.md").read_text(encoding="utf-8")
    assert results["minimum_hedge_ratio"] == 0.34

    periods = results["period_validation"]
    assert periods["minimum_hedge_ratio"] == 0.13
    assert periods["previous_training_metrics"]["loss_count"] == 85
    assert periods["training_metrics"]["loss_count"] == 79
    assert periods["validation_metrics"]["loss_count"] == 75
    assert periods["validation_metrics"]["worst5_mean"] == pytest.approx(-190097.3148)
    assert periods["validation_passes_limit"] is False

    decline = results["demo_cases"]["historical_decline"]
    assert decline["start_date"] == "2025-04-07"
    assert decline["end_date"] == "2025-07-07"
    assert decline["fx_return"] == pytest.approx(29.048 / 33.055 - 1)
    no_solution = results["demo_cases"]["no_solution"]
    assert no_solution["minimum_hedge_ratio"] is None
    assert no_solution["training_minimum_hedge_ratio"] is None
    assert no_solution["lowest_loss_share"] > results["order"]["loss_limit"]
