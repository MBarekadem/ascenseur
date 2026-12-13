import random
from dataclasses import dataclass


@dataclass
class Passenger:
    """Représente une personne présente dans la cabine."""
    passenger_id: int
    weight: float


class WeightSensor:
    """Simulation d'un capteur de poids pour la cabine."""

    def __init__(self, min_weight=45, max_weight=100):
        self.min_weight = min_weight
        self.max_weight = max_weight

        self._passengers = {}
        self._next_id = 1

    @property
    def total_weight(self):
        """Retourne le poids total des personnes dans la cabine."""
        return round(
            sum(p.weight for p in self._passengers.values()), 1
        )

    @property
    def passenger_count(self):
        return len(self._passengers)

    @property
    def passengers(self):
        return list(self._passengers.values())

    def passenger_boarding(self, weight=None):
        """Ajoute une personne dans la cabine."""

        if weight is None:
            weight = random.randint(
                self.min_weight,
                self.max_weight
            )

        if weight <= 0:
            raise ValueError("Le poids doit être positif.")

        passenger = Passenger(
            passenger_id=self._next_id,
            weight=float(weight)
        )

        self._passengers[self._next_id] = passenger
        self._next_id += 1

        return passenger

    def passenger_leaving(self, passenger_id=None):
        """Retire une personne de la cabine."""

        if not self._passengers:
            return None

        if passenger_id is None:
            passenger_id = next(iter(self._passengers))

        return self._passengers.pop(passenger_id, None)

    def reset(self):
        """Réinitialise le capteur."""
        self._passengers.clear()
        self._next_id = 1