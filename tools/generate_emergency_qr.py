"""Génère le QR code d'urgence valide (data/emergency_qr.png) à imprimer ou afficher devant la caméra.

Usage :  python tools/generate_emergency_qr.py
Si vous changez EMERGENCY_SECRET_KEY dans config.py, relancez ce script.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config  # noqa: E402
from camera.qr_reader import build_payload  # noqa: E402


def main() -> None:
    import qrcode
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    img = qrcode.make(build_payload(), box_size=12, border=4)
    img.save(config.EMERGENCY_QR_PATH)
    print(f"QR code d'urgence enregistré : {config.EMERGENCY_QR_PATH}")
    print(f"Contenu : {build_payload()}")


if __name__ == "__main__":
    main()
