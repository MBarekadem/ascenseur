"""Contrôleur du mode urgence : présence -> lecture du QR code -> validation -> activation."""
import threading
from typing import Callable, Optional

import config
from camera import qr_reader
from core.event_bus import Events
from database.connection import DatabaseError


class EmergencyController:
    def __init__(self, app):
        self.app = app
        self.busy = False
        self._cancel = threading.Event()
        self._event_id: Optional[int] = None
        app.bus.subscribe(Events.EMERGENCY_OFF, self._on_emergency_off)

    def _log(self, floor, qr_valid, status, details=""):
        try:
            return self.app.repos.emergency.insert(self.app.clock.now(), floor, qr_valid, status, details)
        except DatabaseError:
            return None

    def cancel(self) -> None:
        self._cancel.set()

    def start(self, floor: int, on_status: Callable[[str, str], None]) -> bool:
        """Lance la procédure. on_status(texte, niveau) est appelé dans le thread principal."""
        eng = self.app.engine
        if not eng.building.is_valid(floor):
            on_status("Étage invalide", "danger")
            return False
        if not eng.running:
            on_status("Simulation arrêtée", "danger")
            return False
        if self.busy:
            on_status("Une procédure d'urgence est déjà en cours", "warning")
            return False
        if eng.mode.name == "EMERGENCY":
            on_status("Une urgence est déjà active", "warning")
            return False

        self.busy = True
        self._cancel.clear()
        runner, camera = self.app.runner, self.app.camera

        def worker():
            runner.post(on_status, "Étape 1/2 : vérification de la présence (2 s)…", "info")
            presence = camera.check_presence(config.PRESENCE_CHECK_SECONDS)
            if not presence.detected:
                return ("no_presence", None)
            runner.post(on_status, "Étape 2/2 : présentez le QR code d'urgence à la caméra…", "info")
            payload = camera.read_qr(config.QR_READ_TIMEOUT, self._cancel)
            return ("qr", payload)

        def done(result):
            self.busy = False
            kind, payload = result
            if kind == "no_presence":
                self._log(floor, False, "annule", "aucune personne détectée")
                on_status("Aucune personne détectée : procédure annulée", "warning")
            elif self._cancel.is_set():
                self._log(floor, False, "annule", "annulé par l'utilisateur")
                on_status("Procédure annulée", "warning")
            elif payload is None:
                self._log(floor, False, "expire", "aucun QR code lu")
                on_status("Aucun QR code lu : procédure expirée", "warning")
            elif not qr_reader.validate_payload(payload):
                self._log(floor, False, "refuse", "QR code non autorisé (tentative journalisée)")
                self.app.say("Tentative d'activation de l'urgence REFUSÉE : QR code invalide", "danger")
                on_status("QR code invalide : activation refusée", "danger")
            else:
                ok, msg = self.app.engine.activate_emergency(floor)
                if ok:
                    self._event_id = self._log(floor, True, "active", "QR code valide")
                    on_status("QR code valide : mode urgence activé", "success")
                else:
                    on_status(msg, "warning")

        def failed(exc):
            self.busy = False
            on_status(f"Erreur caméra : {exc}", "danger")

        runner.submit(worker, done, failed)
        return True

    def _on_emergency_off(self, floor, cancelled, resumed):
        if self._event_id is not None:
            try:
                self.app.repos.emergency.finish(self._event_id, "annule" if cancelled else "terminee",
                                                self.app.clock.now(), floor)
            except DatabaseError:
                pass
            self._event_id = None
