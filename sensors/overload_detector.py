class OverloadDetector:
    """Détecteur de surcharge de la cabine."""

    def __init__(self, max_weight):
        if max_weight <= 0:
            raise ValueError(
                "Le poids maximal doit être positif."
            )

        self.max_weight = float(max_weight)

    def is_overloaded(self, current_weight):
        """Vérifie si la cabine est en surcharge."""
        return current_weight >= self.max_weight

    def percentage(self, current_weight):
        """Calcule le pourcentage de charge."""
        return min(
            100.0,
            (current_weight / self.max_weight) * 100
        )

    def remaining_weight(self, current_weight):
        """Calcule le poids restant autorisé."""
        return max(
            0.0,
            self.max_weight - current_weight
        )