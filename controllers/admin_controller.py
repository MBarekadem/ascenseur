"""Contrôleur administrateur : accès aux données, statistiques, horloge, caméra."""
from datetime import datetime, timedelta

import config
from camera import qr_reader
from core.event_bus import Events
from database.connection import DatabaseError
from database.seed_data import generate_history
from statistics.calculator import StatsBundle, compute


class AdminController:
    def __init__(self, app):
        self.app = app

    def _safe(self, fn, default):
        try:
            return fn()
        except DatabaseError:
            return default

    # --- consultation ------------------------------------------------------------
    def calls_rows(self, status=None, limit=300):
        return self._safe(lambda: self.app.repos.calls.list(limit, status), [])

    def movements_rows(self, limit=300):
        return self._safe(lambda: self.app.repos.movements.list(limit), [])

    def history_rows(self, limit=300):
        return self._safe(lambda: self.app.repos.history.list(limit), [])

    def emergency_rows(self):
        return self._safe(lambda: self.app.repos.emergency.list(), [])

    def presence_rows(self):
        return self._safe(lambda: self.app.repos.presence.list(), [])

    def stats(self) -> StatsBundle:
        try:
            r = self.app.repos
            r.daily.refresh(self.app.clock.now().date().isoformat())
            return compute(r.calls.dataframe(), r.movements.dataframe(), r.daily.dataframe())
        except DatabaseError:
            return StatsBundle()

    # --- horloge simulée ---------------------------------------------------------------
    def set_clock(self, weekday: int, hour: int, minute: int) -> None:
        """Place l'horloge sur un jour de la semaine courante et une heure donnés."""
        now = self.app.clock.now()
        day = now.date() + timedelta(days=weekday - now.weekday())
        self.app.clock.set_time(datetime(day.year, day.month, day.day, hour, minute))
        self.app.ml.refresh_prediction()
        self.app.say(f"Horloge simulée : {config.WEEKDAYS_FR[weekday]} {hour:02d}:{minute:02d}")

    def reset_clock(self) -> None:
        self.app.clock.set_speed(1.0)
        self.app.clock.set_time(datetime.now())
        self.app.say("Horloge remise à l'heure réelle")

    def set_speed(self, speed: float) -> None:
        self.app.clock.set_speed(speed)

    # --- caméra ------------------------------------------------------------------
    def camera_info(self) -> dict:
        cam = self.app.camera
        return {"mode": cam.mode, "status": cam.status}

    def set_preview(self, enabled: bool) -> None:
        self.app.camera.set_preview(enabled)

    def camera_preview(self):
        """(image BGR annotée ou None, infos) — en mémoire uniquement."""
        return self.app.camera.get_preview()

    def use_real_camera(self) -> str:
        return self.app.camera.use_real()

    def use_simulated_camera(self) -> str:
        return self.app.camera.use_simulation()

    def set_simulated_presence(self, present: bool) -> None:
        self.app.camera.sim.presence = present

    def inject_qr(self, valid: bool) -> None:
        payload = qr_reader.build_payload() if valid else "SMARTELEV|EMERGENCY|signature-falsifiee"
        self.app.camera.sim.inject_qr(payload)

    # --- données de test ----------------------------------------------------------
    def load_test_data(self, days: int = 21) -> int:
        n = generate_history(self.app.db, days=days)
        self.app.repos.daily.refresh_all()
        self.app.say(f"{n} appels de test générés sur {days} jours")
        self.app.bus.publish(Events.DATA_CHANGED)
        return n

    def clear_test_data(self) -> int:
        n = self.app.repos.calls.delete_test_data()
        self.app.say(f"{n} appels de test supprimés")
        self.app.bus.publish(Events.DATA_CHANGED)
        return n
