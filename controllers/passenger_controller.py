"""Contrôleur passager : appels externes ▲/▼ (avec vérification caméra) et destinations."""
import config
from core.event_bus import Events
from database.connection import DatabaseError
from models.enums import Direction

DIR_NAME = {Direction.UP: "montée", Direction.DOWN: "descente"}


class PassengerController:
    def __init__(self, app):
        self.app = app
        self.checking: tuple | None = None           # (étage, sens) en cours de vérification
        self.status_text = "Prêt"

    @property
    def engine(self):
        return self.app.engine

    def call_from_floor(self, floor: int, direction: Direction, on_message=None) -> tuple[bool, str]:
        """Appel externe : la caméra vérifie la présence pendant 2 s avant de valider l'appel."""
        def notify(text):
            self.status_text = text
            if on_message:
                on_message(text)

        eng = self.engine
        if not eng.building.is_valid(floor):
            notify(f"Étage invalide : {floor}")
            return False, self.status_text
        err = eng._check_direction(floor, direction)
        if err:
            notify(err)
            return False, self.status_text
        if not eng.running:
            notify("Simulation arrêtée : démarrez-la pour lancer un appel")
            return False, self.status_text
        if self.checking is not None:
            notify("Une vérification de présence est déjà en cours")
            return False, self.status_text
        label = config.FLOOR_LABELS[floor]
        if any(c.origin == floor and c.direction == direction for c in eng.calls):
            notify(f"Un appel ({DIR_NAME[direction]}) est déjà en attente à l'étage {label}")
            return False, self.status_text

        self.checking = (floor, direction)
        notify(f"Vérification de présence à l'étage {label} ({config.PRESENCE_CHECK_SECONDS:.0f} s)…")

        def done(result):
            self.checking = None
            try:
                self.app.repos.presence.insert(self.app.clock.now(), floor, result.ratio,
                                               result.detected, result.source)
            except DatabaseError:
                pass
            if result.detected:
                ok, msg, _ = eng.add_external_call(floor, direction, presence_verified=True)
                notify(msg if not ok else
                       f"Présence confirmée : appel {DIR_NAME[direction]} enregistré à l'étage {label}")
            else:
                eng.record_cancelled_call(floor, direction)
                notify("Aucune personne détectée : appel annulé")
            self.app.bus.publish(Events.DATA_CHANGED)

        def failed(exc):
            self.checking = None
            eng.record_cancelled_call(floor, direction, "erreur caméra")
            notify(f"Erreur caméra : {exc}")

        self.app.runner.submit(lambda: self.app.camera.check_presence(config.PRESENCE_CHECK_SECONDS),
                               done, failed)
        return True, self.status_text
    def offload_passenger(self) -> tuple[bool, str]:
        """Un passager sort de la cabine (levée de la surcharge)."""
        ok, msg = self.engine.offload_passenger()
        self.status_text = msg
        return ok, msg

    def select_destination(self, floor: int) -> tuple[bool, str]:
        ok, msg = self.engine.add_internal_call(floor)
        self.status_text = msg
        return ok, msg
