# SPDX-FileCopyrightText: GARDENA GmbH
#
# SPDX-License-Identifier: GPL-3.0-or-later

import time

import pytest

from tfw.pin_poller import PinPoller
from tfw.qemu import QEMU_LED_PINS, is_qemu_test_environment, read_pin_levels


@pytest.fixture
def qemu_driver(target):
    if not is_qemu_test_environment(target):
        pytest.skip("QMP pin levels are only available in QEMU")
    return target.get_driver("QEMUDriver")


# These LEDs blink on their own (heartbeat and timer triggers), so two
# reads at different times can differ.
SELF_BLINKING_LEDS = {"smartgw:heartbeat", "smartgw:internet:red"}
STEADY_LED_PINS = {
    name: pin for name, pin in QEMU_LED_PINS.items() if name not in SELF_BLINKING_LEDS
}


def test_qmp_pin_levels_match_guest_leds(qemu_driver, gateway_system_is_running, shell):
    """The PL061 pin levels read over QMP match the LED brightness in the guest."""
    qmp_levels = read_pin_levels(qemu_driver, STEADY_LED_PINS)
    guest_levels = {
        label: int(shell.run(f"cat /sys/class/leds/{label}/brightness")[0][0])
        for label in STEADY_LED_PINS
    }

    assert qmp_levels == guest_levels


def test_led_levels_are_polled_with_timestamps(qemu_driver, gateway_system_is_running):
    """A background poller records the level of every LED with a timestamp."""
    poller = PinPoller(lambda: read_pin_levels(qemu_driver, QEMU_LED_PINS))
    with poller:
        time.sleep(1)

    recorded = {change.name for change in poller.changes}
    times = [change.time for change in poller.changes]

    assert recorded == set(QEMU_LED_PINS)
    assert times == sorted(times)
