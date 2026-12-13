"""Déplacement de la cabine (enregistré en base)."""
from dataclasses import dataclass
from datetime import datetime


@dataclass
class Movement:
    from_floor: int
    to_floor: int
    started_at: datetime
    duration_s: float
    direction: str      # "montee" ou "descente"
    kind: str           # appel, passager, urgence, auto
