"""Connexion SQLite avec gestion d'erreurs."""
import logging
import sqlite3
import threading
from pathlib import Path

import pandas as pd

from database.schema import create_tables

log = logging.getLogger(__name__)


class DatabaseError(Exception):
    """Erreur de base de données (message lisible)."""


class Database:
    def __init__(self, path):
        self.path = str(path)
        self._lock = threading.RLock()
        self.conn: sqlite3.Connection | None = None

    def connect(self) -> None:
        try:
            if self.path != ":memory:":
                Path(self.path).parent.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(self.path, check_same_thread=False)
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("PRAGMA foreign_keys = ON")
            if self.path != ":memory:":
                self.conn.execute("PRAGMA journal_mode = WAL")
            create_tables(self.conn)
        except (sqlite3.Error, OSError) as exc:
            log.exception("Connexion SQLite impossible")
            raise DatabaseError(f"Base de données inaccessible : {exc}") from exc

    def close(self) -> None:
        with self._lock:
            if self.conn is not None:
                try:
                    self.conn.commit()
                    self.conn.close()
                except sqlite3.Error:
                    pass
                self.conn = None

    def execute(self, sql: str, params=()) -> sqlite3.Cursor:
        with self._lock:
            try:
                cur = self.conn.execute(sql, params)
                self.conn.commit()
                return cur
            except (sqlite3.Error, AttributeError) as exc:
                log.error("Erreur SQL (%s) : %s", sql[:60], exc)
                raise DatabaseError(str(exc)) from exc

    def executemany(self, sql: str, rows) -> None:
        with self._lock:
            try:
                self.conn.executemany(sql, rows)
                self.conn.commit()
            except (sqlite3.Error, AttributeError) as exc:
                self.conn.rollback()
                raise DatabaseError(str(exc)) from exc

    def query(self, sql: str, params=()) -> list[sqlite3.Row]:
        with self._lock:
            try:
                return self.conn.execute(sql, params).fetchall()
            except (sqlite3.Error, AttributeError) as exc:
                log.error("Erreur SQL (%s) : %s", sql[:60], exc)
                raise DatabaseError(str(exc)) from exc

    def dataframe(self, sql: str, params=()) -> pd.DataFrame:
        with self._lock:
            try:
                return pd.read_sql_query(sql, self.conn, params=params)
            except (Exception) as exc:  # noqa: BLE001
                raise DatabaseError(str(exc)) from exc
