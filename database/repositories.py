from __future__ import annotations
"""Opérations CRUD SQLite, regroupées par table (repositories)."""
import logging
from datetime import datetime
from typing import Optional

import pandas as pd

from database.connection import Database, DatabaseError
from models.call import Call
from models.enums import CallStatus, CallType, Direction
from models.movement import Movement

log = logging.getLogger(__name__)
FMT = "%Y-%m-%d %H:%M:%S"
DIR_TO_DB = {Direction.UP: "haut", Direction.DOWN: "bas"}
DIR_FROM_DB = {"haut": Direction.UP, "bas": Direction.DOWN}


def ts(dt: datetime) -> str:
    return dt.strftime(FMT)


def parse_ts(text: str) -> datetime:
    return datetime.strptime(text, FMT)


# ==============================================================================
class CallRepository:
    def __init__(self, db: Database):
        self.db = db

    def insert(self, call: Call) -> int:
        cur = self.db.execute(
            "INSERT INTO calls(origin_floor,dest_floor,call_type,created_at,status,wait_seconds,"
            "served_at,weekday,hour,presence_verified,source,direction) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (call.origin, call.destination, call.call_type.value, ts(call.created_at),
             call.status.value, call.wait_seconds, ts(call.served_at) if call.served_at else None,
             call.created_at.weekday(), call.created_at.hour, int(call.presence_verified), call.source,
             DIR_TO_DB.get(call.direction)))
        return cur.lastrowid

    def update(self, call: Call) -> None:
        if call.id is None:
            return
        self.db.execute(
            "UPDATE calls SET dest_floor=?, status=?, wait_seconds=?, served_at=? WHERE id=?",
            (call.destination, call.status.value, call.wait_seconds,
             ts(call.served_at) if call.served_at else None, call.id))

    def list(self, limit: int = 300, status: Optional[str] = None) -> list:
        if status:
            return self.db.query("SELECT * FROM calls WHERE status=? ORDER BY id DESC LIMIT ?",
                                 (status, limit))
        return self.db.query("SELECT * FROM calls ORDER BY id DESC LIMIT ?", (limit,))

    def load_active(self) -> list[Call]:
        rows = self.db.query("SELECT * FROM calls WHERE status IN ('en_attente','suspendu') ORDER BY id")
        return [Call(origin=r["origin_floor"], destination=r["dest_floor"],
                     call_type=CallType(r["call_type"]), status=CallStatus(r["status"]),
                     created_at=parse_ts(r["created_at"]), wait_seconds=r["wait_seconds"],
                     presence_verified=bool(r["presence_verified"]), source=r["source"], id=r["id"],
                     direction=DIR_FROM_DB.get(r["direction"]))
                for r in rows]

    def dataframe(self) -> pd.DataFrame:
        df = self.db.dataframe("SELECT * FROM calls ORDER BY id")
        if not df.empty:
            df["created_at"] = pd.to_datetime(df["created_at"])
        return df

    def delete_test_data(self) -> int:
        n = self.db.execute("DELETE FROM calls WHERE source='test'").rowcount
        self.db.execute("DELETE FROM movements WHERE source='test'")
        return n

    def count(self) -> int:
        return self.db.query("SELECT COUNT(*) c FROM calls")[0]["c"]


class MovementRepository:
    def __init__(self, db: Database):
        self.db = db

    def insert(self, m: Movement) -> int:
        return self.db.execute(
            "INSERT INTO movements(from_floor,to_floor,started_at,duration_s,direction,kind) "
            "VALUES (?,?,?,?,?,?)",
            (m.from_floor, m.to_floor, ts(m.started_at), m.duration_s, m.direction, m.kind)).lastrowid

    def list(self, limit: int = 300) -> list:
        return self.db.query("SELECT * FROM movements ORDER BY id DESC LIMIT ?", (limit,))

    def dataframe(self) -> pd.DataFrame:
        df = self.db.dataframe("SELECT * FROM movements ORDER BY id")
        if not df.empty:
            df["started_at"] = pd.to_datetime(df["started_at"])
        return df


class HistoryRepository:
    def __init__(self, db: Database):
        self.db = db

    def log(self, event: str, details: str = "", when: Optional[datetime] = None) -> None:
        self.db.execute("INSERT INTO history(ts,event,details) VALUES (?,?,?)",
                        (ts(when or datetime.now()), event, details))

    def list(self, limit: int = 300) -> list:
        return self.db.query("SELECT * FROM history ORDER BY id DESC LIMIT ?", (limit,))


class DailyStatsRepository:
    def __init__(self, db: Database):
        self.db = db

    def refresh(self, day: str) -> None:
        """Recalcule et enregistre les statistiques d'un jour (format AAAA-MM-JJ)."""
        r = self.db.query(
            "SELECT COUNT(*) total, COALESCE(SUM(status='traite'),0) done, "
            "COALESCE(SUM(status='annule'),0) cancelled, "
            "AVG(CASE WHEN status='traite' THEN wait_seconds END) avg_wait "
            "FROM calls WHERE date(created_at)=?", (day,))[0]
        moves = self.db.query("SELECT COUNT(*) c FROM movements WHERE date(started_at)=?", (day,))[0]["c"]
        self.db.execute(
            "INSERT INTO daily_stats(day,total_calls,done_calls,cancelled_calls,avg_wait,movements,updated_at) "
            "VALUES (?,?,?,?,?,?,?) ON CONFLICT(day) DO UPDATE SET total_calls=excluded.total_calls,"
            "done_calls=excluded.done_calls,cancelled_calls=excluded.cancelled_calls,"
            "avg_wait=excluded.avg_wait,movements=excluded.movements,updated_at=excluded.updated_at",
            (day, r["total"], r["done"], r["cancelled"], r["avg_wait"], moves, ts(datetime.now())))

    def refresh_all(self) -> None:
        for r in self.db.query("SELECT DISTINCT date(created_at) d FROM calls"):
            self.refresh(r["d"])

    def dataframe(self) -> pd.DataFrame:
        return self.db.dataframe("SELECT * FROM daily_stats ORDER BY day")


class EmergencyRepository:
    def __init__(self, db: Database):
        self.db = db

    def insert(self, when: datetime, floor: int, qr_valid: bool, status: str, details: str = "") -> int:
        return self.db.execute(
            "INSERT INTO emergency_events(ts,floor,qr_valid,status,details) VALUES (?,?,?,?,?)",
            (ts(when), floor, int(qr_valid), status, details)).lastrowid

    def finish(self, event_id: int, status: str, when: datetime, dest: Optional[int] = None) -> None:
        self.db.execute("UPDATE emergency_events SET status=?, ended_at=?, dest_floor=? WHERE id=?",
                        (status, ts(when), dest, event_id))

    def list(self, limit: int = 200) -> list:
        return self.db.query("SELECT * FROM emergency_events ORDER BY id DESC LIMIT ?", (limit,))


class PresenceRepository:
    def __init__(self, db: Database):
        self.db = db

    def insert(self, when: datetime, floor: int, ratio: float, detected: bool, source: str) -> None:
        self.db.execute("INSERT INTO presence_checks(ts,floor,ratio,detected,source) VALUES (?,?,?,?,?)",
                        (ts(when), floor, ratio, int(detected), source))

    def list(self, limit: int = 200) -> list:
        return self.db.query("SELECT * FROM presence_checks ORDER BY id DESC LIMIT ?", (limit,))


class MLLogRepository:
    def __init__(self, db: Database):
        self.db = db

    def insert(self, when: datetime, n_samples: int, n_days: int, accuracy, n_classes, status: str,
               message: str = "") -> None:
        self.db.execute(
            "INSERT INTO ml_training_log(ts,n_samples,n_days,accuracy,n_classes,status,message) "
            "VALUES (?,?,?,?,?,?,?)", (ts(when), n_samples, n_days, accuracy, n_classes, status, message))

    def list(self, limit: int = 100) -> list:
        return self.db.query("SELECT * FROM ml_training_log ORDER BY id DESC LIMIT ?", (limit,))


class SettingsRepository:
    def __init__(self, db: Database):
        self.db = db

    def get(self, key: str, default: Optional[str] = None) -> Optional[str]:
        try:
            rows = self.db.query("SELECT value FROM settings WHERE key=?", (key,))
        except DatabaseError:
            return default
        return rows[0]["value"] if rows else default

    def set(self, key: str, value: str) -> None:
        self.db.execute("INSERT INTO settings(key,value) VALUES (?,?) "
                        "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


# ==============================================================================
class Repositories:
    """Regroupe tous les repositories autour d'une même connexion."""

    def __init__(self, db: Database):
        self.db = db
        self.calls = CallRepository(db)
        self.movements = MovementRepository(db)
        self.history = HistoryRepository(db)
        self.daily = DailyStatsRepository(db)
        self.emergency = EmergencyRepository(db)
        self.presence = PresenceRepository(db)
        self.ml_log = MLLogRepository(db)
        self.settings = SettingsRepository(db)


class EngineStore:
    """Adaptateur utilisé par le moteur : une panne de base ne doit jamais faire planter la simulation."""

    def __init__(self, repos: Repositories, clock):
        self.repos = repos
        self.clock = clock
        self.errors = 0

    def _safe(self, fn, *args, default=None):
        try:
            return fn(*args)
        except DatabaseError:
            self.errors += 1
            return default

    def insert_call(self, call: Call):
        return self._safe(self.repos.calls.insert, call)

    def update_call(self, call: Call):
        self._safe(self.repos.calls.update, call)

    def insert_movement(self, m: Movement):
        self._safe(self.repos.movements.insert, m)

    def log_event(self, event: str, details: str):
        self._safe(self.repos.history.log, event, details, self.clock.now())
