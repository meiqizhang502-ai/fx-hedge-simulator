"""出口商匯率避險模擬器的 Streamlit 介面。"""

import streamlit as st

from src.charts import build_risk_chart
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
    DEFAULT_HEDGE_RATIO,
    DEFAULT_LOSS_LIMIT,
    DEFAULT_SPOT,
    DEFAULT_TWD_COST,
    DEFAULT_USD_AMOUNT,
    HORIZON_DAYS,
    PERIOD_END,
    PERIOD_START,
    SOURCE_URL,
)


TITLE = "訂單有賺，收款還會虧嗎？"
NO_SOLUTION = "在目前訂單條件與報價下，無可行比例"
DEFAULTS = {
    "usd_amount": float(DEFAULT_USD_AMOUNT),
    "twd_cost": float(DEFAULT_TWD_COST),
    "spot": DEFAULT_SPOT,
    "forward_rate": DEFAULT_FORWARD_RATE,
    "loss_limit_percent": DEFAULT_LOSS_LIMIT * 100,
    "hedge_percent": round(DEFAULT_HEDGE_RATIO * 100),
    "scenario_index": 0,
}


def reset_order():
    st.session_state.update(DEFAULTS)


def apply_hedge(percent):
    st.session_state["hedge_percent"] = percent


@st.cache_data(show_spinner=False)
def load_history(path, modified_ns, size):
    # 檔案修改時間與大小納入快取鍵，更新 CSV 後會重新讀取。
    rates = load_daily_rates(path)
    rates = rates.loc[rates["date"].between(PERIOD_START, PERIOD_END)].reset_index(drop=True)
    scenarios = build_scenarios(rates, horizon_days=HORIZON_DAYS)
    return rates, rank_scenarios(scenarios), split_validation_scenarios(scenarios)


@st.cache_data(show_spinner=False)
def evaluate_order(usd_amount, twd_cost, forward_rate, spot, fx_returns):
    receipt_rates = simulate_receipt_rates(spot, fx_returns)
    sweep = sweep_hedge_ratios(usd_amount, twd_cost, forward_rate, receipt_rates)
    return receipt_rates, sweep


evaluate_periods = st.cache_data(show_spinner=False)(validate_fixed_hedge)


def format_money(amount, currency="NT$", decimals=0):
    sign = "−" if amount < 0 else ""
    return f"{sign}{currency}{abs(amount):,.{decimals}f}"


def render_risk_summary(usd_amount, twd_cost, spot, hedge_ratio, current, baseline, minimum):
    with st.container(horizontal=True):
        st.metric("接單估算利潤", format_money(usd_amount * spot - twd_cost))
        st.metric("損益兩平匯率（TWD/USD）", f"{twd_cost / usd_amount:,.4f}")
        st.metric("目前鎖匯金額", format_money(usd_amount * hedge_ratio, "US$", 2))

    with st.container(horizontal=True):
        st.metric(
            "歷史虧損占比", f"{current['loss_share']:.2%}", border=True,
            delta=f"0% 避險為 {baseline['loss_share']:.2%}",
            delta_color="off", delta_arrow="off",
        )
        st.metric(
            "最差 5% 平均損益", format_money(current["worst5_mean"]), border=True,
            delta=f"0% 避險為 {format_money(baseline['worst5_mean'])}",
            delta_color="off", delta_arrow="off",
        )
        st.metric(
            "最低達標避險比例", "無解" if minimum is None else f"{minimum:.0%}",
            border=True,
            delta=None if minimum is None else format_money(usd_amount * minimum, "US$", 2),
            delta_color="off", delta_arrow="off",
        )


def render_scenario(scenarios, receipt_rates, usd_amount, twd_cost, forward_rate, hedge_ratio):
    with st.expander("打開一筆歷史情境"):
        st.caption("預設選取歷史匯率跌幅最大的一筆。跌幅相同時，較早的起點排在前面。")
        labels = [
            f"{row.start_date.date()} 至 {row.end_date.date()}（{row.fx_return:+.2%}）"
            for row in scenarios.itertuples(index=False)
        ]
        selected = st.selectbox(
            "歷史情境", range(len(scenarios)), format_func=labels.__getitem__,
            key="scenario_index",
        )
        row = scenarios.iloc[selected]
        receipt_rate = receipt_rates[selected]
        unhedged = calculate_profit(usd_amount, twd_cost, forward_rate, 0, [receipt_rate])[0]
        hedged = calculate_profit(usd_amount, twd_cost, forward_rate, hedge_ratio, [receipt_rate])[0]
        st.markdown(
            f"**歷史報價**　{row.start_date.date()} 的 {row.start_rate:.3f} 到 "
            f"{row.end_date.date()} 的 {row.end_rate:.3f} TWD/USD，變動 **{row.fx_return:+.2%}**。\n\n"
            f"**理論到期日**　{row.target_date.date()}　　**實際配對日**　{row.end_date.date()}"
        )
        with st.container(horizontal=True):
            st.metric("模擬收款匯率（TWD/USD）", f"{receipt_rate:.4f}")
            st.metric("不避險損益", format_money(unhedged))
            st.metric(f"目前避險損益（{hedge_ratio:.0%}）", format_money(hedged))


def render_method(rates, current):
    with st.expander("資料來源與方法"):
        st.markdown(f"""
樣本涵蓋 **{rates['date'].min().date()} 至 {rates['date'].max().date()}**，共 **{len(rates):,} 筆日匯率**、
**{current['scenario_count']:,} 筆有效情境**。匯率單位為每美元可換的新臺幣金額。
資料為中央銀行公布的銀行間市場新臺幣對美元收盤匯率，原始報價由台北外匯經紀股份有限公司提供。
[政府資料集]({SOURCE_URL}) · [政府資料開放授權條款第 1 版](https://data.gov.tw/license)

- **到期日**　接單日期加 {HORIZON_DAYS} 個日曆天，採到期當日或之後第一筆實際報價。樣本尾端無到期報價的起點予以排除。
- **模擬收款匯率**　接單匯率 × 歷史期末匯率 ÷ 歷史期初匯率。
- **訂單損益**　美元貨款 ×〔避險比例 × 假設鎖匯報價 ＋（1 − 避險比例）× 模擬收款匯率〕− 固定台幣成本。
- **風險指標**　虧損筆數除以全部情境數。損益在零附近的 NT${ZERO_PROFIT_TOLERANCE_TWD:.7f} 容差視為打平。
  最差 5% 以情境數乘 5% 後向上取整，本樣本取 **{current['worst5_count']} 筆**損益最低的情境。
- **模型假設**　報價是使用者設定的假設鎖匯價格。假設成本固定、貨款如期收到，未估計手續費、授信條件或提前與延後收款。
  各歷史情境的日期可能重疊，指標反映指定條件在歷史樣本中的表現。
""")


def render_period_validation(periods, usd_amount, twd_cost, forward_rate, spot, loss_limit):
    training, validation = periods
    with st.expander("分期歷史情境檢查"):
        st.markdown(
            f"前期 **2016–2022 年**有 **{len(training):,} 筆**情境，用來選最低達標比例。"
            f"後期 **2023–2025 年**有 **{len(validation):,} 筆**情境，只套用前期選出的固定比例。"
        )
        st.caption("兩段都排除跨期情境。此處沿用目前的訂單與門檻，後期始終使用前期選出的比例。")
        if training.empty or validation.empty:
            st.info("分期資料不足，請依 README 重新產生完整的歷史資料。")
            return

        result = evaluate_periods(
            usd_amount, twd_cost, forward_rate, spot, loss_limit,
            training["fx_return"], validation["fx_return"],
        )
        minimum = result["minimum_hedge_ratio"]
        if minimum is None:
            st.info("前期未找到達標的避險比例，後期無可驗證比例。")
            return

        st.markdown(f"**前期最低達標避險比例為 {minimum:.0%}**，後期固定使用 **{minimum:.0%}**。")
        rows = [
            "| 期間 | 歷史虧損占比 | 最差 5% 平均損益 |",
            "|---|---:|---:|",
        ]
        for label, metrics in (
            ("前期", result["training_metrics"]),
            ("後期", result["validation_metrics"]),
        ):
            rows.append(
                f"| {label} | {metrics['loss_share']:.2%}（{metrics['loss_count']:,} 筆） | "
                f"{format_money(metrics['worst5_mean'])} |"
            )
        st.markdown("\n".join(rows))
        if result["validation_passes_limit"]:
            st.success(f"後期使用固定 {minimum:.0%}，符合 {loss_limit:.2%} 的歷史虧損門檻。")
        else:
            st.warning(f"後期使用固定 {minimum:.0%}，超過 {loss_limit:.2%} 的歷史虧損門檻。")
        st.caption("90 天歷史視窗可能重疊，同一段市場波動可能出現在多筆情境中。")


def main():
    st.set_page_config(page_title=TITLE, layout="wide", initial_sidebar_state="auto")
    for key, value in DEFAULTS.items():
        st.session_state.setdefault(key, value)

    st.title(TITLE)
    st.write("試算美元訂單在 90 天後收款時，鎖匯多少才能符合公司的虧損門檻。")

    try:
        file_stat = DATA_PATH.stat()
        rates, scenarios, periods = load_history(DATA_PATH, file_stat.st_mtime_ns, file_stat.st_size)
    except FileNotFoundError:
        st.error("找不到歷史匯率資料。請依 README 重建 data/processed/fx_daily.csv 後重新整理。")
        return
    except (OSError, ValueError):
        st.error("無法讀取歷史匯率或建立有效情境。請依 README 重新產生資料後再試。")
        return

    with st.sidebar:
        st.header("訂單設定")
        st.button("載入預設案例", on_click=reset_order, width="stretch")
        usd_amount = st.number_input(
            "美元貨款（USD）", min_value=0.01, step=1000.0, format="%.2f", key="usd_amount",
        )
        twd_cost = st.number_input(
            "固定台幣成本（TWD）", min_value=0.0, step=10_000.0, format="%.2f", key="twd_cost",
        )
        spot = st.number_input(
            "接單即期匯率（TWD/USD）", min_value=0.001, step=0.1, format="%.3f", key="spot",
        )
        forward_rate = st.number_input(
            "假設鎖匯報價（TWD/USD）", min_value=0.001, step=0.1, format="%.3f", key="forward_rate",
        )
        loss_limit_percent = st.number_input(
            "可接受歷史虧損占比（%）", min_value=0.0, max_value=100.0, step=0.1,
            format="%.2f", key="loss_limit_percent",
        )
        hedge_percent = st.slider("避險比例", 0, 100, step=1, format="%d%%", key="hedge_percent")

    try:
        loss_limit = loss_limit_percent / 100
        receipt_rates, sweep = evaluate_order(usd_amount, twd_cost, forward_rate, spot, scenarios["fx_return"])
    except (TypeError, ValueError):
        st.error("請檢查並填寫有效的貨款、成本、匯率和虧損門檻。")
        return

    current = sweep[hedge_percent]
    minimum = find_minimum_hedge(sweep, loss_limit)
    minimum_index = None if minimum is None else round(minimum * 100)
    st.sidebar.button(
        "套用最低達標比例", type="primary", on_click=apply_hedge, args=(minimum_index,),
        disabled=minimum_index is None, width="stretch",
    )

    render_risk_summary(usd_amount, twd_cost, spot, current["hedge_ratio"], current, sweep[0], minimum)
    if minimum is None:
        st.error(NO_SOLUTION)
    elif current["loss_share"] <= loss_limit:
        st.success(f"目前避險比例符合 {loss_limit:.2%} 的歷史虧損門檻。")
    else:
        st.warning(f"目前歷史虧損占比高於 {loss_limit:.2%} 的門檻。")

    st.subheader("避險比例與歷史虧損占比")
    st.plotly_chart(
        build_risk_chart(sweep, loss_limit, hedge_percent, minimum_index),
        width="stretch", config={"displaylogo": False, "scrollZoom": False},
        alt="從 0% 到 100% 的避險比例與歷史虧損占比，含風險門檻及選取標記。",
    )
    st.caption("圖中連線只連接每個已計算的整數百分點。")
    render_scenario(scenarios, receipt_rates, usd_amount, twd_cost, forward_rate, current["hedge_ratio"])
    render_period_validation(periods, usd_amount, twd_cost, forward_rate, spot, loss_limit)
    render_method(rates, current)


if __name__ == "__main__":
    main()
