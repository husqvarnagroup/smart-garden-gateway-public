# SPDX-FileCopyrightText: GARDENA GmbH
#
# SPDX-License-Identifier: GPL-3.0-or-later

import logging

import pytest
from labgrid import ConsoleLoggingReporter
from labgrid.util.qmp import QMPMonitor

from tfw.qemu import (
    qemu_test_environment_setup,
    read_parse_json_skipping_text,
)

logger = logging.getLogger(__name__)

ConsoleLoggingReporter.start(".")

# Workaround for QEMU printing non-JSON lines on stdout
# which breaks labgrid's QMPMonitor._read_parse_json.
QMPMonitor._read_parse_json = read_parse_json_skipping_text


@pytest.fixture(scope="session")
def target(target):
    """Handle the qemu test setup.
    This is a no-op for targets without the 'qemu' feature, such as a real
    labgrid test jig in config/gateway.yaml.
    """
    with qemu_test_environment_setup(target):
        yield target


@pytest.fixture(scope="session")
def booted(strategy):
    """Power-cycle the gateway and wait until systemd has finished booting.

    Cycling on setup rather than cleaning up on teardown keeps the starting
    state independent of whatever a previous run left behind.
    """
    strategy.transition("booted")
    return strategy


@pytest.fixture(scope="session")
def shell(booted, target):
    return target.get_driver("ShellDriver")


@pytest.fixture(scope="session")
def gateway_system_is_running(booted):
    stdout, exit_code = booted.system_state
    if exit_code != 0:
        logger.error(
            "systemctl is-system-running failed with exit code %d, output: %s",
            exit_code,
            stdout,
        )

    return stdout, exit_code
