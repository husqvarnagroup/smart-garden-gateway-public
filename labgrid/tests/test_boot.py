# SPDX-FileCopyrightText: GARDENA GmbH
#
# SPDX-License-Identifier: GPL-3.0-or-later

import logging

import pytest

logger = logging.getLogger(__name__)


@pytest.fixture(scope="module", autouse=True)
def version_id(shell, record_testsuite_property):
    """Log the VERSION_ID of the booted OS and add it to the JUnit XML report."""
    stdout = shell.run_check('. /etc/os-release && echo "$VERSION_ID"')
    version_id = stdout[0]
    logger.info("VERSION_ID: %s", version_id)
    record_testsuite_property("version_id", version_id)
    return version_id


@pytest.mark.parametrize("stage", ["serial_login_prompt", "ssh", "system_running"])
def test_boot_time(booted, env, record_property, stage):
    """The gateway reaches each boot stage within the limit of the environment.

    The limits are in the "boot_time_limits" option of the environment
    configuration.
    """
    elapsed = booted.boot_times[stage]
    limit = env.config.get_option("boot_time_limits")[stage]
    record_property(f"boot_time_{stage}", round(elapsed, 1))

    assert elapsed <= limit, (
        f"{stage} reached {elapsed:.1f} s after power-on, the limit is {limit} s"
    )


def test_ssh_login(booted, shell, ssh, record_property):
    """The registered SSH key gives access to the same gateway as the serial console."""
    logger.info("SSH connection setup took %.1f s", booted.ssh_connect_time)
    record_property("ssh_connect_time", round(booted.ssh_connect_time, 1))

    serial_hostname = shell.run_check("hostname")
    ssh_hostname = ssh.run_check("hostname")

    assert ssh_hostname == serial_hostname


def test_system_running(gateway_system_is_running, shell):
    """The gateway boots and systemd reaches the running state."""
    stdout, exit_code = gateway_system_is_running

    # is-system-running only names the aggregate state, so say which units
    # are responsible for it
    failed, _, _ = shell.run("systemctl --failed --no-legend --plain")

    assert exit_code == 0, (
        f"system state is {' '.join(stdout)}, failed units: {'; '.join(failed)}"
    )
