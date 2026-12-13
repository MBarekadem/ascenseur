"""Gestion des priorités.

Ordre de traitement :
  1. URGENCE        (priorité absolue : trajet direct, sans arrêt pour les appels normaux)
  2. PASSAGERS / SCAN (destinations + appels ▲▼ dans l'ordre SCAN)
  3. REPOSITIONNEMENT ML (annulé dès qu'un vrai appel arrive)
"""
from enum import IntEnum
from typing import Optional

from algorithms.scan import scan_next_stop
from models.enums import Mode


class Priority(IntEnum):
    EMERGENCY = 0
    PASSENGER = 1
    SCAN = 2
    AUTO_POSITION = 3

    @property
    def label(self) -> str:
        return {0: "urgence", 1: "passager", 2: "appel", 3: "auto"}[int(self)]


def select_target(engine, floor: int) -> tuple[Optional[int], Optional[Priority]]:
    """Choisit le prochain étage à rejoindre depuis `floor` (ou None)."""
    cabin = engine.cabin

    if engine.mode == Mode.EMERGENCY and engine.emergency_call is not None:
        ep = engine.emergency_passenger()
        if ep is None:
            return engine.emergency_call.origin, Priority.EMERGENCY
        if ep.destination is None:
            return None, None                   # on attend le choix de destination
        return ep.destination, Priority.EMERGENCY

    dests, up, down = engine.stop_sets()
    target, direction = scan_next_stop(floor, cabin.scan_dir, dests, up, down)
    if target is not None:
        cabin.scan_dir = direction
        return target, (Priority.PASSENGER if target in dests else Priority.SCAN)

    if engine.auto_target is not None:
        return engine.auto_target, Priority.AUTO_POSITION
    return None, None
