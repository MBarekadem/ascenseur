"""Algorithme SCAN (algorithme de l'ascenseur) avec direction des appels.

Trois types de demandes :
  - destinations   : étages choisis dans la cabine (on s'y arrête quel que soit le sens) ;
  - appels ▲ (up)  : personnes qui veulent MONTER  -> servis quand la cabine monte ;
  - appels ▼ (down): personnes qui veulent DESCENDRE -> servis quand la cabine descend.

Règles :
  - la cabine poursuit dans son sens tant qu'il y a une demande servable devant elle ;
  - quand il ne reste que des appels de sens opposé devant, elle va jusqu'au plus lointain
    (point de rebroussement) puis inverse son sens ;
  - elle ne change de direction que lorsqu'il n'y a plus rien à traiter dans ce sens.
"""
from typing import Iterable, Optional

from models.enums import Direction


def _opposite(d: Direction) -> Direction:
    return Direction.DOWN if d == Direction.UP else Direction.UP


def scan_next_stop(current: int, direction: Direction, dests: Iterable[int],
                   up: Iterable[int], down: Iterable[int]) -> tuple[Optional[int], Direction]:
    """Retourne (étage cible, direction à adopter). Cible = None s'il n'y a aucune demande.

    Si la cible est l'étage courant, la cabine doit s'y arrêter avec la direction retournée.
    """
    dests, up, down = set(dests), set(up), set(down)
    if not (dests | up | down):
        return None, direction
    if direction == Direction.IDLE:
        direction = Direction.UP

    for d in (direction, _opposite(direction)):          # sens courant, puis sens inverse
        if d == Direction.UP:
            same = dests | up                              # demandes servables en montant
            if current in same:
                return current, Direction.UP
            ahead = [f for f in same if f > current]
            if ahead:
                return min(ahead), Direction.UP
            turn = [f for f in down if f > current]       # appels ▼ au-dessus : on va au plus haut
            if turn:
                return max(turn), Direction.UP
        else:
            same = dests | down
            if current in same:
                return current, Direction.DOWN
            ahead = [f for f in same if f < current]
            if ahead:
                return max(ahead), Direction.DOWN
            turn = [f for f in up if f < current]         # appels ▲ en dessous : on va au plus bas
            if turn:
                return min(turn), Direction.DOWN
    return None, direction
