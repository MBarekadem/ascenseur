"""Cabine d'ascenseur : position, portes et mécanique physique.

La cabine applique des règles de sécurité strictes :
 - elle ne peut pas bouger si les portes ne sont pas totalement fermées ;
 - les portes ne peuvent pas s'ouvrir si la cabine n'est pas exactement à un étage.
"""
import config
from models.enums import CabinState, Direction, DoorState


class SafetyError(RuntimeError):
    """Violation d'une règle de sécurité de la simulation."""


class Elevator:
    def __init__(self, floor: int = 0):
        self.position = float(floor)            # position continue (en étages)
        self.state = CabinState.IDLE
        self.moving_dir = Direction.IDLE        # direction du mouvement en cours
        self.scan_dir = Direction.UP            # direction mémorisée par SCAN
        self.door_progress = 0.0                # 0 = fermées, 1 = ouvertes
        self.hold_timer = 0.0                   # temps restant portes ouvertes
        self.segment_target = floor             # prochain étage atteint

    # --- état dérivé ----------------------------------------------------------
    @property
    def floor(self) -> int:
        return int(round(self.position))

    @property
    def at_floor(self) -> bool:
        return abs(self.position - round(self.position)) < 1e-6

    @property
    def doors(self) -> DoorState:
        if self.door_progress <= 0.0:
            return DoorState.CLOSED
        if self.door_progress >= 1.0:
            return DoorState.OPEN
        return DoorState.OPENING if self.state == CabinState.DOORS_OPENING else DoorState.CLOSING

    @property
    def doors_closed(self) -> bool:
        return self.door_progress <= 0.0

    # --- mécanique ---------------------------------------------------------------
    def start_move(self, direction: Direction) -> None:
        if not self.doors_closed:
            raise SafetyError("Déplacement interdit : portes non fermées")
        if not self.at_floor:
            raise SafetyError("Démarrage impossible entre deux étages")
        self.state = CabinState.MOVING
        self.moving_dir = direction
        self.segment_target = self.floor + (1 if direction == Direction.UP else -1)

    def move(self, dt: float):
        """Avance vers le prochain étage. Retourne l'étage atteint, sinon None."""
        if not self.doors_closed:
            raise SafetyError("Déplacement interdit : portes non fermées")
        step = dt / config.TIME_PER_FLOOR
        delta = self.segment_target - self.position
        if abs(delta) <= step:
            self.position = float(self.segment_target)
            return self.segment_target
        self.position += step if delta > 0 else -step
        return None

    def open_doors(self, dt: float) -> bool:
        if not self.at_floor:
            raise SafetyError("Ouverture interdite entre deux étages")
        self.door_progress = min(1.0, self.door_progress + dt / config.DOOR_OPEN_DURATION)
        return self.door_progress >= 1.0

    def close_doors(self, dt: float) -> bool:
        self.door_progress = max(0.0, self.door_progress - dt / config.DOOR_CLOSE_DURATION)
        return self.door_progress <= 0.0
