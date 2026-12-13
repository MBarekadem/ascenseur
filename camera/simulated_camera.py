"""Caméra simulée : utilisée quand la caméra est absente, refusée ou en panne."""
import queue
import time
from typing import Optional

import config
from camera.types import BaseCamera, PresenceResult


class SimulatedCamera(BaseCamera):
    mode = "simulation"

    def __init__(self):
        self.presence = True                    # réglable depuis l'espace administrateur
        self._last_qr: tuple | None = None      # (valide ?, instant) pour l'aperçu
        self._qr: queue.Queue = queue.Queue()
        self.running = False

    def start(self):
        self.running = True
        return True, "Mode simulation (caméra virtuelle)"

    def stop(self) -> None:
        self.running = False

    def check_presence(self, seconds: float = config.PRESENCE_CHECK_SECONDS) -> PresenceResult:
        time.sleep(seconds)                     # on respecte la durée de vérification de 2 s
        return PresenceResult(self.presence, 1.0 if self.presence else 0.0, "simulation", 1)

    def inject_qr(self, payload: str) -> None:
        """Simule la présentation d'un QR code devant la caméra."""
        from camera import qr_reader
        self._last_qr = (qr_reader.validate_payload(payload), time.monotonic())
        self._qr.put(payload)

    def get_preview(self):
        """Image synthétique (la caméra virtuelle n'a pas de vraie image)."""
        import cv2
        import numpy as np
        img = np.full((480, 640, 3), (36, 26, 18), np.uint8)
        cv2.putText(img, "CAMERA SIMULEE", (170, 70), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (255, 212, 45), 2)
        faces = 0
        if self.presence:
            faces = 1
            cv2.circle(img, (320, 230), 48, (170, 190, 215), -1)                 # tete
            cv2.ellipse(img, (320, 380), (100, 80), 0, 180, 360, (170, 190, 215), -1)   # epaules
            cv2.rectangle(img, (262, 172), (378, 288), (80, 220, 80), 2)
            cv2.putText(img, "Personne", (262, 164), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (80, 220, 80), 2)
        else:
            cv2.putText(img, "Aucune personne", (190, 260), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (130, 130, 140), 2)
        qr_valid = None
        if self._last_qr and time.monotonic() - self._last_qr[1] < 4.0:
            qr_valid = self._last_qr[0]
            color = (80, 220, 80) if qr_valid else (60, 60, 240)
            cv2.rectangle(img, (450, 300), (580, 430), color, 4)
            cv2.putText(img, "QR", (492, 375), cv2.FONT_HERSHEY_SIMPLEX, 1.2, color, 3)
        label = "QR valide" if qr_valid else ("QR invalide" if qr_valid is False else "QR: aucun")
        cv2.rectangle(img, (0, 0), (640, 30), (20, 14, 10), -1)
        cv2.putText(img, f"Visages: {faces}   |   {label}", (10, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                    (255, 212, 45), 2)
        return img, {"faces": faces, "qr_text": "", "qr_valid": qr_valid}

    def read_qr(self, timeout: float, cancel=None) -> Optional[str]:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if cancel is not None and cancel.is_set():
                return None
            try:
                return self._qr.get(timeout=0.2)
            except queue.Empty:
                continue
        return None
