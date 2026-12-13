"""Service caméra : caméra réelle OpenCV (thread dédié) ou caméra simulée.

Confidentialité : les images restent en mémoire, sont analysées puis remplacées ;
aucune image n'est jamais écrite sur le disque.
"""
import logging
import os
import threading
import time
from typing import Optional

import config
from camera.simulated_camera import SimulatedCamera
from camera.types import BaseCamera, PresenceResult

log = logging.getLogger(__name__)


class OpenCVCamera(BaseCamera):
    mode = "reelle"

    def __init__(self, index: int = config.CAMERA_INDEX):
        self.index = index
        self.running = False
        self._cap = None
        self._frame = None
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._detector = None
        self._qr = None
        self._overlay: dict = {}
        self._last_analysis = 0.0

    def start(self):
        try:
            import cv2
            from camera.presence_detector import PresenceDetector
            from camera.qr_reader import QRReader
            backend = cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY
            cap = cv2.VideoCapture(self.index, backend)
            if not cap.isOpened():
                cap.release()
                return False, "Caméra introuvable ou accès refusé"
            ok, _ = cap.read()
            if not ok:
                cap.release()
                return False, "La caméra ne fournit aucune image"
            self._cap = cap
            self._detector = PresenceDetector()
            self._qr = QRReader()
        except Exception as exc:  # noqa: BLE001
            log.exception("Initialisation caméra")
            return False, f"Erreur caméra : {exc}"
        self.running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return True, "Caméra réelle active"

    def _loop(self) -> None:
        fails = 0
        while self.running:
            ok, frame = self._cap.read()
            if ok:
                fails = 0
                with self._lock:
                    self._frame = frame          # l'image précédente est écrasée (jamais stockée)
                if self.preview_enabled and time.monotonic() - self._last_analysis > 0.3:
                    self._last_analysis = time.monotonic()
                    self._analyze(frame)
            else:
                fails += 1
                time.sleep(0.1)
                if fails > 50:
                    log.error("Caméra déconnectée")
                    self.running = False
            time.sleep(0.01)

    def _analyze(self, frame) -> None:
        """Analyse d'aperçu (visages + QR code) : uniquement quand l'aperçu est affiché."""
        try:
            faces = self._detector.faces(frame)
            text, points = self._qr.read_points(frame)
            with self._lock:
                self._overlay = {"faces": faces, "qr_text": text, "qr_pts": points, "t": time.monotonic()}
        except Exception:  # noqa: BLE001
            log.exception("Analyse d'aperçu")

    def get_preview(self):
        """Image courante annotée (cadres, QR, barre d'état) + infos. Jamais enregistrée."""
        import cv2
        from camera import qr_reader
        frame = self._latest()
        if frame is None:
            return None, {}
        with self._lock:
            ov = dict(self._overlay)
        if ov and time.monotonic() - ov.get("t", 0) > 1.0:
            ov = {}
        faces = ov.get("faces", [])
        qr_text, pts = ov.get("qr_text", ""), ov.get("qr_pts")
        qr_valid = None
        for (x, y, w, h) in faces:
            cv2.rectangle(frame, (x, y), (x + w, y + h), (80, 220, 80), 2)
            cv2.putText(frame, "Personne", (x, max(18, y - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (80, 220, 80), 2)
        if pts is not None and len(pts):
            if qr_text:
                qr_valid = qr_reader.validate_payload(qr_text)
            color = (80, 220, 80) if qr_valid else ((60, 60, 240) if qr_valid is False else (40, 190, 250))
            cv2.polylines(frame, [pts.astype("int32").reshape(-1, 1, 2)], True, color, 3)
        label = "QR valide" if qr_valid else ("QR invalide" if qr_valid is False else
                                             ("QR detecte (illisible)" if pts is not None and len(pts) else "QR: aucun"))
        cv2.rectangle(frame, (0, 0), (frame.shape[1], 30), (20, 14, 10), -1)
        cv2.putText(frame, f"Visages: {len(faces)}   |   {label}", (10, 21), cv2.FONT_HERSHEY_SIMPLEX,
                    0.6, (255, 212, 45), 2)
        return frame, {"faces": len(faces), "qr_text": qr_text, "qr_valid": qr_valid}

    def _latest(self):
        with self._lock:
            return None if self._frame is None else self._frame.copy()

    def stop(self) -> None:
        self.running = False
        self.preview_enabled = False
        if self._thread:
            self._thread.join(timeout=1.0)
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        with self._lock:
            self._frame = None

    def check_presence(self, seconds: float = config.PRESENCE_CHECK_SECONDS) -> PresenceResult:
        if not self.running:
            return PresenceResult(False, 0.0, "reelle", 0)
        samples = []
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            frame = self._latest()
            if frame is not None:
                samples.append(self._detector.detect(frame))
            time.sleep(config.PRESENCE_SAMPLE_INTERVAL)
        ratio = sum(samples) / len(samples) if samples else 0.0
        return PresenceResult(len(samples) >= 2 and ratio >= config.PRESENCE_MIN_RATIO, ratio,
                              "reelle", len(samples))

    def read_qr(self, timeout: float, cancel=None) -> Optional[str]:
        end = time.monotonic() + timeout
        while time.monotonic() < end and self.running:
            if cancel is not None and cancel.is_set():
                return None
            frame = self._latest()
            if frame is not None:
                text = self._qr.read(frame)
                if text:
                    return text
            time.sleep(0.1)
        return None


class CameraManager:
    """Choisit entre caméra réelle et simulation, et délègue les appels."""

    def __init__(self):
        self.sim = SimulatedCamera()
        self.sim.start()
        self.real: Optional[OpenCVCamera] = None
        self.active: BaseCamera = self.sim
        self.status = "Mode simulation"

    @property
    def mode(self) -> str:
        return self.active.mode

    def configure(self, authorized: bool) -> str:
        """Applique l'autorisation de l'utilisateur. Retourne un message d'état."""
        if not authorized:
            self.use_simulation()
            self.status = "Caméra non autorisée : mode simulation"
            return self.status
        return self.use_real()

    def use_real(self) -> str:
        if self.real is None:
            self.real = OpenCVCamera()
        ok, msg = self.real.start() if not self.real.running else (True, "Caméra réelle active")
        if ok:
            self.active = self.real
            self.status = msg
        else:
            self.active = self.sim
            self.real = None
            self.status = f"{msg} : mode simulation"
        return self.status

    def use_simulation(self) -> str:
        if self.real is not None:
            self.real.stop()
            self.real = None
        self.active = self.sim
        self.status = "Mode simulation"
        return self.status

    def set_preview(self, enabled: bool) -> None:
        """Active/désactive l'aperçu (l'analyse d'image ne tourne que s'il est actif)."""
        self.sim.preview_enabled = enabled
        if self.real is not None:
            self.real.preview_enabled = enabled

    def get_preview(self):
        return self.active.get_preview()

    def check_presence(self, seconds: float = config.PRESENCE_CHECK_SECONDS) -> PresenceResult:
        return self.active.check_presence(seconds)

    def read_qr(self, timeout: float, cancel=None) -> Optional[str]:
        return self.active.read_qr(timeout, cancel)

    def stop(self) -> None:
        if self.real is not None:
            self.real.stop()
        self.sim.stop()
