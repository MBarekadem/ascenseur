"""Passager présent dans la cabine (plusieurs passagers possibles, pas de capacité maximale)."""
from dataclasses import dataclass
from typing import Optional

from models.call import Call
from models.enums import Direction


@dataclass
class Passenger:
    origin: int
    direction: Optional[Direction] = None  # sens demandé à l'appel (None pour une urgence)
    destination: Optional[int] = None
    emergency: bool = False
    call: Optional[Call] = None            # appel interne (ou appel d'urgence) associé
    select_timer: float = 0.0              # temps restant pour choisir la destination
    weight: float = 0.0                    # poids du passager (kg)
