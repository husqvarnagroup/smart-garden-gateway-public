# SPDX-FileCopyrightText: GARDENA GmbH
#
# SPDX-License-Identifier: GPL-3.0-or-later

import threading

from tfw.pin_poller import PinChange, PinPoller


def fake_clock(*times):
    ticks = iter(times)
    return lambda: next(ticks)


def test_records_each_level_change_with_its_time():
    readings = iter([{"led": 0}, {"led": 0}, {"led": 1}, {"led": 0}])
    poller = PinPoller(lambda: next(readings), clock=fake_clock(1.0, 2.0, 3.0, 4.0))

    for _ in range(4):
        poller.sample()

    assert poller.changes == [
        PinChange(1.0, "led", 0),
        PinChange(3.0, "led", 1),
        PinChange(4.0, "led", 0),
    ]


def test_background_thread_samples_until_stopped():
    sampled = threading.Event()

    def read_levels():
        sampled.set()
        return {"led": 1}

    poller = PinPoller(read_levels, interval=0.001)
    poller.start()
    assert sampled.wait(timeout=5)
    poller.stop()

    assert poller.changes[0].level == 1
    assert not poller.is_running
