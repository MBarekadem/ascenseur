"""Énumérations du domaine métier."""
from enum import Enum


class Direction(Enum):
    UP = "Montée"
    DOWN = "Descente"
    IDLE = "Arrêt"


class DoorState(Enum):
    CLOSED = "Fermées"
    OPENING = "Ouverture…"
    OPEN = "Ouvertes"
    CLOSING = "Fermeture…"


class CabinState(Enum):
    IDLE = "En attente"
    MOVING = "En déplacement"
    DOORS_OPENING = "Ouverture des portes"
    DOORS_OPEN = "Portes ouvertes"
    DOORS_CLOSING = "Fermeture des portes"


class CallType(Enum):
    EXTERNAL = "externe"
    INTERNAL = "interne"
    EMERGENCY = "urgence"


class CallStatus(Enum):
    PENDING = "en_attente"
    DONE = "traite"
    CANCELLED = "annule"
    SUSPENDED = "suspendu"


class Mode(Enum):
    NORMAL = "Normal"
    EMERGENCY = "Urgence"
