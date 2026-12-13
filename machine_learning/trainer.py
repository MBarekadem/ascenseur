"""Entraînement du Random Forest (Scikit-learn)."""
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

import joblib
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score
from sklearn.model_selection import train_test_split

import config
from machine_learning.data_preparation import DataAssessment, assess, build_features

log = logging.getLogger(__name__)


@dataclass
class TrainingReport:
    trained: bool
    message: str
    n_samples: int = 0
    n_days: int = 0
    n_classes: int = 0
    accuracy: Optional[float] = None
    trained_at: Optional[datetime] = None


def train_model(demand: pd.DataFrame, model_path=config.MODEL_PATH) -> TrainingReport:
    """Entraîne et sauvegarde le modèle, uniquement si les données sont suffisantes."""
    a: DataAssessment = assess(demand)
    if not a.ok:
        return TrainingReport(False, a.message, a.n_samples, a.n_days, a.n_floors)

    X = build_features(demand["weekday"].to_numpy(), demand["hour"].to_numpy())
    y = demand["floor"].astype(int).to_numpy()

    accuracy = None
    try:                                           # évaluation sur 20 % des données
        X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=42)
        probe = RandomForestClassifier(n_estimators=150, min_samples_leaf=3, random_state=42, n_jobs=1)
        probe.fit(X_tr, y_tr)
        accuracy = float(accuracy_score(y_te, probe.predict(X_te)))
    except ValueError:
        log.warning("Évaluation impossible, entraînement direct")

    model = RandomForestClassifier(n_estimators=150, min_samples_leaf=3, random_state=42, n_jobs=1)
    model.fit(X, y)                                # modèle final sur toutes les données
    when = datetime.now()
    joblib.dump({"model": model, "trained_at": when, "n_samples": a.n_samples, "n_days": a.n_days,
                 "accuracy": accuracy}, model_path)
    return TrainingReport(True, "Modèle entraîné", a.n_samples, a.n_days, int(len(model.classes_)),
                          accuracy, when)
