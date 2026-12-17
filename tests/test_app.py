import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src import settings


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


@pytest.fixture
def app():
    result = AppTest.from_file(str(APP_PATH)).run()
    assert not result.exception
    return result


def metric(app, label):
    return next(item.value for item in app.metric if item.label == label)


def button(app, label):
    return next(item for item in app.button if item.label == label)


def chart(app):
    return json.loads(app.get("plotly_chart")[0].proto.spec)


def test_default_metrics_and_chart_match_real_sample(app):
    assert app.slider(key="hedge_percent").value == 0
    assert metric(app, "歷史虧損占比") == "8.65%"
    assert metric(app, "最差 5% 平均損益") == "−NT$132,489"
    assert metric(app, "最低達標避險比例") == "34%"
    assert metric(app, "接單估算利潤") == "NT$100,000"
    assert metric(app, "損益兩平匯率（TWD/USD）") == "31.0000"
    assert metric(app, "目前鎖匯金額") == "US$0.00"
    assert any("2,415 筆有效情境" in text.value for text in app.markdown)
    assert app.warning

    spec = chart(app)
    curve, minimum, current = spec["data"]
    assert curve["x"] == [percent / 100 for percent in range(101)]
    assert curve["y"][0] == pytest.approx(209 / 2415)
    assert len(curve["customdata"]) == 101
    assert "最差 5% 平均損益" in curve["hovertemplate"]
    assert spec["layout"]["shapes"][0]["y0"] == 0.05
    assert spec["layout"]["shapes"][0]["line"]["dash"] == "dash"
    assert minimum["x"] == [0.34]
    assert current["x"] == [0]


def test_slider_and_apply_update_results_and_real_scenario(app):
    assert app.selectbox(key="scenario_index").options[0].startswith("2025-04-07 至 2025-07-07")
    assert any("2025-07-06" in item.value for item in app.markdown)
    app.selectbox(key="scenario_index").select_index(1).run()
    assert any("2025-04-08 的" in item.value for item in app.markdown)
    assert metric(app, "不避險損益") == metric(app, "目前避險損益（0%）")

    app.slider(key="hedge_percent").set_value(50).run()
    assert metric(app, "歷史虧損占比") == "3.64%"
    assert metric(app, "最差 5% 平均損益") == "−NT$36,244"
    assert metric(app, "目前鎖匯金額") == "US$50,000.00"
    assert metric(app, "目前避險損益（50%）") != metric(app, "不避險損益")
    assert chart(app)["data"][-1]["x"] == [0.5]
    assert app.success

    app.slider(key="hedge_percent").set_value(100).run()
    assert metric(app, "歷史虧損占比") == "0.00%"
    assert metric(app, "最差 5% 平均損益") == "NT$60,000"
    assert metric(app, "目前避險損益（100%）") == "NT$60,000"

    button(app, "套用最低達標比例").click().run()
    assert app.slider(key="hedge_percent").value == 34
    assert metric(app, "歷史虧損占比") == "4.93%"
    assert not app.exception


def test_worse_quote_and_threshold_update_feasibility(app):
    app.number_input(key="forward_rate").set_value(31.2).run()
    minimum = metric(app, "最低達標避險比例")
    assert minimum.endswith("%") and int(minimum.rstrip("%")) > 34

    app.number_input(key="forward_rate").set_value(30.8).run()
    assert metric(app, "最低達標避險比例") == "無解"
    assert app.error[0].value == "在目前訂單條件與報價下，無可行比例"
    assert button(app, "套用最低達標比例").disabled
    spec = chart(app)
    assert [trace["name"] for trace in spec["data"]] == ["歷史虧損占比", "目前選擇"]
    assert spec["data"][0]["y"][-1] == 1

    app.number_input(key="loss_limit_percent").set_value(10.0).run()
    assert chart(app)["layout"]["shapes"][0]["y0"] == 0.1
    assert metric(app, "最低達標避險比例") == "0%"
    assert not button(app, "套用最低達標比例").disabled
    assert app.success
    assert not app.exception


def test_reset_restores_every_input_and_scenario(app):
    changes = {"usd_amount": 99_000.0, "twd_cost": 2_950_000.0, "spot": 31.9,
               "forward_rate": 31.3, "loss_limit_percent": 7.0}
    for key, value in changes.items():
        app.number_input(key=key).set_value(value)
    app.slider(key="hedge_percent").set_value(60)
    app.selectbox(key="scenario_index").select_index(2)
    app.run()
    assert metric(app, "接單估算利潤") == "NT$208,100"

    button(app, "載入預設案例").click().run()
    assert [item.value for item in app.number_input] == [100_000.0, 3_100_000.0, 32.0, 31.6, 5.0]
    assert app.slider(key="hedge_percent").value == 0
    assert app.selectbox(key="scenario_index").value == 0
    assert metric(app, "最低達標避險比例") == "34%"
    assert not app.exception


@pytest.mark.parametrize("content", [None, "date,unknown\n2024-01-01,32\n"])
def test_unavailable_data_shows_friendly_error_without_metrics(monkeypatch, tmp_path, content):
    path = tmp_path / "test_rates.csv"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    monkeypatch.setattr(settings, "DATA_PATH", path)

    app = AppTest.from_file(str(APP_PATH)).run()

    assert not app.exception
    assert "README" in app.error[0].value
    assert not app.metric
    assert not app.get("plotly_chart")


def test_split_validation_metrics_are_distinct_and_independent_of_hedge_slider(app):
    expected = "| 前期 | 4.72%（79 筆） | −NT$19,717 |"
    later = "| 後期 | 11.06%（75 筆） | −NT$190,097 |"
    assert metric(app, "最低達標避險比例") == "34%"
    assert any("前期最低達標避險比例為 13%" in element.value for element in app.markdown)
    assert any("1,673 筆" in element.value and "678 筆" in element.value for element in app.markdown)
    assert any(expected in element.value and later in element.value for element in app.markdown)
    assert any("後期使用固定 13%，超過 5.00%" in element.value for element in app.warning)

    app.slider(key="hedge_percent").set_value(50).run()
    assert not app.exception
    assert metric(app, "歷史虧損占比") == "3.64%"
    assert any(expected in element.value and later in element.value for element in app.markdown)


def test_split_validation_no_solution_and_reset(app):
    app.number_input(key="forward_rate").set_value(30.8).run()
    assert not app.exception
    assert any("後期無可驗證比例" in element.value for element in app.info)
    assert not any("| 後期 |" in element.value for element in app.markdown)

    button(app, "載入預設案例").click().run()
    assert any("11.06%" in element.value for element in app.markdown)
    assert not any("後期無可驗證比例" in element.value for element in app.info)
