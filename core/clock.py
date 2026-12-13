"""Horloge injectable : temps réel, accéléré ou repositionné (pour les démos).

Permet de tester le positionnement automatique à 08h00 ou 12h00 et
l'analyse de fin de journée sans attendre.
"""
import time
from datetime import datetime, timedelta


class Clock:
    def __init__(self):
        self._base_sim = datetime.now()
        self._base_real = time.monotonic()
        self.speed = 1.0

    def now(self) -> datetime:
        elapsed = (time.monotonic() - self._base_real) * self.speed
        return self._base_sim + timedelta(seconds=elapsed)

    def set_time(self, moment: datetime) -> None:
        self._base_sim = moment
        self._base_real = time.monotonic()

    def set_speed(self, speed: float) -> None:
        self.set_time(self.now())  # on fige la base avant de changer de vitesse
        self.speed = max(0.1, float(speed))
