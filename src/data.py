"""Chargement des prix. Format commun : DataFrame indexé en heure locale (Europe/Paris), colonnes en EUR/MWh."""

import os

import numpy as np
import pandas as pd
from dotenv import load_dotenv

ROOT = os.path.join(os.path.dirname(__file__), "..")
DATA_DIR = os.path.join(ROOT, "data")
ENTSOE_TIMEOUT_S = 120  # per request, so a dead connection fails instead of hanging forever
load_dotenv(os.path.join(ROOT, ".env"))  # API keys live in .env (git-ignored), never in code


def load_day_ahead(year: int, zone: str = "FR") -> pd.Series:
    """Day-ahead prices for one bidding zone. Reads data/da_<zone>_<year>.csv, downloads it from ENTSO-E if missing."""
    path = os.path.join(DATA_DIR, f"da_{zone}_{year}.csv")
    if not os.path.exists(path):
        fetch_day_ahead_entsoe(year, path, zone)
    s = pd.read_csv(path, index_col=0, parse_dates=True).iloc[:, 0]
    s.index = pd.to_datetime(s.index, utc=True).tz_convert("Europe/Paris")
    s = s[s.index.year == year]  # ENTSO-E also returns the first interval of next year
    return s.resample("1h").mean().rename("da_eur_mwh")


def fetch_day_ahead_entsoe(year: int, path: str, zone: str = "FR") -> None:
    """Downloads day-ahead prices for one zone via entsoe-py. Needs ENTSOE_API_KEY in .env."""
    from entsoe import EntsoePandasClient

    client = EntsoePandasClient(api_key=os.environ["ENTSOE_API_KEY"], timeout=ENTSOE_TIMEOUT_S)
    start = pd.Timestamp(f"{year}-01-01", tz="Europe/Paris")
    end = pd.Timestamp(f"{year + 1}-01-01", tz="Europe/Paris")
    prices = client.query_day_ahead_prices(zone, start=start, end=end)
    os.makedirs(DATA_DIR, exist_ok=True)
    prices.to_csv(path)


def load_afrr_capacity(year: int) -> pd.Series:
    """aFRR capacity price (EUR/MW/h), hourly. Reads data/afrr_capacity_FR_<year>.csv, else downloads it from ENTSO-E.

    The battery model reserves the same kW up and down, so it earns the up + down price.
    """
    path = os.path.join(DATA_DIR, f"afrr_capacity_FR_{year}.csv")
    if not os.path.exists(path):
        fetch_afrr_capacity_entsoe(year, path)
    df = pd.read_csv(path, index_col=0)
    df.index = pd.to_datetime(df.index, utc=True).tz_convert("Europe/Paris")
    df = df[df.index.year == year]  # a few duplicated quarter-hours at monthly query joins get averaged below
    return df[["Up", "Down"]].sum(axis=1, min_count=2).resample("1h").mean().rename("afrr_eur_mw_h")


def fetch_afrr_capacity_entsoe(year: int, path: str) -> None:
    """Downloads French aFRR (process A51) daily-contracted (A01) capacity prices, columns Up / Down."""
    from entsoe import EntsoePandasClient

    client = EntsoePandasClient(api_key=os.environ["ENTSOE_API_KEY"], timeout=ENTSOE_TIMEOUT_S)
    start = pd.Timestamp(f"{year}-01-01", tz="Europe/Paris")
    end = pd.Timestamp(f"{year + 1}-01-01", tz="Europe/Paris")
    prices = client.query_contracted_reserve_prices("FR", process_type="A51", type_marketagreement_type="A01",
                                                    start=start, end=end)
    os.makedirs(DATA_DIR, exist_ok=True)
    prices.to_csv(path)


def synthetic_prices(year: int, seed: int = 0) -> pd.DataFrame:
    """Prix fictifs pour tester le code sans données : creux solaire à midi, pointe du soir, quelques heures négatives."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range(f"{year}-01-01", f"{year + 1}-01-01", freq="1h", tz="Europe/Paris", inclusive="left")
    h = idx.hour.to_numpy()
    summer = np.cos(2 * np.pi * (idx.dayofyear.to_numpy() - 172) / 365)  # 1 en juin, -1 en décembre
    da = 70 - 45 * summer * np.exp(-((h - 13) ** 2) / 8) + 35 * np.exp(-((h - 19) ** 2) / 3) + rng.normal(0, 12, len(idx))
    afrr = np.clip(15 + 10 * np.exp(-((h - 19) ** 2) / 6) + rng.normal(0, 4, len(idx)), 0, None)
    return pd.DataFrame({"da_eur_mwh": da, "afrr_eur_mw_h": afrr}, index=idx)
