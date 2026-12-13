"""Lecture et validation du QR code d'urgence.

Le contenu attendu est :  SMARTELEV|EMERGENCY|<signature>
où <signature> est un HMAC-SHA256 du préfixe, calculé avec la clé secrète de config.py.
Un QR code quelconque (ou une signature modifiée) est donc rejeté.
"""
import hashlib
import hmac

import config


def expected_signature() -> str:
    mac = hmac.new(config.EMERGENCY_SECRET_KEY.encode("utf-8"),
                   config.EMERGENCY_QR_PREFIX.encode("utf-8"), hashlib.sha256)
    return mac.hexdigest()[:32]


def build_payload() -> str:
    """Contenu du QR code d'urgence valide."""
    return f"{config.EMERGENCY_QR_PREFIX}|{expected_signature()}"


def validate_payload(text: str) -> bool:
    """Vérifie un contenu de QR code (comparaison en temps constant)."""
    if not text or not isinstance(text, str):
        return False
    return hmac.compare_digest(text.strip().encode("utf-8"), build_payload().encode("utf-8"))


class QRReader:
    """Décodage d'un QR code dans une image avec OpenCV (aucune image n'est conservée)."""

    def __init__(self):
        import cv2
        self._detector = cv2.QRCodeDetector()

    def read(self, frame) -> str:
        try:
            text, _points, _ = self._detector.detectAndDecode(frame)
            return text or ""
        except Exception:  # noqa: BLE001 - une image illisible ne doit pas casser la boucle
            return ""

    def read_points(self, frame):
        """Retourne (texte, points du contour ou None) pour dessiner l'aperçu."""
        try:
            text, points, _ = self._detector.detectAndDecode(frame)
            return text or "", points
        except Exception:  # noqa: BLE001
            return "", None
