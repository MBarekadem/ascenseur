"""Exécution de tâches longues (caméra, entraînement) hors du thread de l'interface.

Les résultats sont renvoyés au thread principal via une file : Tkinter n'est
jamais appelé depuis un autre thread.
"""
import logging
import queue
import threading
from typing import Callable, Optional

log = logging.getLogger(__name__)


class AsyncRunner:
    def __init__(self):
        self._queue: queue.Queue = queue.Queue()

    def submit(self, fn: Callable, on_done: Optional[Callable] = None,
               on_error: Optional[Callable] = None) -> None:
        """Lance fn() dans un thread ; on_done(résultat) sera appelé dans le thread principal."""
        def worker():
            try:
                result = fn()
            except Exception as exc:  # noqa: BLE001
                log.exception("Erreur dans une tâche asynchrone")
                if on_error:
                    self._queue.put((on_error, (exc,)))
                return
            if on_done:
                self._queue.put((on_done, (result,)))
        threading.Thread(target=worker, daemon=True).start()

    def post(self, callback: Callable, *args) -> None:
        """Planifie callback(*args) dans le thread principal (appelable depuis un thread)."""
        self._queue.put((callback, args))

    def pump(self) -> None:
        """À appeler régulièrement depuis le thread principal."""
        while True:
            try:
                cb, args = self._queue.get_nowait()
            except queue.Empty:
                return
            try:
                cb(*args)
            except Exception:  # noqa: BLE001
                log.exception("Erreur dans un callback asynchrone")
