"""Détection de présence humaine avec OpenCV (visage Haar, sinon silhouette HOG)."""
import logging

import cv2

log = logging.getLogger(__name__)


class PresenceDetector:
    def __init__(self):
        self._face = None
        self._hog = None
        try:
            face = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
            if not face.empty():
                self._face = face
        except Exception:  # noqa: BLE001
            log.warning("Détecteur de visages indisponible dans cette version d'OpenCV")
        try:
            hog = cv2.HOGDescriptor()
            hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
            self._hog = hog
        except Exception:  # noqa: BLE001
            log.warning("Détecteur de silhouettes indisponible dans cette version d'OpenCV")
        if self._face is None and self._hog is None:
            raise RuntimeError("Aucun détecteur de présence disponible : installez opencv-python<5")

    def faces(self, frame) -> list:
        """Rectangles (x, y, w, h) des visages, en coordonnées de l'image d'origine (pour l'aperçu)."""
        if self._face is None:
            return []
        try:
            h, w = frame.shape[:2]
            scale, small = 1.0, frame
            if w > 480:
                scale = w / 480
                small = cv2.resize(frame, (480, int(h * 480 / w)))
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            rects = self._face.detectMultiScale(gray, 1.2, 5, minSize=(40, 40))
            return [(int(x * scale), int(y * scale), int(rw * scale), int(rh * scale))
                    for x, y, rw, rh in rects]
        except Exception:  # noqa: BLE001
            return []

    def detect(self, frame) -> bool:
        """True si au moins une personne est visible dans l'image (analyse en mémoire)."""
        try:
            h, w = frame.shape[:2]
            if w > 480:
                frame = cv2.resize(frame, (480, int(h * 480 / w)))
            if self._face is not None:
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                if len(self._face.detectMultiScale(gray, 1.2, 5, minSize=(40, 40))) > 0:
                    return True
            if self._hog is not None:
                _rects, weights = self._hog.detectMultiScale(frame, winStride=(8, 8),
                                                             padding=(8, 8), scale=1.05)
                return any(float(w) > 0.5 for w in weights)
            return False
        except Exception:  # noqa: BLE001
            return False
