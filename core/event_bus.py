"""Bus d'événements (pattern Observer).

Le modèle publie des événements ; la vue et les contrôleurs s'y abonnent.
Ainsi le modèle ne dépend jamais de l'interface graphique.
"""
import logging
from collections import defaultdict
from typing import Callable

log = logging.getLogger(__name__)


class Events:
    MESSAGE = "message"                    # texte lisible pour l'utilisateur
    DATA_CHANGED = "data_changed"          # la base de données a changé
    FLOOR_CHANGED = "floor_changed"
    MOVE_STARTED = "move_started"
    MOVE_ENDED = "move_ended"
    DOORS_OPENED = "doors_opened"
    DOORS_CLOSED = "doors_closed"
    PASSENGER_BOARDED = "passenger_boarded"
    PASSENGER_EXITED = "passenger_exited"
    EMERGENCY_ON = "emergency_on"
    EMERGENCY_OFF = "emergency_off"
    AUTO_POSITION = "auto_position"
    SIM_STATE = "sim_state"
    OVERLOAD_ALARM = "overload_alarm"


class EventBus:
    def __init__(self):
        self._subs: dict[str, list[Callable]] = defaultdict(list)

    def subscribe(self, event: str, callback: Callable) -> None:
        self._subs[event].append(callback)

    def publish(self, event: str, **data) -> None:
        for cb in list(self._subs[event]):
            try:
                cb(**data)
            except Exception:  # un abonné défaillant ne doit jamais bloquer la simulation
                log.exception("Erreur dans un abonné de l'événement %s", event)
