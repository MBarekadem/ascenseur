"""Moteur de simulation : orchestre la cabine, les appels ▲▼, l'urgence et les passagers.

Il n'y a PAS de limite de capacité : plusieurs passagers peuvent être dans la cabine.
Chaque appel externe a un sens (▲ monter / ▼ descendre) ; SCAN s'en sert pour regrouper
les personnes qui vont dans le même sens et éviter les trajets inutiles.

Le moteur ne connaît ni Tkinter ni SQLite :
 - il publie des événements sur le bus ;
 - il persiste via un objet `store` optionnel (injection de dépendance).
"""
import itertools
import logging
import random
from typing import Optional

import config
from algorithms.priority import Priority, select_target
from core.event_bus import EventBus, Events
from models.call import Call
from models.elevator import Elevator
from models.enums import CabinState, CallStatus, CallType, Direction, Mode
from models.floor import Building
from models.movement import Movement
from models.passenger import Passenger

log = logging.getLogger(__name__)
DIR_NAME = {Direction.UP: "montée", Direction.DOWN: "descente"}


class SimulationEngine:
    def __init__(self, bus: EventBus, clock, store=None, building: Optional[Building] = None):
        self.bus = bus
        self.clock = clock
        self.store = store
        self.building = building or Building()
        self.cabin = Elevator(0)
        self.calls: list[Call] = []                # appels externes actifs (en attente / suspendus)
        self.passengers: list[Passenger] = []      # personnes dans la cabine (sans limite)
        self.mode = Mode.NORMAL
        self.emergency_call: Optional[Call] = None
        self.auto_target: Optional[int] = None
        self.running = True
        self.time = 0.0                            # temps moteur (s), n'avance que si la simulation tourne
        self.idle_time = 0.0
        self._trip: Optional[dict] = None
        self._overload_timer = 0.0
        self._alarm_timer = 0.0
        self._was_overloaded = False
        self._ids = itertools.count(1)

    # ==========================================================================
    # Lecture d'état
    # ==========================================================================
    def emergency_passenger(self) -> Optional[Passenger]:
        return next((p for p in self.passengers if p.emergency), None)

    def awaiting(self) -> list[Passenger]:
        """Passagers qui doivent encore choisir leur destination (urgence en premier)."""
        waiting = [p for p in self.passengers if p.destination is None]
        return sorted(waiting, key=lambda p: not p.emergency)

    def stop_sets(self) -> tuple[set, set, set]:
        """(destinations, appels ▲, appels ▼) des demandes normales actives."""
        dests = {p.destination for p in self.passengers
                 if p.destination is not None and not p.emergency}
        pend = [c for c in self.calls if c.status == CallStatus.PENDING and c.call_type == CallType.EXTERNAL]
        up = {c.origin for c in pend if c.direction == Direction.UP}
        down = {c.origin for c in pend if c.direction == Direction.DOWN}
        return dests, up, down

    def waiting_calls(self) -> list[Call]:
        """Tous les appels en cours de traitement (pour l'affichage)."""
        result = list(self.calls)
        if self.emergency_call is not None:
            result.append(self.emergency_call)
        result += [p.call for p in self.passengers if p.call is not None and not p.emergency]
        return result

    @property
    def pending_count(self) -> int:
        return len(self.waiting_calls())

    def valid_destinations(self) -> set[int]:
        """Étages que le prochain passager en attente de choix peut sélectionner."""
        waiting = self.awaiting()
        if not waiting:
            return set()
        p = waiting[0]
        floors = set(range(self.building.count)) - {self.cabin.floor}
        if p.direction == Direction.UP:
            floors = {f for f in floors if f > p.origin}
        elif p.direction == Direction.DOWN:
            floors = {f for f in floors if f < p.origin}
        return floors

    def is_free(self, min_idle: float = 0.0) -> bool:
        """Conditions du repositionnement automatique (spécification §8.4)."""
        return (self.running and self.mode == Mode.NORMAL and not self.calls
                and not self.passengers and self.cabin.state == CabinState.IDLE
                and self.cabin.doors_closed and self.idle_time >= min_idle)

    # ==========================================================================
    # Contrôle de la simulation
    # ==========================================================================
    def set_running(self, running: bool) -> None:
        if running != self.running:
            self.running = running
            self._say("Simulation démarrée" if running else "Simulation arrêtée")
            self.bus.publish(Events.SIM_STATE, running=running)

    def restore(self, calls: list[Call]) -> tuple[int, int]:
        """Recharge les appels enregistrés avant la fermeture. Retourne (restaurés, annulés)."""
        restored = dropped = 0
        for c in calls:
            if c.call_type == CallType.EXTERNAL and c.is_active:
                if c.direction is None:             # anciennes données sans sens
                    c.direction = Direction.DOWN if c.origin >= self.building.max_floor else Direction.UP
                changed = c.status != CallStatus.PENDING
                c.status = CallStatus.PENDING
                c.created_t = self.time
                self.calls.append(c)
                restored += 1
                if changed:
                    self._persist_update(c)
            else:                                   # passager disparu : appel impossible à reprendre
                c.status = CallStatus.CANCELLED
                self._persist_update(c)
                dropped += 1
        return restored, dropped

    # ==========================================================================
    # Actions utilisateur
    # ==========================================================================
    def _check_direction(self, floor: int, direction) -> Optional[str]:
        if direction not in (Direction.UP, Direction.DOWN):
            return "Sens invalide : choisissez montée ou descente"
        if direction == Direction.DOWN and floor <= 0:
            return "Impossible de descendre depuis le RDC"
        if direction == Direction.UP and floor >= self.building.max_floor:
            return "Impossible de monter depuis le dernier étage"
        return None

    def add_external_call(self, floor: int, direction: Optional[Direction] = None,
                          presence_verified: bool = True):
        """Appel externe ▲/▼ (après vérification de présence). Retourne (ok, message, appel)."""
        if not self.building.is_valid(floor):
            return False, f"Étage invalide : {floor}", None
        if direction is None:                       # compatibilité : sens par défaut
            direction = Direction.DOWN if floor >= self.building.max_floor else Direction.UP
        err = self._check_direction(floor, direction)
        if err:
            return False, err, None
        if not self.running:
            return False, "La simulation est arrêtée", None
        label = self.building.label(floor)
        if any(c.origin == floor and c.direction == direction for c in self.calls):
            return False, f"Un appel ({DIR_NAME[direction]}) est déjà enregistré à l'étage {label}", None
        status = CallStatus.SUSPENDED if self.mode == Mode.EMERGENCY else CallStatus.PENDING
        call = Call(origin=floor, call_type=CallType.EXTERNAL, status=status, direction=direction,
                    created_at=self.clock.now(), created_t=self.time, presence_verified=presence_verified)
        self._persist_new(call)
        self.calls.append(call)
        if status == CallStatus.SUSPENDED:
            self._say(f"Appel {DIR_NAME[direction]} à l'étage {label} enregistré mais suspendu (mode urgence)")
            return True, "Appel enregistré, suspendu pendant le mode urgence", call
        self._say(f"Appel externe validé : étage {label}, {DIR_NAME[direction]}")
        if self.auto_target is not None:           # un vrai appel prime sur le repositionnement
            self.auto_target = None
            self.bus.publish(Events.AUTO_POSITION, active=False)
            self._say("Repositionnement automatique annulé : un appel est arrivé")
        return True, "Appel enregistré", call

    def record_cancelled_call(self, floor: int, direction: Optional[Direction] = None,
                              reason: str = "aucune présence détectée") -> Optional[Call]:
        """Enregistre un appel annulé (vérification de présence négative)."""
        if not self.building.is_valid(floor):
            return None
        call = Call(origin=floor, call_type=CallType.EXTERNAL, status=CallStatus.CANCELLED,
                    direction=direction, created_at=self.clock.now(), created_t=self.time,
                    presence_verified=False)
        self._persist_new(call)
        self._say(f"Appel à l'étage {self.building.label(floor)} annulé : {reason}", "warning")
        return call

    def add_internal_call(self, destination: int):
        """Destination choisie depuis la cabine par le prochain passager en attente."""
        if not self.building.is_valid(destination):
            return False, f"Étage invalide : {destination}"
        waiting = self.awaiting()
        if not waiting:
            return False, "Aucun passager n'attend de choisir une destination"
        p = waiting[0]
        if destination == self.cabin.floor:
            return False, "Vous êtes déjà à cet étage"
        if p.direction == Direction.UP and destination <= p.origin:
            return False, "Vous avez demandé la montée : choisissez un étage supérieur"
        if p.direction == Direction.DOWN and destination >= p.origin:
            return False, "Vous avez demandé la descente : choisissez un étage inférieur"
        if p.emergency and self.emergency_call is not None:
            call = self.emergency_call
            call.destination = destination
            self._persist_update(call)
        else:
            status = CallStatus.SUSPENDED if self.mode == Mode.EMERGENCY else CallStatus.PENDING
            call = Call(origin=p.origin, call_type=CallType.INTERNAL, destination=destination,
                        status=status, direction=p.direction, created_at=self.clock.now(),
                        created_t=self.time)
            self._persist_new(call)
        p.call = call
        p.destination = destination
        if self.cabin.state == CabinState.DOORS_OPEN and not self.awaiting():
            self.cabin.hold_timer = min(self.cabin.hold_timer, config.DEST_SELECTED_HOLD)
        self._say(f"Destination choisie : étage {self.building.label(destination)}")
        return True, "Destination enregistrée"

    def activate_emergency(self, floor: int):
        """Active le mode urgence (la validation du QR code est faite en amont)."""
        if not self.building.is_valid(floor):
            return False, f"Étage invalide : {floor}"
        if self.mode == Mode.EMERGENCY:
            return False, "Une urgence est déjà en cours"
        if not self.running:
            return False, "La simulation est arrêtée"
        self.mode = Mode.EMERGENCY
        self.auto_target = None
        call = Call(origin=floor, call_type=CallType.EMERGENCY, created_at=self.clock.now(),
                    created_t=self.time)
        self._persist_new(call)
        self.emergency_call = call
        suspendable = list(self.calls) + [p.call for p in self.passengers if p.call is not None]
        for c in suspendable:                      # appels normaux suspendus mais conservés
            if c.status == CallStatus.PENDING:
                c.status = CallStatus.SUSPENDED
                self._persist_update(c)
        self.bus.publish(Events.EMERGENCY_ON, floor=floor)
        self._say(f"MODE URGENCE activé à l'étage {self.building.label(floor)}", "danger")
        return True, "Mode urgence activé"

    def request_auto_position(self, floor: int) -> bool:
        """Demande de repositionnement ML ; refusé si les règles ne sont pas toutes remplies."""
        if not self.building.is_valid(floor) or not self.is_free(config.AUTO_POSITION_IDLE_DELAY):
            return False
        if floor == self.cabin.floor:
            return False
        self.auto_target = floor
        self.bus.publish(Events.AUTO_POSITION, active=True, floor=floor)
        self._say(f"Repositionnement automatique vers l'étage {self.building.label(floor)}")
        return True

    # ==========================================================================
    # Boucle principale
    # ==========================================================================
    # --- poids de la cabine ---------------------------------------------------
    @staticmethod
    def _random_weight() -> float:
        lo, hi = config.PASSENGER_WEIGHT_RANGE
        if hi < 1 or lo < 0:                           # plage invalide ou en mauvaise unité dans config.py : valeurs par défaut
            lo, hi = 50.0, 110.0
        return round(random.uniform(min(lo, hi), max(lo, hi)), 1)

    @property
    def total_weight(self) -> float:
        return round(sum(p.weight for p in self.passengers), 1)

    @property
    def overloaded(self) -> bool:
        """Surcharge : il faut des passagers à bord ET un poids total >= poids maximal."""
        return (len(self.passengers) > 0 and config.MAX_WEIGHT_KG > 0
                and self.total_weight >= config.MAX_WEIGHT_KG)

    def offload_passenger(self, auto: bool = False):
        """Fait sortir le dernier passager entré (hors urgence) : le poids diminue."""
        candidates = [p for p in self.passengers if not p.emergency]
        if not candidates:
            return False, "Aucun passager ne peut sortir"
        p = candidates[-1]
        self.passengers.remove(p)
        if p.call is not None and p.call.is_active:
            p.call.status = CallStatus.CANCELLED
            self._persist_update(p.call)
        self._overload_timer = 0.0
        self.bus.publish(Events.PASSENGER_EXITED, floor=self.cabin.floor)
        self._say(f"Un passager ({p.weight:.0f} kg) est sorti de la cabine"
                  + (" (automatique)" if auto else ""), "warning")
        return True, "Un passager est sorti"

    def tick(self, dt: float) -> None:
        if not self.running:
            return
        self.time += dt
        c = self.cabin
        if c.state == CabinState.IDLE:
            self._dispatch(dt)
        elif c.state == CabinState.MOVING:
            self._update_moving(dt)
        elif c.state == CabinState.DOORS_OPENING:
            if c.open_doors(dt):
                c.state = CabinState.DOORS_OPEN
                c.hold_timer = config.DOOR_HOLD_TIME
                self.bus.publish(Events.DOORS_OPENED, floor=c.floor)
        elif c.state == CabinState.DOORS_OPEN:
            self._update_open(dt)
        elif c.state == CabinState.DOORS_CLOSING:
            self._update_closing(dt)

    # --- états -----------------------------------------------------------------
    def _dispatch(self, dt: float) -> None:
        c = self.cabin
        if self.overloaded:                            # sécurité : jamais de départ en surcharge
            c.state = CabinState.DOORS_OPENING
            return
        target, prio = select_target(self, c.floor)
        if target is None:
            self.idle_time += dt
            c.moving_dir = Direction.IDLE
            return
        self.idle_time = 0.0
        if target == c.floor:
            if self._serve_floor(c.floor):
                c.state = CabinState.DOORS_OPENING
            return
        direction = Direction.UP if target > c.floor else Direction.DOWN
        c.start_move(direction)
        self._trip = {"from": c.floor, "t0": self.time, "at": self.clock.now()}
        self.bus.publish(Events.MOVE_STARTED, origin=c.floor, target=target)

    def _update_moving(self, dt: float) -> None:
        c = self.cabin
        reached = c.move(dt)
        if reached is None:
            return
        self.bus.publish(Events.FLOOR_CHANGED, floor=reached)
        target, prio = select_target(self, reached)     # re-évaluation à chaque étage
        if target is None:                              # plus rien à faire (repositionnement annulé)
            self._end_trip(reached, Priority.AUTO_POSITION)
            c.state = CabinState.IDLE
            c.moving_dir = Direction.IDLE
            return
        if target == reached:
            self._end_trip(reached, prio)
            c.moving_dir = Direction.IDLE
            c.state = CabinState.DOORS_OPENING if self._serve_floor(reached) else CabinState.IDLE
            return
        direction = Direction.UP if target > reached else Direction.DOWN
        c.moving_dir = direction
        c.segment_target = reached + (1 if direction == Direction.UP else -1)

    def _update_open(self, dt: float) -> None:
        c = self.cabin
        for p in self.awaiting():                      # chacun a un temps limité pour choisir
            p.select_timer -= dt
            if p.select_timer <= 0:
                self._passenger_leaves(p)
        if self._pending_here_other_way():             # appel de sens opposé et rien d'autre à faire
            select_target(self, c.floor)               # SCAN peut inverser son sens ici
        if self._serve_floor(c.floor):                 # nouvel appel à cet étage : la personne monte
            c.hold_timer = config.DOOR_HOLD_TIME
        if self.overloaded:                            # poids maximal : portes ouvertes + alarme
            c.hold_timer = config.DOOR_HOLD_TIME
            if not self._was_overloaded:
                self._was_overloaded = True
                self._say(f"⚠ POIDS MAXIMAL ATTEINT ({self.total_weight:.0f} kg) : une personne doit sortir", "danger")
            self._alarm_timer -= dt
            if self._alarm_timer <= 0:
                self._alarm_timer = config.OVERLOAD_BEEP_INTERVAL
                self.bus.publish(Events.OVERLOAD_ALARM, weight=self.total_weight)
            self._overload_timer += dt
            auto = config.OVERLOAD_AUTO_EXIT_SECONDS
            if auto and self._overload_timer >= auto:
                self.offload_passenger(auto=True)
            return
        if self._was_overloaded:
            self._was_overloaded = False
            self._overload_timer = self._alarm_timer = 0.0
            self._say(f"Poids normal ({self.total_weight:.0f} kg) : fermeture des portes autorisée", "success")
        blocking = [p for p in self.awaiting() if p.emergency or self.mode == Mode.NORMAL]
        if blocking:                                   # on garde les portes ouvertes
            return
        c.hold_timer -= dt
        if c.hold_timer <= 0:
            c.state = CabinState.DOORS_CLOSING

    def _update_closing(self, dt: float) -> None:
        c = self.cabin
        if self.overloaded:                            # surcharge : on rouvre les portes
            c.state = CabinState.DOORS_OPENING
            return
        if self._has_service_at(c.floor):
            c.state = CabinState.DOORS_OPENING          # quelqu'un appelle à cet étage : on rouvre
            return
        if c.close_doors(dt):
            c.state = CabinState.IDLE
            self.bus.publish(Events.DOORS_CLOSED, floor=c.floor)

    # --- services à l'arrivée --------------------------------------------------
    def _has_service_at(self, floor: int) -> bool:
        if self.mode == Mode.EMERGENCY:
            ec = self.emergency_call
            return ec is not None and ec.origin == floor and self.emergency_passenger() is None
        return any(c.origin == floor and c.status == CallStatus.PENDING
                   and c.direction == self.cabin.scan_dir for c in self.calls)

    def _pending_here_other_way(self) -> bool:
        if self.mode != Mode.NORMAL:
            return False
        f, d = self.cabin.floor, self.cabin.scan_dir
        return any(c.origin == f and c.status == CallStatus.PENDING and c.direction != d for c in self.calls)

    def _serve_floor(self, floor: int) -> bool:
        """Traite l'arrivée à `floor`. Retourne True si les portes doivent s'ouvrir/rester ouvertes."""
        if self.auto_target == floor:
            self.auto_target = None
            self.bus.publish(Events.AUTO_POSITION, active=False)
        opened = False
        label = self.building.label(floor)

        for p in [p for p in self.passengers if p.destination == floor]:   # sorties
            self._deliver(p, floor)
            opened = True

        if self.mode == Mode.EMERGENCY:
            ec = self.emergency_call
            if ec is not None and ec.origin == floor and self.emergency_passenger() is None:
                ec.wait_seconds = round(self.time - ec.created_t, 1)
                ec.served_at = self.clock.now()
                self._persist_update(ec)
                self.passengers.append(Passenger(origin=floor, emergency=True, call=ec,
                                                 select_timer=config.PASSENGER_SELECT_TIMEOUT,
                                                 weight=self._random_weight()))
                self.bus.publish(Events.PASSENGER_BOARDED, floor=floor, emergency=True)
                self._say(f"Personne en urgence prise en charge à l'étage {label} : choisissez la destination", "danger")
                opened = True
            return opened

        d = self.cabin.scan_dir                         # entrées : seuls les appels dans le sens de marche
        here = [c for c in self.calls if c.origin == floor and c.status == CallStatus.PENDING
                and c.direction == d]
        for c in here:
            c.status = CallStatus.DONE
            c.wait_seconds = round(self.time - c.created_t, 1)
            c.served_at = self.clock.now()
            self._persist_update(c)
            self.calls.remove(c)
            self.passengers.append(Passenger(origin=floor, direction=c.direction,
                                             select_timer=config.PASSENGER_SELECT_TIMEOUT,
                                             weight=self._random_weight()))
            self.bus.publish(Events.PASSENGER_BOARDED, floor=floor, emergency=False)
            self._say(f"Étage {label} : un passager entre ({DIR_NAME[c.direction]}), choisissez la destination")
            opened = True
        return opened

    def _deliver(self, p: Passenger, floor: int) -> None:
        call = p.call
        if call is not None:
            if not p.emergency:
                call.wait_seconds = round(self.time - call.created_t, 1)
                call.served_at = self.clock.now()
            call.status = CallStatus.DONE
            self._persist_update(call)
        self.passengers.remove(p)
        self.bus.publish(Events.PASSENGER_EXITED, floor=floor)
        self._say(f"Un passager descend à l'étage {self.building.label(floor)}")
        if p.emergency:
            self._end_emergency(floor, cancelled=False)

    def _passenger_leaves(self, p: Passenger) -> None:
        if p in self.passengers:
            self.passengers.remove(p)
        self._say("Aucune destination choisie : le passager a quitté la cabine", "warning")
        self.bus.publish(Events.PASSENGER_EXITED, floor=self.cabin.floor)
        if p.emergency:
            self._end_emergency(self.cabin.floor, cancelled=True)

    def _end_emergency(self, floor: int, cancelled: bool) -> None:
        ec = self.emergency_call
        if ec is not None and cancelled:
            ec.status = CallStatus.CANCELLED
            self._persist_update(ec)
        self.emergency_call = None
        self.mode = Mode.NORMAL
        resumed = 0
        for c in list(self.calls) + [p.call for p in self.passengers if p.call is not None]:
            if c.status == CallStatus.SUSPENDED:        # reprise automatique des appels suspendus
                c.status = CallStatus.PENDING
                self._persist_update(c)
                resumed += 1
        self.bus.publish(Events.EMERGENCY_OFF, floor=floor, cancelled=cancelled, resumed=resumed)
        self._say(f"Fin du mode urgence : {resumed} appel(s) normal(aux) repris", "success")

    # --- déplacements ------------------------------------------------------------
    def _end_trip(self, floor: int, prio: Optional[Priority]) -> None:
        trip, self._trip = self._trip, None
        if trip is None:
            return
        if floor != trip["from"]:
            kind = prio.label if prio is not None else "auto"
            move = Movement(from_floor=trip["from"], to_floor=floor, started_at=trip["at"],
                            duration_s=round(self.time - trip["t0"], 1),
                            direction="montee" if floor > trip["from"] else "descente", kind=kind)
            if self.store:
                self.store.insert_movement(move)
            self.bus.publish(Events.DATA_CHANGED)
        self.bus.publish(Events.MOVE_ENDED, floor=floor)

    # --- persistance / messages -------------------------------------------------
    def _persist_new(self, call: Call) -> None:
        if self.store:
            call.id = self.store.insert_call(call)
        else:
            call.id = next(self._ids)
        self.bus.publish(Events.DATA_CHANGED)

    def _persist_update(self, call: Call) -> None:
        if self.store:
            self.store.update_call(call)
        self.bus.publish(Events.DATA_CHANGED)

    def _say(self, text: str, level: str = "info") -> None:
        log.info(text)
        if self.store:
            self.store.log_event("simulation", text)
        self.bus.publish(Events.MESSAGE, text=text, level=level)

