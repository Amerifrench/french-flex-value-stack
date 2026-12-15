"""Entry point: python src/run.py [--synthetic]

Prints EUR/year by strategy, writes results/summary.csv and the HTML charts in results/.
"""

import argparse
import os

import pandas as pd

import charts
import config
import data
import models


def main(synthetic: bool) -> None:
    if synthetic:
        df = data.synthetic_prices(config.YEAR)
    else:
        df = data.load_day_ahead(config.YEAR).to_frame()
        try:
            df = df.join(data.load_afrr_capacity(config.YEAR), how="left")
        except (FileNotFoundError, KeyError):
            print("No aFRR prices (file or API key missing): strategy 3 skipped.")

    rows = []

    # Strategy 1: day-ahead arbitrage only
    r = models.run_battery_year(df.drop(columns="afrr_eur_mw_h", errors="ignore"), config.BATTERY)
    rows.append({"strategy": "1. Battery, day-ahead arbitrage", "eur_per_year": r["total_eur"], "cycles": r["cycles"]})

    # Strategy 2: smart vs naive EV charging
    ev = models.run_ev_year(df, config.EV)
    rows.append({"strategy": "2. Smart EV charging (savings vs naive)", "eur_per_year": ev["savings_eur"],
                 "neg_price_hours": ev["neg_price_hours_smart"]})

    # Strategy 3: battery with a share of its power reserved for aFRR
    sweep = None
    if "afrr_eur_mw_h" in df:
        sweep = []
        for share in config.AFRR["shares"]:
            r = models.run_battery_year(df, config.BATTERY, share, config.AFRR["duration_h"])
            sweep.append({"share": share, **r})
            rows.append({"strategy": f"3. Battery, {share:.0%} aFRR", "eur_per_year": r["total_eur"],
                         "arbitrage_eur": r["arbitrage_eur"], "afrr_eur": r["afrr_eur"], "cycles": r["cycles"]})
        sweep = pd.DataFrame(sweep)

    # Capacity mechanism: adds to the other battery revenues
    rows.append({"strategy": "Capacity mechanism (battery)",
                 "eur_per_year": models.capacity_value(config.BATTERY, config.CAPACITY)})

    out = pd.DataFrame(rows).round(1)
    os.makedirs("results", exist_ok=True)
    out.to_csv("results/summary.csv", index=False)
    charts.write_all(sweep, ev, df)
    print(out.to_string(index=False))
    print("\nCharts: results/afrr_frontier.html, results/ev_profile.html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--synthetic", action="store_true", help="fake prices, to test the code without data")
    main(parser.parse_args().synthetic)
