"""Étages et bâtiment."""
from dataclasses import dataclass
import config


@dataclass(frozen=True)
class Floor:
    number: int
    label: str


class Building:
    """Bâtiment de 10 niveaux : RDC + 9 étages."""

    def __init__(self, labels=None):
        labels = labels or config.FLOOR_LABELS
        self.floors = [Floor(i, lab) for i, lab in enumerate(labels)]

    @property
    def count(self) -> int:
        return len(self.floors)

    @property
    def max_floor(self) -> int:
        return self.count - 1

    def is_valid(self, floor) -> bool:
        return isinstance(floor, int) and not isinstance(floor, bool) and 0 <= floor < self.count

    def label(self, floor: int) -> str:
        return self.floors[floor].label if self.is_valid(floor) else "?"
