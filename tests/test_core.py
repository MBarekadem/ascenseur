"""Tests unitaires du cœur (sans interface) : python -m unittest discover -s tests -v"""
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config  # noqa: E402
from algorithms.scan import scan_next_stop  # noqa: E402
from algorithms.wait_estimator import estimate_wait  # noqa: E402
from camera import qr_reader  # noqa: E402
from core.clock import Clock  # noqa: E402
from core.event_bus import EventBus  # noqa: E402
from database.connection import Database  # noqa: E402
from database.repositories import EngineStore, Repositories  # noqa: E402
from database.seed_data import generate_history  # noqa: E402
from machine_learning import auto_positioning  # noqa: E402
from machine_learning.data_preparation import demand_dataframe  # noqa: E402
from machine_learning.predictor import ModelPredictor  # noqa: E402
from machine_learning.trainer import train_model  # noqa: E402
from models.elevator import SafetyError  # noqa: E402
from models.enums import CabinState, CallStatus, Direction, Mode  # noqa: E402
from models.simulation_engine import SimulationEngine  # noqa: E402


def make_engine(with_db=True):
    bus, clock = EventBus(), Clock()
    repos = None
    store = None
    if with_db:
        db = Database(":memory:")
        db.connect()
        repos = Repositories(db)
        store = EngineStore(repos, clock)
    return SimulationEngine(bus, clock, store), repos


def run(engine, seconds, dt=0.05):
    for _ in range(int(seconds / dt)):
        engine.tick(dt)


def run_until(engine, cond, limit=120, dt=0.05):
    t = 0
    while not cond() and t < limit:
        engine.tick(dt)
        t += dt
    return cond()


UP, DOWN = Direction.UP, Direction.DOWN


def board(e, floor, direction, dest):
    """Appel ▲/▼ à `floor`, attend la montée du passager puis choisit sa destination."""
    assert e.add_external_call(floor, direction)[0]
    n = len(e.passengers)
    assert run_until(e, lambda: len(e.passengers) > n and e.cabin.floor == floor)
    ok, msg = e.add_internal_call(dest)
    assert ok, msg


class TestScan(unittest.TestCase):
    def test_serves_same_direction_first(self):
        # monte : on prend l'appel ▲ du 5 avant l'appel ▼ du 3 (qui sera servi au retour)
        self.assertEqual(scan_next_stop(2, UP, set(), {5}, {3}), (5, UP))

    def test_turnaround_at_farthest_down_call(self):
        # seuls des appels ▼ au-dessus : on va au plus haut, puis on inverse
        self.assertEqual(scan_next_stop(2, UP, set(), set(), {4, 8}), (8, UP))
        self.assertEqual(scan_next_stop(8, UP, set(), set(), {4, 8}), (8, DOWN))
        self.assertEqual(scan_next_stop(8, DOWN, set(), set(), {4}), (4, DOWN))

    def test_destinations_any_direction(self):
        self.assertEqual(scan_next_stop(3, UP, {6}, set(), set()), (6, UP))
        self.assertEqual(scan_next_stop(3, DOWN, {1}, set(), set()), (1, DOWN))

    def test_reverse_only_when_nothing_ahead(self):
        self.assertEqual(scan_next_stop(6, UP, {2}, set(), set()), (2, DOWN))
        self.assertEqual(scan_next_stop(1, DOWN, set(), {5}, set()), (5, UP))

    def test_stop_here_with_matching_direction(self):
        self.assertEqual(scan_next_stop(4, UP, set(), {4}, set()), (4, UP))
        self.assertEqual(scan_next_stop(4, UP, set(), set(), {4}), (4, DOWN))   # ▼ ici : on bascule
        self.assertEqual(scan_next_stop(4, UP, set(), set(), set())[0], None)


class TestEngine(unittest.TestCase):
    def test_full_trip_and_persistence(self):
        e, repos = make_engine()
        board(e, 4, UP, 8)
        self.assertTrue(run_until(e, lambda: not e.passengers))
        self.assertEqual(e.cabin.floor, 8)
        run_until(e, lambda: e.cabin.state == CabinState.IDLE)
        rows = {r["call_type"]: r for r in repos.calls.list()}
        self.assertEqual(rows["externe"]["status"], "traite")
        self.assertEqual(rows["externe"]["direction"], "haut")
        self.assertEqual(rows["interne"]["status"], "traite")
        self.assertGreater(len(repos.movements.list()), 0)

    def test_invalid_inputs(self):
        e, _ = make_engine()
        self.assertFalse(e.add_external_call(12, UP)[0])
        self.assertFalse(e.add_external_call(0, DOWN)[0])      # pas de descente depuis le RDC
        self.assertFalse(e.add_external_call(9, UP)[0])        # pas de montée depuis le 9e
        self.assertTrue(e.add_external_call(3, UP)[0])
        self.assertFalse(e.add_external_call(3, UP)[0])        # doublon
        self.assertTrue(e.add_external_call(3, DOWN)[0])       # autre sens : accepté
        self.assertFalse(e.add_internal_call(5)[0])            # personne à bord

    def test_multiple_passengers_no_capacity(self):
        e, _ = make_engine()
        board(e, 2, UP, 9)
        board(e, 5, UP, 8)
        board(e, 6, UP, 7)
        self.assertEqual(len(e.passengers), 3)                 # 3 personnes en même temps
        order = []
        e.bus.subscribe("passenger_exited", lambda floor: order.append(floor))
        self.assertTrue(run_until(e, lambda: not e.passengers))
        self.assertEqual(order, [7, 8, 9])                     # SCAN : on dépose dans l'ordre de la route

    def test_direction_rules_and_destination_validation(self):
        e, _ = make_engine()
        e.add_external_call(5, UP)
        run_until(e, lambda: e.passengers and e.cabin.floor == 5)
        self.assertFalse(e.add_internal_call(2)[0])            # demandé ▲ : pas de destination en dessous
        self.assertEqual(e.valid_destinations(), {6, 7, 8, 9})
        self.assertTrue(e.add_internal_call(7)[0])

    def test_scan_groups_same_direction(self):
        # cabine au RDC : appels ▲8, ▼6, ▲3 -> montée : 3 puis 8 ; le ▼6 est pris au retour
        e, _ = make_engine()
        for f, d in ((8, UP), (6, DOWN), (3, UP)):
            e.add_external_call(f, d)
        stops = []
        e.bus.subscribe("passenger_boarded", lambda floor, emergency: stops.append(floor))
        for _ in range(int(150 / 0.05)):
            e.tick(0.05)
            if e.awaiting() and e.cabin.state == CabinState.DOORS_OPEN:
                e.add_internal_call(min(e.valid_destinations()))
            if len(stops) == 3 and not e.passengers:
                break
        self.assertEqual(stops, [3, 8, 6])

    def test_down_call_served_on_way_down(self):
        e, _ = make_engine()
        e.add_external_call(7, DOWN)
        stops = []
        e.bus.subscribe("passenger_boarded", lambda floor, emergency: stops.append(floor))
        self.assertTrue(run_until(e, lambda: e.passengers))
        self.assertEqual(stops, [7])
        self.assertEqual(e.passengers[0].direction, DOWN)
        self.assertFalse(e.add_internal_call(9)[0])
        self.assertTrue(e.add_internal_call(2)[0])

    def test_doors_never_open_while_moving(self):
        e, _ = make_engine()
        e.add_external_call(9, DOWN)
        for _ in range(int(40 / 0.05)):
            e.tick(0.05)
            if e.cabin.state == CabinState.MOVING:
                self.assertTrue(e.cabin.doors_closed)
        with self.assertRaises(SafetyError):
            e.cabin.door_progress = 0.5
            e.cabin.move(0.1)

    def test_emergency_flow_with_passenger_on_board(self):
        e, repos = make_engine()
        board(e, 1, UP, 9)                                     # un passager est déjà à bord
        e.add_external_call(6, UP)
        self.assertTrue(e.activate_emergency(7)[0])
        self.assertEqual(e.mode, Mode.EMERGENCY)
        self.assertTrue(all(c.status == CallStatus.SUSPENDED for c in e.calls))
        self.assertTrue(all(p.call.status == CallStatus.SUSPENDED for p in e.passengers))
        ok, _, c = e.add_external_call(2, UP)
        self.assertEqual(c.status, CallStatus.SUSPENDED)       # conservé mais suspendu
        self.assertTrue(run_until(e, lambda: e.emergency_passenger() is not None))
        self.assertEqual(e.cabin.floor, 7)                     # trajet direct, sans arrêt au 6
        self.assertTrue(e.add_internal_call(0)[0])
        self.assertTrue(run_until(e, lambda: e.mode == Mode.NORMAL))
        self.assertEqual(e.cabin.floor, 0)
        self.assertTrue(all(c.status == CallStatus.PENDING for c in e.calls))     # appels repris
        self.assertTrue(all(p.call.status == CallStatus.PENDING for p in e.passengers))
        self.assertEqual(len(e.calls), 2)
        self.assertEqual([r["status"] for r in repos.calls.list() if r["call_type"] == "urgence"], ["traite"])

    def test_auto_positioning_rules_and_cancel(self):
        e, _ = make_engine()
        run(e, 6)
        self.assertTrue(e.is_free(config.AUTO_POSITION_IDLE_DELAY))
        self.assertTrue(e.request_auto_position(5))
        run(e, 2)
        self.assertEqual(e.cabin.state, CabinState.MOVING)
        self.assertTrue(e.cabin.doors_closed)
        e.add_external_call(1, UP)                             # un vrai appel annule l'auto
        self.assertIsNone(e.auto_target)
        self.assertTrue(run_until(e, lambda: e.passengers))
        self.assertEqual(e.cabin.floor, 1)

    def test_auto_refused_when_busy(self):
        e, _ = make_engine()
        run(e, 6)
        e.add_external_call(3, UP)
        self.assertFalse(e.request_auto_position(5))
        e2, _ = make_engine()
        run(e2, 6)
        e2.activate_emergency(2)
        self.assertFalse(e2.request_auto_position(5))

    def test_wait_estimate(self):
        e, _ = make_engine()
        self.assertEqual(estimate_wait(e, 4, UP), round(4 * config.TIME_PER_FLOOR, 1))
        e.add_external_call(2, UP)
        self.assertGreater(estimate_wait(e, 8, UP), estimate_wait(e, 2, UP))
        self.assertGreater(estimate_wait(e, 4, DOWN), estimate_wait(e, 4, UP))   # ▼ servi au retour
        e.activate_emergency(5)
        self.assertIsNone(estimate_wait(e, 3, UP))

    def test_restore_after_restart(self):
        e, repos = make_engine()
        e.add_external_call(5, UP)
        e.add_external_call(7, DOWN)
        e2 = SimulationEngine(EventBus(), Clock(), EngineStore(repos, Clock()))
        restored, dropped = e2.restore(repos.calls.load_active())
        self.assertEqual((restored, dropped), (2, 0))
        self.assertEqual({(c.origin, c.direction) for c in e2.calls}, {(5, UP), (7, DOWN)})


class TestDatabaseAndML(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.db.connect()
        self.repos = Repositories(self.db)
        self.tmp = Path(tempfile.mkdtemp()) / "model.joblib"

    def test_insufficient_data(self):
        report = train_model(demand_dataframe(self.repos.calls.dataframe()), self.tmp)
        self.assertFalse(report.trained)
        self.assertFalse(ModelPredictor(self.tmp).is_ready)
        self.assertIsNone(ModelPredictor(self.tmp).predict(datetime.now()))

    def test_training_and_prediction(self):
        n = generate_history(self.db, days=21)
        self.assertGreater(n, 400)
        report = train_model(demand_dataframe(self.repos.calls.dataframe()), self.tmp)
        self.assertTrue(report.trained)
        self.assertGreater(report.accuracy, 0.3)
        pred = ModelPredictor(self.tmp)
        base = datetime(2026, 3, 4)                      # un mercredi
        self.assertEqual(pred.predict(base.replace(hour=8)).floor, 0)
        self.assertEqual(pred.predict(base.replace(hour=12)).floor, 3)
        self.assertEqual(pred.predict(base.replace(hour=15)).floor, 5)
        self.assertEqual(pred.predict(datetime(2026, 3, 7, 14)).floor, 9)   # samedi

    def test_auto_decision(self):
        e, _ = make_engine()
        run(e, 6)
        generate_history(self.db, days=10)
        train_model(demand_dataframe(self.repos.calls.dataframe()), self.tmp)
        p = ModelPredictor(self.tmp).predict(datetime(2026, 3, 2, 8))
        self.assertTrue(auto_positioning.decide(e, p, True).move or e.cabin.floor == p.floor)
        self.assertFalse(auto_positioning.decide(e, p, False).move)
        self.assertFalse(auto_positioning.decide(e, None, True).move)

    def test_daily_stats_and_test_data_removal(self):
        generate_history(self.db, days=5)
        self.repos.daily.refresh_all()
        self.assertEqual(len(self.repos.daily.dataframe()), 5)
        self.repos.calls.delete_test_data()
        self.assertEqual(self.repos.calls.count(), 0)


class TestQR(unittest.TestCase):
    def test_validation(self):
        self.assertTrue(qr_reader.validate_payload(qr_reader.build_payload()))
        self.assertFalse(qr_reader.validate_payload("SMARTELEV|EMERGENCY|fake"))
        self.assertFalse(qr_reader.validate_payload("https://example.com"))
        self.assertFalse(qr_reader.validate_payload(""))


if __name__ == "__main__":
    unittest.main()
