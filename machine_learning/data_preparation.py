"""Préparation des données avec Pandas.

Définition retenue : une « sollicitation » d'étage = un appel externe ou d'urgence
valide (non annulé) ; l'étage sollicité est l'étage de départ de l'appel.
C'est l'étage où l'ascenseur doit se trouver pour répondre le plus vite.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

import config

FEATURES = ["weekday", "hour", "hour_sin", "hour_cos"]


@dataclass
class DataAssessment:
    ok: bool
    n_samples: int
    n_days: int
    n_floors: int
    message: str


def demand_dataframe(calls_df: pd.DataFrame) -> pd.DataFrame:
    """Sollicitations d'étages utilisables pour l'apprentissage."""
    if calls_df is None or calls_df.empty:
        return pd.DataFrame(columns=["floor", "weekday", "hour", "date"])
    df = calls_df[calls_df["call_type"].isin(["externe", "urgence"])
                  & (calls_df["status"] != "annule")].copy()
    if df.empty:
        return pd.DataFrame(columns=["floor", "weekday", "hour", "date"])
    df["floor"] = df["origin_floor"].astype(int)
    df["date"] = df["created_at"].dt.date
    df["weekday"] = df["created_at"].dt.weekday
    df["hour"] = df["created_at"].dt.hour
    return df[["floor", "weekday", "hour", "date"]].reset_index(drop=True)


def build_features(weekday, hour) -> pd.DataFrame:
    """Variables explicatives : jour, heure et encodage cyclique de l'heure."""
    weekday = np.atleast_1d(weekday)
    hour = np.atleast_1d(hour).astype(float)
    return pd.DataFrame({
        "weekday": weekday,
        "hour": hour,
        "hour_sin": np.sin(2 * np.pi * hour / 24),
        "hour_cos": np.cos(2 * np.pi * hour / 24),
    })[FEATURES]


def assess(df: pd.DataFrame) -> DataAssessment:
    """Vérifie que les données sont suffisantes pour entraîner le modèle."""
    n = len(df)
    days = int(df["date"].nunique()) if n else 0
    floors = int(df["floor"].nunique()) if n else 0
    if n < config.ML_MIN_SAMPLES:
        return DataAssessment(False, n, days, floors,
                              f"Données insuffisantes : {n}/{config.ML_MIN_SAMPLES} opérations")
    if days < config.ML_MIN_DAYS:
        return DataAssessment(False, n, days, floors,
                              f"Données insuffisantes : {days}/{config.ML_MIN_DAYS} jours distincts")
    if floors < 2:
        return DataAssessment(False, n, days, floors, "Données insuffisantes : un seul étage observé")
    return DataAssessment(True, n, days, floors, "Données suffisantes")


def period_of(hour: int) -> str:
    for name, start, end in config.PERIODS:
        if start <= hour < end:
            return name
    return "Nuit"


def top_floors_by_period(df: pd.DataFrame) -> pd.DataFrame:
    """Étage le plus fréquenté par jour de la semaine et période de la journée."""
    if df.empty:
        return pd.DataFrame(columns=["Jour", "Période", "Étage", "Demandes"])
    d = df.copy()
    d["period"] = d["hour"].map(period_of)
    g = d.groupby(["weekday", "period", "floor"]).size().reset_index(name="n")
    idx = g.groupby(["weekday", "period"])["n"].idxmax()
    best = g.loc[idx].sort_values(["weekday", "period"])
    order = {name: i for i, (name, _, _) in enumerate(config.PERIODS)}
    best = best.assign(po=best["period"].map(order)).sort_values(["weekday", "po"])
    return pd.DataFrame({
        "Jour": best["weekday"].map(lambda i: config.WEEKDAYS_FR[int(i)]),
        "Période": best["period"],
        "Étage": best["floor"].map(lambda f: config.FLOOR_LABELS[int(f)]),
        "Demandes": best["n"].astype(int),
    }).reset_index(drop=True)
