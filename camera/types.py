"""Types communs aux caméras."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class PresenceResult:
    detected: bool
    ratio: float
    source: str
    samples: int


class BaseCamera:
    mode = "base"
    running = False
    preview_enabled = False                 # l'analyse d'aperçu ne tourne que si activée

    def start(self) -> tuple[bool, str]:
        raise NotImplementedError

    def stop(self) -> None:
        raise NotImplementedError

    def check_presence(self, seconds: float) -> PresenceResult:
        raise NotImplementedError

    def read_qr(self, timeout: float, cancel=None) -> Optional[str]:
        raise NotImplementedError

    def get_preview(self):
        """Retourne (image BGR annotée ou None, infos dict). L'image reste en mémoire."""
        return None, {}
