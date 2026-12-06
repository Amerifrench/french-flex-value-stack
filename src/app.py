"""European day-ahead dashboard: prices, spreads, negative hours and home-battery arbitrage value by zone.

Run: streamlit run src/app.py
"""

import pandas as pd
import plotly.express as px
import streamlit as st

import config
import data
import models

st.set_page_config(page_title="European flex value", layout="wide")
st.title("European day-ahead markets: where is flexibility worth the most?")


@st.cache_data(show_spinner="Loading prices...")
def load_prices(year: int, zones: tuple, synthetic: bool) -> pd.DataFrame:
    """One column per zone, hourly, EUR/MWh, Europe/Paris time."""
    if synthetic:
        return pd.DataFrame({z: data.synthetic_prices(year, seed=i)["da_eur_mwh"] for i, z in enumerate(zones)})
    return pd.DataFrame({z: data.load_day_ahead(year, z) for z in zones})


@st.cache_data(show_spinner="Optimising the battery day by day...")
def battery_value(prices: pd.Series, year: int) -> dict:
    """Day-ahead arbitrage of the battery in config.BATTERY (perfect foresight, daily LP)."""
    return models.run_battery_year(prices.dropna().rename("da_eur_mwh").to_frame(), config.BATTERY)


def zone_stats(p: pd.Series) -> dict:
    """Headline market metrics for one zone."""
    daily = p.groupby(p.index.date)
    return {
        "Mean price (EUR/MWh)": p.mean(),
        "Std dev (EUR/MWh)": p.std(),
        "Avg daily spread max-min (EUR/MWh)": (daily.max() - daily.min()).mean(),
        "Negative-price hours": int((p < 0).sum()),
    }


# --- Sidebar
with st.sidebar:
    year = st.number_input("Year", 2015, 2026, config.YEAR)
    zones = st.multiselect("Bidding zones", list(config.ZONES), default=["FR", "DE_LU", "ES", "NL"],
                           format_func=lambda z: config.ZONES[z])
    synthetic = st.toggle("Synthetic prices (no API key)", value=False)
    run_battery = st.checkbox("Compute battery value", value=True)
    st.caption("Source: ENTSO-E Transparency Platform, day-ahead prices, hourly averages.")

if not zones:
    st.stop()
if synthetic:
    st.warning("Synthetic prices: for testing the app only, not market data.")

try:
    df = load_prices(int(year), tuple(zones), synthetic)
except KeyError:
    st.error("No ENTSOE_API_KEY found. Copy .env.example to .env and paste your free token from transparency.entsoe.eu.")
    st.stop()
df.columns = [config.ZONES[z] for z in df.columns]

# --- KPI table
stats = pd.DataFrame({z: zone_stats(df[z].dropna()) for z in df}).T
if run_battery:
    b = config.BATTERY
    for z in df:
        r = battery_value(df[z], int(year))
        stats.loc[z, "Battery arbitrage (EUR/yr)"] = r["total_eur"]
        stats.loc[z, "Battery arbitrage (EUR/kW/yr)"] = r["total_eur"] / b["power_kw"]
        stats.loc[z, "Cycles/yr"] = r["cycles"]
st.subheader("Key metrics")
st.dataframe(stats.round(1), width="stretch")
if run_battery:
    st.caption(f"Battery: {config.BATTERY['energy_kwh']:g} kWh / {config.BATTERY['power_kw']:g} kW, "
               f"{config.BATTERY['eff_roundtrip']:.0%} round-trip, max {config.BATTERY['max_cycles_per_day']:g} "
               "cycle/day, perfect day-ahead foresight: an upper bound.")

# --- Charts
long = df.rename_axis("time").reset_index().melt("time", var_name="zone", value_name="eur_mwh")
c1, c2 = st.columns(2)

daily_avg = df.resample("1D").mean().rename_axis("day").reset_index().melt("day", var_name="zone", value_name="eur_mwh")
c1.plotly_chart(px.line(daily_avg, x="day", y="eur_mwh", color="zone", title="Daily average price (EUR/MWh)"),
                width="stretch")

profile = long.assign(hour=long["time"].dt.hour).groupby(["zone", "hour"], as_index=False)["eur_mwh"].mean()
c2.plotly_chart(px.line(profile, x="hour", y="eur_mwh", color="zone", markers=True,
                        title="Average daily profile (EUR/MWh): the solar duck curve"), width="stretch")

day_spread = df.groupby(df.index.date).agg(lambda s: s.max() - s.min())
day_spread.index = pd.to_datetime(day_spread.index)
monthly = day_spread.resample("MS").mean().rename_axis("month").reset_index().melt("month", var_name="zone",
                                                                                   value_name="eur_mwh")
c1.plotly_chart(px.bar(monthly, x="month", y="eur_mwh", color="zone", barmode="group",
                       title="Average daily spread max-min, by month (EUR/MWh)"), width="stretch")

neg = (df < 0).groupby(df.index.hour).sum().rename_axis("hour").reset_index().melt("hour", var_name="zone",
                                                                                   value_name="hours")
c2.plotly_chart(px.bar(neg, x="hour", y="hours", color="zone", barmode="group",
                       title="Negative-price hours by hour of day"), width="stretch")

# --- Heatmap for one zone
z = st.selectbox("Heatmap zone", list(df.columns))
heat = df[z].groupby([df.index.month, df.index.hour]).mean().unstack()
st.plotly_chart(px.imshow(heat, labels={"x": "Hour", "y": "Month", "color": "EUR/MWh"}, aspect="auto",
                          color_continuous_scale="RdBu_r", title=f"{z}: average price by month and hour"),
                width="stretch")

st.download_button("Download metrics (CSV)", stats.round(2).to_csv(), "zone_metrics.csv")
