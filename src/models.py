"""Les trois stratégies, chacune optimisée jour par jour (le day-ahead est connu la veille).

Unités : kW, kWh, EUR. Les prix arrivent en EUR/MWh et sont convertis en EUR/kWh.
"""

import cvxpy as cp
import numpy as np
import pandas as pd
import scipy.sparse as sp


def battery_day(prices_kwh: np.ndarray, b: dict, reserve_kw: float = 0.0,
                afrr_eur_kw_h: np.ndarray | None = None, afrr_duration_h: float = 1.0) -> dict:
    """Une journée de batterie : arbitrage day-ahead, avec en option une puissance réservée à l'aFRR.

    La réserve réduit la puissance disponible pour l'arbitrage et impose une marge d'énergie
    (reserve_kw * afrr_duration_h) en haut et en bas de l'état de charge. L'énergie activée n'est pas modélisée.
    """
    T = len(prices_kwh)
    E, P = b["energy_kwh"], b["power_kw"]
    eta = np.sqrt(b["eff_roundtrip"])  # rendement réparti entre charge et décharge
    margin = reserve_kw * afrr_duration_h

    ch = cp.Variable(T, nonneg=True)
    dis = cp.Variable(T, nonneg=True)
    soc = cp.Variable(T + 1)

    cons = [
        soc[0] == b["soc_start"] * E,
        soc[T] == b["soc_start"] * E,
        soc[1:] == soc[:-1] + eta * ch - dis / eta,
        soc >= margin,
        soc <= E - margin,
        ch + dis <= P - reserve_kw,  # avec les prix positifs, ne charge et décharge jamais en même temps
        cp.sum(dis) / eta <= b["max_cycles_per_day"] * E,
    ]
    arbitrage = prices_kwh @ (dis - ch)
    cp.Problem(cp.Maximize(arbitrage), cons).solve(solver=cp.HIGHS)

    afrr = 0.0 if afrr_eur_kw_h is None else float(reserve_kw * afrr_eur_kw_h.sum())
    return {"arbitrage_eur": float(arbitrage.value), "afrr_eur": afrr,
            "throughput_kwh": float(dis.value.sum()),
            "charge_kw": ch.value, "discharge_kw": dis.value, "soc_kwh": soc.value}  # hourly schedule, for plots


def run_battery_year(df: pd.DataFrame, b: dict, reserve_share: float = 0.0, afrr_duration_h: float = 1.0) -> dict:
    """Boucle sur les jours de l'année ; renvoie les totaux annuels."""
    reserve_kw = reserve_share * b["power_kw"]
    tot = {"arbitrage_eur": 0.0, "afrr_eur": 0.0, "throughput_kwh": 0.0}
    for _, day in df.groupby(df.index.date):
        afrr = day["afrr_eur_mw_h"].to_numpy() / 1000 if "afrr_eur_mw_h" in day else None
        r = battery_day(day["da_eur_mwh"].to_numpy() / 1000, b, reserve_kw, afrr, afrr_duration_h)
        for k in tot:
            tot[k] += r[k]
    tot["cycles"] = tot["throughput_kwh"] / b["energy_kwh"]
    tot["total_eur"] = tot["arbitrage_eur"] + tot["afrr_eur"]
    return tot


def battery_lp(df: pd.DataFrame, b: dict, soc_start_kwh: float, soc_end_kwh: float | None = None,
               afrr: bool = False, afrr_duration_h: float = 1.0) -> dict:
    """Battery LP over any horizon (one day or a whole year), with two freedoms the daily model above lacks:

    - the final state of charge can be left free (soc_end_kwh=None);
    - with afrr=True, the power reserved for aFRR is chosen hour by hour, from 0 to full power.
    The one-cycle-per-day limit still applies to each calendar day of the horizon.
    """
    p = df["da_eur_mwh"].to_numpy() / 1000
    a = np.nan_to_num(df["afrr_eur_mw_h"].to_numpy() / 1000) if afrr else np.zeros(len(p))  # missing hour: no pay
    T, E, P = len(p), b["energy_kwh"], b["power_kw"]
    eta = np.sqrt(b["eff_roundtrip"])
    days = pd.factorize(df.index.date)[0]
    per_day = sp.csr_matrix((np.ones(T), (days, np.arange(T))))  # sums hourly values into each calendar day

    ch, dis, res = (cp.Variable(T, nonneg=True) for _ in range(3))
    soc = cp.Variable(T + 1)
    margin = res * afrr_duration_h  # energy to keep free above and below while power is reserved
    cons = [
        soc[0] == soc_start_kwh,
        soc[1:] == soc[:-1] + eta * ch - dis / eta,
        ch + dis + res <= P,
        soc[:-1] >= margin, soc[1:] >= margin,          # margin holds at both ends of each hour
        soc[:-1] <= E - margin, soc[1:] <= E - margin,
        per_day @ dis / eta <= b["max_cycles_per_day"] * E,
    ]
    if soc_end_kwh is not None:
        cons.append(soc[T] == soc_end_kwh)
    if not afrr:
        cons.append(res == 0)
    arbitrage, afrr_rev = p @ (dis - ch), a @ res
    cp.Problem(cp.Maximize(arbitrage + afrr_rev), cons).solve(solver=cp.HIGHS)

    out = {"arbitrage_eur": float(arbitrage.value), "afrr_eur": float(afrr_rev.value),
           "throughput_kwh": float(dis.value.sum())}
    out["total_eur"] = out["arbitrage_eur"] + out["afrr_eur"]
    out["cycles"] = out["throughput_kwh"] / E
    return out | {"charge_kw": ch.value, "discharge_kw": dis.value, "soc_kwh": soc.value, "reserve_kw": res.value}


def run_battery_days(df: pd.DataFrame, b: dict, afrr: bool = False, afrr_duration_h: float = 1.0,
                     carry_soc: bool = True) -> dict:
    """Day by day, as in operation: each day is optimised once its day-ahead prices are known.

    carry_soc=True: each day starts where the previous one ended, end of day left free (myopic: energy left at
    midnight is worth nothing to that day's LP). carry_soc=False: every day starts and ends at soc_start.
    """
    E = b["energy_kwh"]
    soc = b["soc_start"] * E
    tot = {"arbitrage_eur": 0.0, "afrr_eur": 0.0, "throughput_kwh": 0.0}
    reserve, end_soc = [], []
    for _, day in df.groupby(df.index.date):
        r = battery_lp(day, b, soc, None if carry_soc else soc, afrr, afrr_duration_h)
        for k in tot:
            tot[k] += r[k]
        reserve.append(r["reserve_kw"])
        if carry_soc:
            soc = float(np.clip(r["soc_kwh"][-1], 0, E))  # clip solver noise so the next day stays feasible
        end_soc.append(r["soc_kwh"][-1])
    tot["total_eur"] = tot["arbitrage_eur"] + tot["afrr_eur"]
    tot["cycles"] = tot["throughput_kwh"] / E
    return tot | {"reserve_kw": pd.Series(np.concatenate(reserve), index=df.index), "end_soc_kwh": np.array(end_soc)}


def ev_sessions(df: pd.DataFrame, ev: dict):
    """Découpe l'année en sessions de recharge : de plug_in_hour le jour J à plug_out_hour le jour J+1."""
    for d in pd.unique(df.index.date):
        start = pd.Timestamp(d, tz="Europe/Paris") + pd.Timedelta(hours=ev["plug_in_hour"])
        end = pd.Timestamp(d, tz="Europe/Paris") + pd.Timedelta(days=1, hours=ev["plug_out_hour"])
        window = df.loc[(df.index >= start) & (df.index < end), "da_eur_mwh"]
        if len(window) * ev["power_kw"] >= ev["energy_needed_kwh"]:
            yield window


def ev_session(prices_kwh: np.ndarray, ev: dict) -> tuple[np.ndarray, np.ndarray]:
    """One plug-in session: hourly charging power (kW) for naive and smart charging."""
    T, P, need = len(prices_kwh), ev["power_kw"], ev["energy_needed_kwh"]
    naive = np.minimum(P, np.clip(need - P * np.arange(T), 0, None))  # full power from plug-in until done
    x = cp.Variable(T, nonneg=True)  # smart: cheapest hours that still deliver the energy
    cp.Problem(cp.Minimize(prices_kwh @ x), [x <= P, cp.sum(x) == need]).solve(solver=cp.HIGHS)
    return naive, x.value


def run_ev_year(df: pd.DataFrame, ev: dict) -> dict:
    """Compare la recharge naïve (dès le branchement) et la recharge optimisée sur le day-ahead."""
    naive_cost = smart_cost = 0.0
    neg_hours_naive = neg_hours_smart = 0
    prof_naive, prof_smart, n_sessions = np.zeros(24), np.zeros(24), 0  # kWh by hour of day
    for window in ev_sessions(df, ev):
        p = window.to_numpy() / 1000
        naive, smart = ev_session(p, ev)
        naive_cost += p @ naive
        neg_hours_naive += int(((naive > 0) & (p < 0)).sum())
        smart_cost += p @ smart
        neg_hours_smart += int(((smart > 1e-6) & (p < 0)).sum())
        hours = window.index.hour
        np.add.at(prof_naive, hours, naive)
        np.add.at(prof_smart, hours, smart)
        n_sessions += 1

    return {"naive_cost_eur": naive_cost, "smart_cost_eur": smart_cost,
            "savings_eur": naive_cost - smart_cost,
            "neg_price_hours_naive": neg_hours_naive, "neg_price_hours_smart": neg_hours_smart,
            "profile_naive_kw": prof_naive / n_sessions, "profile_smart_kw": prof_smart / n_sessions}


def capacity_value(b: dict, cap: dict) -> float:
    """Revenu annuel du mécanisme de capacité : puissance x coefficient de certification x prix."""
    return b["power_kw"] * cap["derating"] * cap["price_eur_per_kw_year"]
