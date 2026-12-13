"""Contrôleur Machine Learning : analyse quotidienne, prédiction, positionnement automatique."""
import logging
from datetime import datetime

import config
from core.event_bus import Events
from database.connection import DatabaseError
from machine_learning import auto_positioning
from machine_learning.data_preparation import assess, demand_dataframe, top_floors_by_period
from machine_learning.predictor import ModelPredictor
from machine_learning.trainer import TrainingReport, train_model

log = logging.getLogger(__name__)


class MLController:
    def __init__(self, app):
        self.app = app
        self.predictor = ModelPredictor()
        self.prediction = None
        self.auto_enabled = app.repos.settings.get("auto_position", "1") == "1"
        self.last_decision = "—"
        self.last_report: TrainingReport | None = None
        self._auto_timer = 0.0
        self._day_timer = 0.0
        self._last_day = app.repos.settings.get("last_analysis_day")
        if self._last_day is None:
            self._last_day = app.clock.now().date().isoformat()
        self.refresh_prediction()
        self._catch_up_missed_days()

    # --- appelé à chaque tick -----------------------------------------------------
    def periodic(self, dt: float) -> None:
        self._day_timer += dt
        self._auto_timer += dt
        if self._day_timer >= 1.0:
            self._day_timer = 0.0
            self._check_day_rollover()
        if self._auto_timer >= config.AUTO_POSITION_CHECK_SECONDS:
            self._auto_timer = 0.0
            self.refresh_prediction()
            self._evaluate_auto_positioning()

    # --- analyse de fin de journée -----------------------------------------------
    def _check_day_rollover(self) -> None:
        today = self.app.clock.now().date().isoformat()
        if today != self._last_day:
            self.end_of_day(self._last_day)
            self._last_day = today
            self._save_last_day()

    def _catch_up_missed_days(self) -> None:
        today = self.app.clock.now().date().isoformat()
        if self._last_day < today:
            self.end_of_day(self._last_day)
            self._last_day = today
            self._save_last_day()

    def _save_last_day(self) -> None:
        try:
            self.app.repos.settings.set("last_analysis_day", self._last_day)
        except DatabaseError:
            pass

    def end_of_day(self, day: str) -> TrainingReport:
        """Fin de journée : statistiques du jour + réentraînement du modèle."""
        try:
            self.app.repos.daily.refresh(day)
        except DatabaseError:
            log.warning("Statistiques quotidiennes non enregistrées")
        report = self.train()
        self.app.say(f"Analyse de fin de journée ({day}) : {report.message}")
        return report

    # --- entraînement ----------------------------------------------------------
    def demand(self):
        try:
            return demand_dataframe(self.app.repos.calls.dataframe())
        except DatabaseError:
            return demand_dataframe(None)

    def train(self) -> TrainingReport:
        demand = self.demand()
        report = train_model(demand)
        self.last_report = report
        try:
            self.app.repos.ml_log.insert(datetime.now(), report.n_samples, report.n_days, report.accuracy,
                                         report.n_classes, "entraine" if report.trained else "insuffisant",
                                         report.message)
        except DatabaseError:
            pass
        if report.trained:
            self.predictor.load()
        self.refresh_prediction()
        self.app.bus.publish(Events.DATA_CHANGED)
        return report

    def data_status(self):
        return assess(self.demand())

    def top_floors_table(self):
        return top_floors_by_period(self.demand())

    # --- prédiction & positionnement ------------------------------------------------
    def refresh_prediction(self):
        self.prediction = self.predictor.predict(self.app.clock.now())
        return self.prediction

    def set_auto_enabled(self, enabled: bool) -> None:
        self.auto_enabled = enabled
        try:
            self.app.repos.settings.set("auto_position", "1" if enabled else "0")
        except DatabaseError:
            pass

    def _evaluate_auto_positioning(self) -> None:
        decision = auto_positioning.decide(self.app.engine, self.prediction, self.auto_enabled)
        self.last_decision = decision.reason
        if decision.move:
            if self.app.engine.request_auto_position(decision.floor):
                self.last_decision = f"Repositionnement vers {config.FLOOR_LABELS[decision.floor]}"
