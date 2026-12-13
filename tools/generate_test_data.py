"""Génère des données de test (21 jours d'historique) et entraîne le modèle ML.

Usage :  python tools/generate_test_data.py [nombre_de_jours]
Les lignes générées sont marquées source='test' (supprimables depuis l'espace admin).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config  # noqa: E402
from database.connection import Database  # noqa: E402
from database.repositories import Repositories  # noqa: E402
from database.seed_data import generate_history  # noqa: E402
from machine_learning.data_preparation import demand_dataframe  # noqa: E402
from machine_learning.trainer import train_model  # noqa: E402


def main() -> None:
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 21
    db = Database(config.DB_PATH)
    db.connect()
    repos = Repositories(db)
    n = generate_history(db, days=days)
    repos.daily.refresh_all()
    print(f"{n} appels de test générés sur {days} jours.")
    report = train_model(demand_dataframe(repos.calls.dataframe()))
    print(report.message, f"(précision {report.accuracy:.0%})" if report.accuracy is not None else "")
    db.close()


if __name__ == "__main__":
    main()
