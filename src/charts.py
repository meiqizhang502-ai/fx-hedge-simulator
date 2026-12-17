"""建立避險比例與歷史虧損占比的 Plotly 圖表。"""

import plotly.graph_objects as go


HOVER = (
    "避險比例 %{x:.0%}<br>"
    "歷史虧損占比 %{y:.2%}<br>"
    "最差 5% 平均損益 NT$%{customdata:,.0f}"
    "<extra>%{fullData.name}</extra>"
)


def build_risk_chart(sweep, loss_limit, current_index, minimum_index):
    """最多標記兩個已計算點，並保留所有 101 個整數百分點。"""
    loss_shares = [row["loss_share"] for row in sweep]
    fig = go.Figure(go.Scatter(
        x=[row["hedge_ratio"] for row in sweep],
        y=loss_shares,
        customdata=[row["worst5_mean"] for row in sweep],
        name="歷史虧損占比",
        mode="lines+markers",
        line={"color": "#00867A", "width": 2.5},
        marker={"size": 4},
        hovertemplate=HOVER,
    ))
    fig.add_hline(
        y=loss_limit, line_color="#B86B17", line_dash="dash", line_width=2,
        name=f"虧損門檻 {loss_limit:.2%}", showlegend=True,
    )
    if minimum_index is not None:
        _add_marker(fig, sweep[minimum_index], "最低達標", "diamond-open", "#B86B17", 17)
    _add_marker(fig, sweep[current_index], "目前選擇", "circle", "#376BCE", 9)

    fig.update_layout(
        height=356,
        margin={"l": 12, "r": 12, "t": 12, "b": 12},
        legend={"orientation": "h", "x": 0, "y": -0.24},
        hovermode="closest",
    )
    fig.update_xaxes(title="避險比例", tickformat=".0%", dtick=0.2, range=[-0.025, 1.025])
    upper = max(max(loss_shares), loss_limit, 0.05)
    fig.update_yaxes(
        title="歷史虧損占比", tickformat=".0%", nticks=6, range=[-0.035 * upper, 1.10 * upper],
    )
    return fig


def _add_marker(fig, row, name, symbol, color, size):
    fig.add_scatter(
        x=[row["hedge_ratio"]], y=[row["loss_share"]],
        customdata=[row["worst5_mean"]],
        name=name, mode="markers",
        marker={"color": color, "symbol": symbol, "size": size, "line": {"width": 2}},
        hovertemplate=HOVER,
    )
