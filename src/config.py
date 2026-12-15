"""Hypothèses des actifs et des marchés. Tout ce qui est discutable est ici, nulle part ailleurs."""

YEAR = 2025

# Bidding zones shown in the dashboard (entsoe-py codes -> display name)
ZONES = {
    "FR": "France",
    "DE_LU": "Germany-Lux.",
    "BE": "Belgium",
    "NL": "Netherlands",
    "ES": "Spain",
    "IT_NORD": "Italy North",
    "PL": "Poland",
    "AT": "Austria",
}

# Batterie résidentielle
BATTERY = {
    "energy_kwh": 10.0,       # capacité utile
    "power_kw": 5.0,          # puissance charge / décharge
    "eff_roundtrip": 0.90,    # rendement aller-retour
    "max_cycles_per_day": 1.0,
    "soc_start": 0.5,         # fraction de la capacité, imposée aussi en fin de journée
}

# Borne VE pilotée
EV = {
    "power_kw": 7.0,
    "energy_needed_kwh": 6.0,   # per daily session: ~12,000 km/yr x ~18 kWh/100 km ≈ 2.2 MWh/yr (assumption, to source)
    "plug_in_hour": 19,         # arrivée le soir
    "plug_out_hour": 7,         # départ le lendemain matin
}

# aFRR : part de la puissance batterie réservée (balayée de 0 à 1 dans run.py)
AFRR = {
    "shares": [0.0, 0.25, 0.5, 0.75, 1.0],  # shares of battery power reserved, swept in run.py
    "duration_h": 1.0,  # énergie à garder en réserve par kW réservé (hypothèse simplificatrice)
}

# Mécanisme de capacité (valeurs à remplacer par le rapport RTE de l'enchère 2026-27)
CAPACITY = {
    "price_eur_per_kw_year": 0.0,  # TODO : prix de l'enchère RTE
    "derating": 0.5,               # TODO : coefficient de certification d'une batterie de 2 h
}
