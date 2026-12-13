"""Génération de données de test réalistes (marquées source='test').

Scénario : RDC très demandé le matin et le soir, 3e étage à midi,
7e étage l'après-midi (5e le mercredi), 9e étage le week-end.
"""
import random
from datetime import datetime, timedelta

from database.connection import Database
from database.repositories import FMT


def _pick_origin(weekday: int, hour: int, rng: random.Random) -> int:
    r = rng.random()
    if weekday >= 5:
        return 9 if r < 0.55 else rng.randint(0, 9)
    if 7 <= hour < 10:
        return 0 if r < 0.75 else rng.randint(0, 9)
    if 11 <= hour < 14:
        return 3 if r < 0.65 else rng.randint(0, 9)
    if 14 <= hour < 17:
        return (5 if weekday == 2 else 7) if r < 0.55 else rng.randint(0, 9)
    if 17 <= hour < 20:
        return 0 if r < 0.6 else rng.randint(0, 9)
    return rng.randint(0, 9)


def _pick_dest(origin: int, rng: random.Random) -> int:
    if origin == 0:
        return rng.randint(1, 9)
    choices = [f for f in range(10) if f != origin]
    return 0 if rng.random() < 0.5 else rng.choice(choices)


def generate_history(db: Database, days: int = 21, seed: int = 42, end: datetime | None = None) -> int:
    """Insère `days` jours d'historique (jusqu'à hier). Retourne le nombre d'appels insérés."""
    rng = random.Random(seed)
    rng_dir = random.Random(seed + 1)          # flux séparé : ne perturbe pas les autres tirages
    today = (end or datetime.now()).replace(hour=0, minute=0, second=0, microsecond=0)
    weights_wd = {h: 1 for h in range(7, 20)}
    weights_wd.update({8: 5, 9: 3, 12: 5, 13: 4, 17: 4, 18: 4})
    calls, moves = [], []
    for k in range(days, 0, -1):
        day = today - timedelta(days=k)
        wd = day.weekday()
        if wd >= 5:
            n, hours, w = rng.randint(6, 12), list(range(9, 19)), [1] * 10
        else:
            n, hours = rng.randint(32, 48), list(weights_wd)
            w = [weights_wd[h] for h in hours]
        events = sorted(rng.choices(hours, weights=w, k=n))
        prev_floor = 0
        for hour in events:
            when = day + timedelta(hours=hour, minutes=rng.randint(0, 59), seconds=rng.randint(0, 59))
            origin = _pick_origin(wd, hour, rng)
            if rng.random() < 0.03:       # appel annulé (aucune présence)
                cdir = "haut" if origin == 0 or (origin < 9 and rng_dir.random() < 0.5) else "bas"
                calls.append((origin, None, "externe", when.strftime(FMT), "annule", None, None,
                              wd, hour, 0, "test", cdir))
                continue
            wait = round(abs(origin - prev_floor) * 1.5 + rng.uniform(2, 8), 1)
            served = when + timedelta(seconds=wait)
            dest = _pick_dest(origin, rng)
            trip = round(abs(dest - origin) * 1.5 + 6, 1)
            cdir = "haut" if dest > origin else "bas"          # sens demandé = sens du trajet
            calls.append((origin, None, "externe", when.strftime(FMT), "traite", wait,
                          served.strftime(FMT), wd, hour, 1, "test", cdir))
            calls.append((origin, dest, "interne", served.strftime(FMT), "traite", trip,
                          (served + timedelta(seconds=trip)).strftime(FMT), wd, hour, 1, "test", cdir))
            if origin != prev_floor:
                moves.append((prev_floor, origin, when.strftime(FMT), wait,
                              "montee" if origin > prev_floor else "descente", "appel", "test"))
            moves.append((origin, dest, served.strftime(FMT), trip,
                          "montee" if dest > origin else "descente", "passager", "test"))
            prev_floor = dest
    db.executemany(
        "INSERT INTO calls(origin_floor,dest_floor,call_type,created_at,status,wait_seconds,served_at,"
        "weekday,hour,presence_verified,source,direction) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", calls)
    db.executemany(
        "INSERT INTO movements(from_floor,to_floor,started_at,duration_s,direction,kind,source) "
        "VALUES (?,?,?,?,?,?,?)", moves)
    return len(calls)
