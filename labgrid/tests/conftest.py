# SPDX-FileCopyrightText: GARDENA GmbH
#
# SPDX-License-Identifier: GPL-3.0-or-later

import logging
import subprocess
from pathlib import Path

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
def ssh_key(target):
    """Create the SSH key pair that the ShellDriver registers on the gateway.

    The key pair is kept between runs, so authorized_keys on the gateway does
    not grow with every run.
    """
    ssh = target.get_driver("SSHDriver", activate=False)
    keyfile = Path(target.env.config.resolve_path(ssh.keyfile))
    if not keyfile.exists():
        logger.info("Creating SSH key pair %s", keyfile)
        keyfile.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "labgrid"]
            + ["-f", str(keyfile)],
            check=True,
        )
    return keyfile


@pytest.fixture(scope="session")
def strategy(strategy, ssh_key):
    """Return the GatewayStrategy once the SSH key pair exists."""
    return strategy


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
def ssh(booted, target):
    return target.get_driver("SSHDriver")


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
