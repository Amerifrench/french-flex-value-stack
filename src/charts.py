"""Charts written to results/ as standalone HTML (open in any browser). Called by run.py."""

import os

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

BLUE, ORANGE = "#2a78d6", "#eb6834"  # categorical slots 1 and 2, colour-blind safe
LAYOUT = dict(template="plotly_white", font=dict(family="Helvetica, Arial, sans-serif", size=13),
              hovermode="x unified", legend=dict(orientation="h", y=1.08, x=0))


def afrr_frontier(sweep: pd.DataFrame, path: str) -> None:
    """Stacked bars: arbitrage + aFRR revenue for each share of battery power reserved for aFRR."""
    x = [f"{s:.0%}" for s in sweep["share"]]
    fig = go.Figure([
        go.Bar(x=x, y=sweep["arbitrage_eur"], name="Day-ahead arbitrage", marker_color=BLUE),
        go.Bar(x=x, y=sweep["afrr_eur"], name="aFRR capacity", marker_color=ORANGE,
               text=[f"{t:.0f} €" for t in sweep["total_eur"]], textposition="outside"),
    ])
    fig.update_layout(**LAYOUT, barmode="stack", bargap=0.35, legend_traceorder="normal",
                      title="Home battery (10 kWh / 5 kW), 2025: revenue vs share of power reserved for aFRR",
                      xaxis_title="Share of battery power reserved for aFRR", yaxis_title="EUR / year")
    fig.write_html(path, include_plotlyjs="cdn")


def ev_profile(ev: dict, df: pd.DataFrame, path: str) -> None:
    """Two panels on one hour axis: average charging power (naive vs smart) and average day-ahead price."""
    order = list(range(12, 24)) + list(range(12))  # noon to noon, so the night session is contiguous
    hours = [f"{h:02d}:00" for h in order]
    price = df["da_eur_mwh"].groupby(df.index.hour).mean()
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08, row_heights=[0.6, 0.4])
    fig.add_trace(go.Bar(x=hours, y=ev["profile_naive_kw"][order], name="Naive (charge on plug-in)",
                         marker_color=ORANGE), row=1, col=1)
    fig.add_trace(go.Bar(x=hours, y=ev["profile_smart_kw"][order], name="Smart (cheapest hours)",
                         marker_color=BLUE), row=1, col=1)
    fig.add_trace(go.Scatter(x=hours, y=price[order], name="Avg day-ahead price", mode="lines+markers",
                             line=dict(color="#52514e", width=2), marker=dict(size=8)), row=2, col=1)
    fig.update_layout(**LAYOUT, barmode="group", bargap=0.25, height=650,
                      title="EV smart charging, 2025: average charging power by hour (plugged 19:00-07:00)")
    fig.update_yaxes(title_text="Avg kW", row=1, col=1)
    fig.update_yaxes(title_text="EUR/MWh", row=2, col=1)
    fig.write_html(path, include_plotlyjs="cdn")


def write_all(sweep: pd.DataFrame | None, ev: dict, df: pd.DataFrame, out_dir: str = "results") -> None:
    os.makedirs(out_dir, exist_ok=True)
    if sweep is not None:
        afrr_frontier(sweep, os.path.join(out_dir, "afrr_frontier.html"))
    ev_profile(ev, df, os.path.join(out_dir, "ev_profile.html"))
