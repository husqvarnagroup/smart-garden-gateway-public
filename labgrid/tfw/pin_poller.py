# SPDX-FileCopyrightText: GARDENA GmbH
#
# SPDX-License-Identifier: GPL-3.0-or-later

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class PinChange:
    time: float
    name: str
    level: int


class PinPoller:
    """Sample pin levels in a background thread and record each change with a time.

    The time is taken before the levels are read. The real time of a change
    lies between the previous sample and this one.
    """

    def __init__(
        self,
        read_levels: Callable[[], dict[str, int]],
        interval: float = 0.01,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._read_levels = read_levels
        self._interval = interval
        self._clock = clock
        self._stop_event = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._error = None
        self._last_levels: dict[str, int] = {}
        self.changes: list[PinChange] = []

    @property
    def is_running(self) -> bool:
        return self._thread.is_alive()

    def start(self):
        self._thread.start()

    def stop(self):
        """Stop the thread and raise any error it hit while sampling."""
        self._stop_event.set()
        self._thread.join()
        if self._error is not None:
            raise self._error

    def sample(self):
        now = self._clock()
        for name, level in self._read_levels().items():
            if self._last_levels.get(name) != level:
                self._last_levels[name] = level
                self.changes.append(PinChange(now, name, level))

    def _run(self):
        try:
            while not self._stop_event.is_set():
                self.sample()
                self._stop_event.wait(self._interval)
        except Exception as error:  # noqa: BLE001 - re-raised by stop()
            self._error = error

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *_):
        self.stop()
