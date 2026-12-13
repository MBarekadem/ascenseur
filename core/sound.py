"""Alarme sonore (bip). Windows : winsound ; autres systèmes : caractère de contrôle « bell »."""
import sys
import threading


def beep(freq: int = 1000, ms: int = 350) -> None:
    def _play():
        try:
            if sys.platform.startswith("win"):
                import winsound
                winsound.Beep(freq, ms)
            else:
                sys.stdout.write("\a")
                sys.stdout.flush()
        except Exception:  # noqa: BLE001 - le son ne doit jamais bloquer la simulation
            pass
    threading.Thread(target=_play, daemon=True).start()