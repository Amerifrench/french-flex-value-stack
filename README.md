# French flex value stack

What can a home battery and a smart EV charger earn in France, and on which market?

**In 2025, a 10 kWh / 5 kW home battery earned about 250 EUR/year from day-ahead arbitrage, but up to about 600 EUR/year
if its full power was sold as aFRR capacity; smart EV charging saved about 110 EUR/year versus charging on plug-in.**
These are wholesale upper bounds before aggregator fees, taxes and network tariffs (see *What the model ignores*).

## Results (France, 2025)

| Strategy | EUR/year | Notes |
| --- | --- | --- |
| 1. Battery, day-ahead arbitrage only | 250 | 346 cycles/year, perfect foresight |
| 2. Smart EV charging vs naive | 113 | 6 kWh/day, plugged 19:00-07:00; 9 negative-price hours used |
| 3. Battery, 100 % of power as aFRR capacity | 595 | best point of the sweep below; no arbitrage left |
| Capacity mechanism | not yet computed | needs the RTE 2026-27 auction price and battery derating |

aFRR / arbitrage split (battery, EUR/year):

| Share of power reserved for aFRR | 0 % | 25 % | 50 % | 75 % | 100 % |
| --- | --- | --- | --- | --- | --- |
| Day-ahead arbitrage | 250 | 211 | 163 | 85 | 0 |
| aFRR capacity | 0 | 149 | 298 | 446 | 595 |
| **Total** | **250** | **360** | **461** | **531** | **595** |

Market context, France 2025: mean day-ahead price 61 EUR/MWh, 513 negative-price hours (94 % of them April-September,
around solar noon). aFRR capacity price, up + down: 13.6 EUR/MW/h on average, highest in summer and from 10:00 to 17:00.

## How to read these numbers

- **Arbitrage vs aFRR.** Each kW reserved for aFRR earned about 119 EUR/kW/year (13.6 EUR/MW/h x 8,760 h); each kW
  kept for arbitrage earned about 50 EUR/kW/year. In 2025 reserve capacity paid more than price spreads.
- **These are upper bounds.** Prices are known for the whole day ahead, and the battery is a price taker: a large fleet
  of home batteries bidding into aFRR would push its price down.
- **A fixed share is a simplification.** The share reserved for aFRR is the same every hour of the year. An aggregator
  would choose it hour by hour (reserve at midday when aFRR pays, arbitrage at the evening peak), which would beat
  every point of the sweep.
- **Smart EV charging** moves the session from the 19:00 price peak (~95 EUR/MWh on average) to 03:00-05:00
  (~45 EUR/MWh). It rarely meets negative prices because these occur at midday, when the car is not plugged in.
- **Wholesale value, not household savings.** A household only sees this value through a dynamic tariff or an
  aggregator contract, and shares it with that aggregator.

Charts (open in a browser after running the model):

- `results/afrr_frontier.html`: revenue stack for each aFRR share.
- `results/ev_profile.html`: average charging power by hour, naive vs smart, above the average day-ahead price.

## Method

- Daily LP (cvxpy + HiGHS), day-ahead prices known the day before, state of charge back to 50 % each midnight,
  90 % round-trip efficiency, at most one cycle per day.
- aFRR: the same power is reserved up and down every hour, so it earns the up + down capacity price. That power and
  an energy margin (1 h of the reserved power, top and bottom of the state of charge) are taken away from arbitrage.
  Activated energy is not modelled.
- EV: each evening session delivers 6 kWh between 19:00 and 07:00 at up to 7 kW. Naive charging runs at full power
  from plug-in; smart charging solves for the cheapest hours.
- Capacity: power x derating x auction price.
- Day-ahead prices switched to 15-minute resolution on 1 October 2025; the model uses hourly averages, which slightly
  understates arbitrage in Q4.

## What the model ignores (read before quoting a number)

- Aggregator fees and value sharing with the customer; taxes and network tariffs (TURPE).
- aFRR activation energy, availability penalties, minimum bid size, qualification and telemetry costs.
- Intraday and imbalance markets; NEBCO settlement details (payment to the supplier).
- Battery degradation cost per cycle.
- Perfect day-ahead foresight and price-taking behaviour.

Open points: the aFRR price unit (EUR/MW/h) is inferred from ENTSO-E data and should be cross-checked against RTE
auction results; the EV daily energy (about 12,000 km/year at 18 kWh/100 km) is an assumption still to be sourced.

## How to use this repository

### Set up (once)

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                 # then paste your free token from transparency.entsoe.eu
```

The API key lives in `.env`, which git ignores: it is never committed.

### Run

```bash
python src/run.py --synthetic        # fake prices: checks the code runs, numbers mean nothing
python src/run.py                    # real 2025 prices: every number in this README
```

The first real run downloads prices from ENTSO-E (a few minutes) and caches them in `data/`. Later runs read the cache;
delete a file in `data/` to download it again. To study another year, change `YEAR` in `src/config.py`.

### Step-by-step walkthrough

`notebooks/walkthrough.ipynb` opens the model one step at a time (prices, one battery day, the year, aFRR, EV,
capacity) with charts. It runs on synthetic prices; set `USE_REAL_DATA = True` for 2025. Needs `pip install jupyter`.

### What you get

| File | Content |
| --- | --- |
| `results/summary.csv` | EUR/year for every strategy (the tables above) |
| `results/afrr_frontier.html` | aFRR / arbitrage revenue stack |
| `results/ev_profile.html` | EV charging profile vs price |

### Change an assumption

All assumptions are in `src/config.py`: battery size, efficiency and cycles, EV energy and plug-in hours, aFRR shares
and energy margin, capacity price and derating. Edit, re-run `python src/run.py`, compare `results/summary.csv`.

### Code map

| File | Role |
| --- | --- |
| `src/config.py` | every assumption |
| `src/data.py` | price download and cleaning (ENTSO-E), synthetic prices |
| `src/models.py` | daily LPs: battery (+ aFRR reservation), EV charging, capacity value |
| `src/charts.py` | HTML charts |
| `src/run.py` | runs every strategy, writes `results/` |
| `src/app.py` | European dashboard (below) |
| `notebooks/walkthrough.ipynb` | step-by-step explanation of the model |

### European dashboard

```bash
streamlit run src/app.py
```

Compares bidding zones (list in `src/config.py`): mean price, volatility, average daily spread, negative-price hours,
daily profile, month x hour heatmap, and the day-ahead arbitrage value of the battery in each zone.
Prices are cached in `data/da_<zone>_<year>.csv` after the first download.

## Data sources

- Day-ahead prices: ENTSO-E Transparency Platform, via `entsoe-py`.
- aFRR capacity prices: ENTSO-E Transparency Platform, prices of contracted balancing reserves, France, aFRR, daily
  contracts (published by RTE).
- Capacity auction: RTE report on the 2026-27 delivery-year auction (not yet included).
