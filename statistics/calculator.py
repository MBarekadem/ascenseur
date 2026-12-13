"""Calcul des statistiques avec Pandas / NumPy."""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

import config


@dataclass
class StatsBundle:
    total_calls: int = 0
    done_calls: int = 0
    cancelled_calls: int = 0
    suspended_calls: int = 0
    avg_wait: float = float("nan")
    movements: int = 0
    by_status: dict = field(default_factory=dict)
    floor_counts: pd.Series = field(default_factory=lambda: pd.Series(dtype=int))
    by_hour: pd.Series = field(default_factory=lambda: pd.Series(dtype=int))
    by_weekday: pd.Series = field(default_factory=lambda: pd.Series(dtype=int))
    daily: pd.DataFrame = field(default_factory=pd.DataFrame)


def compute(calls: pd.DataFrame, movements: pd.DataFrame, daily: pd.DataFrame) -> StatsBundle:
    s = StatsBundle()
    s.by_hour = pd.Series(0, index=range(24), dtype=int)
    s.by_weekday = pd.Series(0, index=range(7), dtype=int)
    s.floor_counts = pd.Series(0, index=range(config.NUM_FLOORS), dtype=int)
    s.daily = daily
    s.movements = int(len(movements))
    if calls is None or calls.empty:
        return s

    s.total_calls = int(len(calls))
    counts = calls["status"].value_counts()
    s.done_calls = int(counts.get("traite", 0))
    s.cancelled_calls = int(counts.get("annule", 0))
    s.suspended_calls = int(counts.get("suspendu", 0))
    s.by_status = {"Traités": s.done_calls, "Annulés": s.cancelled_calls,
                   "En attente": int(counts.get("en_attente", 0)), "Suspendus": s.suspended_calls}
    # Temps d'attente moyen : appels externes/urgence traités
    w = calls[(calls["status"] == "traite") & calls["call_type"].isin(["externe", "urgence"])]["wait_seconds"]
    s.avg_wait = float(np.nanmean(w)) if w.notna().any() else float("nan")

    # Fréquentation = appels externes/urgence non annulés (une personne = une sollicitation)
    demand = calls[calls["call_type"].isin(["externe", "urgence"]) & (calls["status"] != "annule")]
    if not demand.empty:
        s.floor_counts = demand["origin_floor"].value_counts().reindex(range(config.NUM_FLOORS), fill_value=0)
        s.by_hour = demand["created_at"].dt.hour.value_counts().reindex(range(24), fill_value=0)
        s.by_weekday = demand["created_at"].dt.weekday.value_counts().reindex(range(7), fill_value=0)
    return s
