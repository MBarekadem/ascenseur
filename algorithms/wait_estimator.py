"""Estimation du temps d'attente (secondes) avant la prise en charge à un étage, pour un sens donné.

On simule l'ordre SCAN réel (destinations + appels ▲▼) :
 - chaque arrêt coûte ouverture + maintien + fermeture des portes ;
 - la destination d'une personne prise en charge est inconnue : on suppose un trajet moyen
   de ASSUMED_TRIP_FLOORS étages dans son sens (hypothèse documentée dans le README).
"""
from typing import Optional

import config
from algorithms.scan import scan_next_stop
from models.enums import CabinState, Direction, Mode

DWELL = config.DOOR_OPEN_DURATION + config.DOOR_HOLD_TIME + config.DOOR_CLOSE_DURATION
TPF = config.TIME_PER_FLOOR


def estimate_wait(engine, floor: int, direction: Direction) -> Optional[float]:
    """Secondes avant l'arrivée de la cabine à `floor` pour un appel de sens `direction`
    (None si le mode urgence suspend les appels normaux)."""
    if engine.mode == Mode.EMERGENCY:
        return None
    cabin = engine.cabin
    t = 0.0
    if cabin.state == CabinState.MOVING:
        cur = cabin.segment_target
        t += abs(cabin.segment_target - cabin.position) * TPF
        d = cabin.moving_dir
    else:
        cur, d = cabin.floor, cabin.scan_dir
        if cabin.state == CabinState.DOORS_OPENING:
            t += (1 - cabin.door_progress) * config.DOOR_OPEN_DURATION \
                 + config.DOOR_HOLD_TIME + config.DOOR_CLOSE_DURATION
        elif cabin.state == CabinState.DOORS_OPEN:
            t += max(cabin.hold_timer, 0.0) + config.DOOR_CLOSE_DURATION
        elif cabin.state == CabinState.DOORS_CLOSING:
            t += cabin.door_progress * config.DOOR_CLOSE_DURATION

    dests, up, down = (set(s) for s in engine.stop_sets())
    (up if direction == Direction.UP else down).add(floor)      # l'appel (réel ou hypothétique)

    for _ in range(80):
        target, d = scan_next_stop(cur, d, dests, up, down)
        if target is None:
            return None
        t += abs(target - cur) * TPF
        if target == floor and d == direction:
            return round(t, 1)
        t += DWELL
        dests.discard(target)
        served = up if d == Direction.UP else down
        if target in served:                                    # personne prise en charge
            served.discard(target)
            step = config.ASSUMED_TRIP_FLOORS if d == Direction.UP else -config.ASSUMED_TRIP_FLOORS
            guess = max(0, min(config.MAX_FLOOR, target + step))
            if guess != target:
                dests.add(guess)
        cur = target
    return None
