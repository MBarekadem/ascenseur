"""Règles du positionnement automatique (le ML complète SCAN, il ne le remplace pas).

Autorisé uniquement si : ascenseur libre, aucun appel en attente, aucun trajet,
mode urgence inactif, portes fermées. Un nouvel appel annule immédiatement
le déplacement automatique (voir SimulationEngine.add_external_call).
"""
from dataclasses import dataclass
from typing import Optional

import config
from machine_learning.predictor import Prediction


@dataclass
class Decision:
    move: bool
    floor: Optional[int]
    reason: str


def decide(engine, prediction: Optional[Prediction], enabled: bool) -> Decision:
    if not enabled:
        return Decision(False, None, "Positionnement automatique désactivé")
    if prediction is None:
        return Decision(False, None, "Aucune prédiction (modèle non entraîné)")
    if prediction.probability < config.ML_MIN_CONFIDENCE:
        return Decision(False, None, f"Confiance trop faible ({prediction.probability:.0%})")
    if not engine.is_free(config.AUTO_POSITION_IDLE_DELAY):
        return Decision(False, None, "Ascenseur occupé")
    if engine.cabin.floor == prediction.floor:
        return Decision(False, None, "Déjà positionné à l'étage prédit")
    return Decision(True, prediction.floor, "Conditions remplies")
