"""Spesifikasi grafik Plotly untuk UI web."""

import json
import math

import plotly.graph_objects as go
from plotly.utils import PlotlyJSONEncoder

from finance import cumulative_spending, month_label, rupiah

LIME = "#cbfa73"
VIOLET = "#9e77f9"
CYAN = "#59ddf1"
COLORS = [VIOLET, CYAN, "#ffad74", LIME, "#f38bd2", "#78a0ff", "#ffd677", "#b5b8d7"]
GRID = "#252338"
MUTED = "#a19cb8"


def chart_json(figure):
    return json.loads(json.dumps(figure.to_plotly_json(), cls=PlotlyJSONEncoder))


def short_number(value):
    absolute = abs(value)
    for scale, suffix in ((1_000_000_000_000, " T"), (1_000_000_000, " M"),
                          (1_000_000, " jt"), (1_000, " rb")):
        if absolute >= scale:
            return f"{value / scale:.1f}".rstrip("0").rstrip(".").replace(".", ",") + suffix
    return str(value)


def money_axis(values, *, nonnegative):
    low = 0 if nonnegative else min(0, min(values))
    high = max(0, max(values))
    if low == high:
        return {"tickmode": "array", "tickvals": [0], "ticktext": ["Rp 0"], "range": [-1, 4]}
    rough_step = max(1, (high - low) / 4)
    unit = 10 ** math.floor(math.log10(rough_step))
    step = int(next(multiplier * unit for multiplier in (1, 2, 2.5, 3, 5, 10)
                    if multiplier * unit >= rough_step))
    start = math.floor(low / step) * step
    end = math.ceil(high / step) * step
    ticks = list(range(start, end + step, step))
    return {
        "tickmode": "array", "tickvals": ticks,
        "ticktext": [f"Rp {short_number(value)}" for value in ticks],
        "range": [start, end * 1.05 if end > 0 else step * 0.23],
    }


def layout(figure, values, *, nonnegative=True, legend=False):
    figure.update_layout(
        template=None, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font={"family": "Plus Jakarta Sans, sans-serif", "color": MUTED, "size": 11},
        margin={"l": 63, "r": 12, "t": 10, "b": 33},
        showlegend=legend, hoverlabel={"bgcolor": "#222039", "bordercolor": "#3c3758",
                                       "font": {"color": "#f4f2ff", "size": 12}},
        legend={"orientation": "h", "y": 1.12, "x": 0},
        hovermode="x unified",
        xaxis={"showgrid": False, "fixedrange": True, "ticklen": 0, "automargin": True},
        yaxis={"showgrid": True, "gridcolor": GRID, "zerolinecolor": GRID, "fixedrange": True,
               "automargin": True, **money_axis(values, nonnegative=nonnegative)},
    )


def monthly_bars(frame):
    labels = [month_label(str(period), short=True).split()[0] for period in frame.index]
    full_labels = [month_label(str(period)) for period in frame.index]
    figure = go.Figure()
    for kind, color in (("Pendapatan", LIME), ("Pengeluaran", VIOLET)):
        values = frame[kind].astype(int).tolist()
        figure.add_bar(
            x=labels, y=values, name=kind, marker_color=color,
            customdata=[rupiah(value) for value in values],
            hovertemplate="%{customdata}",
        )
    layout(figure, frame.to_numpy().flatten().tolist())
    figure.update_layout(hovermode="closest", barmode="group", bargap=0.47, bargroupgap=0.14, barcornerradius=5)
    for trace in figure.data:
        trace.customdata = [[amount, label] for amount, label in zip(trace.customdata, full_labels)]
        trace.hovertemplate = "%{customdata[1]}<br>%{customdata[0]}"
    return chart_json(figure)


def donut(breakdown):
    labels, values = zip(*breakdown)
    figure = go.Figure(go.Pie(
        labels=labels, values=values, hole=0.76, sort=False, direction="clockwise",
        rotation=18, textinfo="none", marker={"colors": COLORS[:len(values)], "line": {"color": "#151322", "width": 3}},
        customdata=[rupiah(value) for value in values],
        hovertemplate="%{label}<br>%{customdata} (%{percent})<extra></extra>",
    ))
    figure.update_layout(
        template=None, showlegend=False, margin={"l": 4, "r": 4, "t": 4, "b": 4},
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        hoverlabel={"bgcolor": "#222039", "font": {"color": "#f4f2ff"}},
    )
    return chart_json(figure)


def daily_line(rows, month):
    values = cumulative_spending(rows, month).tolist()
    figure = go.Figure(go.Scatter(
        x=list(range(1, len(values) + 1)), y=values, name="Pengeluaran",
        mode="lines", line={"color": VIOLET, "width": 3, "shape": "hv"},
        fill="tozeroy", fillcolor="rgba(158,119,249,.16)",
        customdata=[rupiah(value) for value in values], hovertemplate="%{customdata}<extra></extra>",
    ))
    layout(figure, values)
    figure.update_xaxes(
        tickmode="array", tickvals=[1, 5, 10, 15, 20, 25, len(values)],
        hoverformat="d", range=[1, len(values)],
    )
    return chart_json(figure)


def forecast_line(data):
    labels = [month_label(period, short=True) for period in data["months"]]
    figure = go.Figure()
    for key, name, color, dash in (("base", "Dasar", VIOLET, "dot"), ("scenario", "Skenario", LIME, "solid")):
        values = data[key]
        figure.add_scatter(
            x=labels, y=values, name=name, mode="lines+markers",
            line={"color": color, "width": 3, "dash": dash}, marker={"size": 6},
            customdata=[rupiah(value) for value in values], hovertemplate="%{customdata}",
        )
    layout(figure, data["base"] + data["scenario"], nonnegative=False)
    figure.update_xaxes(tickmode="array", tickvals=labels[::2], tickangle=0)
    figure.update_layout(uirevision="forecast")
    return chart_json(figure)
