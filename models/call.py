"""Appel (externe, interne ou urgence)."""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from models.enums import CallStatus, CallType, Direction


@dataclass
class Call:
    origin: int
    call_type: CallType
    destination: Optional[int] = None
    status: CallStatus = CallStatus.PENDING
    created_at: datetime = field(default_factory=datetime.now)
    created_t: float = 0.0                 # temps moteur (s) de création, sert à mesurer l'attente
    wait_seconds: Optional[float] = None
    served_at: Optional[datetime] = None
    presence_verified: bool = True
    direction: Optional[Direction] = None  # sens demandé (appels externes) : UP ou DOWN
    source: str = "reel"                   # "reel" ou "test" (données générées)
    id: Optional[int] = None

    @property
    def is_active(self) -> bool:
        return self.status in (CallStatus.PENDING, CallStatus.SUSPENDED)
