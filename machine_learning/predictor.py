"""Prédiction de l'étage le plus sollicité.

Comportement de secours : si le modèle n'est pas entraîné, AUCUNE prédiction n'est
produite (on n'invente jamais de résultat) et l'ascenseur ne se repositionne pas.
"""
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

import joblib

import config
from machine_learning.data_preparation import build_features

log = logging.getLogger(__name__)


@dataclass
class Prediction:
    floor: int
    probability: float
    probabilities: dict          # étage -> probabilité
    when: datetime
    weekday: int
    hour: int


class ModelPredictor:
    def __init__(self, model_path=config.MODEL_PATH):
        self.model_path = model_path
        self.model = None
        self.meta: dict = {}
        self.load()

    @property
    def is_ready(self) -> bool:
        return self.model is not None

    def load(self) -> bool:
        self.model, self.meta = None, {}
        try:
            if self.model_path.exists():
                data = joblib.load(self.model_path)
                self.model = data["model"]
                self.meta = {k: v for k, v in data.items() if k != "model"}
        except Exception:  # noqa: BLE001 - fichier absent/corrompu : on retombe sur « non entraîné »
            log.exception("Chargement du modèle impossible")
            self.model, self.meta = None, {}
        return self.is_ready

    def predict(self, when: datetime) -> Optional[Prediction]:
        if not self.is_ready:
            return None
        try:
            X = build_features(when.weekday(), when.hour)
            proba = self.model.predict_proba(X)[0]
            classes = [int(c) for c in self.model.classes_]
            probs = {c: float(p) for c, p in zip(classes, proba)}
            best = max(probs, key=probs.get)
            return Prediction(best, probs[best], probs, when, when.weekday(), when.hour)
        except Exception:  # noqa: BLE001
            log.exception("Prédiction impossible")
            return None
