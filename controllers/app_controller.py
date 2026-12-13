"""Contrôleur principal : assemble tous les modules (racine de composition)."""
import logging

import config
from algorithms.wait_estimator import estimate_wait
from camera.camera_service import CameraManager
from controllers.admin_controller import AdminController
from controllers.emergency_controller import EmergencyController
from controllers.ml_controller import MLController
from controllers.passenger_controller import PassengerController
from core import sound
from core.async_runner import AsyncRunner
from core.clock import Clock
from core.event_bus import EventBus, Events
from core.logger import setup_logging
from database.connection import Database, DatabaseError
from database.repositories import EngineStore, Repositories
from models.enums import CabinState, Direction, Mode
from models.simulation_engine import SimulationEngine

log = logging.getLogger(__name__)


class AppController:
    def __init__(self, camera_authorized: bool = False, db_path=config.DB_PATH):
        setup_logging()
        self.bus = EventBus()
        self.clock = Clock()
        self.runner = AsyncRunner()
        self.startup_messages: list[str] = []
        self.bus.subscribe(Events.OVERLOAD_ALARM, lambda **_: sound.beep())   # alarme de surcharge

        # Base de données (repli en mémoire si le fichier est inaccessible)
        self.db = Database(db_path)
        try:
            self.db.connect()
        except DatabaseError as exc:
            self.startup_messages.append(f"{exc}\nLes données ne seront PAS conservées cette session.")
            self.db = Database(":memory:")
            self.db.connect()
        self.repos = Repositories(self.db)
        self.store = EngineStore(self.repos, self.clock)

        self.engine = SimulationEngine(self.bus, self.clock, self.store)
        try:
            restored, dropped = self.engine.restore(self.repos.calls.load_active())
            if restored:
                self.startup_messages.append(f"{restored} appel(s) en attente restauré(s) depuis la base.")
        except DatabaseError:
            log.warning("Restauration des appels impossible")

        self.camera = CameraManager()
        self.camera.configure(camera_authorized)

        self.passenger = PassengerController(self)
        self.emergency = EmergencyController(self)
        self.admin = AdminController(self)
        self.ml = MLController(self)

    # --- boucle ------------------------------------------------------------------
    def step(self, dt: float) -> None:
        self.engine.tick(dt)
        self.runner.pump()
        self.ml.periodic(dt)

    def say(self, text: str, level: str = "info") -> None:
        self.bus.publish(Events.MESSAGE, text=text, level=level)

    def toggle_simulation(self) -> bool:
        self.engine.set_running(not self.engine.running)
        return self.engine.running

    def estimate_wait(self, floor: int, direction):
        return estimate_wait(self.engine, floor, direction)

    def snapshot(self) -> dict:
        """État lisible par les vues (aucune vue ne touche directement au modèle)."""
        e, c = self.engine, self.engine.cabin
        direction = c.moving_dir if c.state == CabinState.MOVING else Direction.IDLE
        marks: dict = {}                             # marqueurs pour l'animation, par étage

        def mark(f):
            return marks.setdefault(f, {"up": None, "down": None, "dest": False, "emergency": False})

        for call in e.calls:
            key = "up" if call.direction == Direction.UP else "down"
            mark(call.origin)[key] = "suspended" if call.status.name == "SUSPENDED" else "pending"
        for p in e.passengers:
            if p.destination is not None:
                mark(p.destination)["dest"] = True
        if e.emergency_call is not None:
            ep = e.emergency_passenger()
            if ep is None:
                mark(e.emergency_call.origin)["emergency"] = True
            elif ep.destination is not None:
                mark(ep.destination)["emergency"] = True
        awaiting = e.awaiting()
        return {
            "position": c.position,
            "door_progress": c.door_progress,
            "marks": marks,
            "floor": c.floor,
            "floor_label": config.FLOOR_LABELS[c.floor],
            "direction": direction,
            "state": c.state,
            "doors": c.doors,
            "pending": e.pending_count,
            "mode": e.mode,
            "running": e.running,
            "passengers": list(e.passengers),
            "n_passengers": len(e.passengers),
            "total_weight": e.total_weight,
            "max_weight": config.MAX_WEIGHT_KG,
            "overloaded": e.overloaded,
            "has_emergency_passenger": e.emergency_passenger() is not None,
            "awaiting_destination": bool(awaiting),
            "n_awaiting": len(awaiting),
            "valid_dests": e.valid_destinations(),
            "select_timer": min((p.select_timer for p in awaiting), default=0.0),
            "auto_target": e.auto_target,
            "clock": self.clock.now(),
            "clock_speed": self.clock.speed,
        }

    def shutdown(self) -> None:
        try:
            self.camera.stop()
            self.repos.daily.refresh(self.clock.now().date().isoformat())
        except Exception:  # noqa: BLE001
            pass
        self.db.close()
