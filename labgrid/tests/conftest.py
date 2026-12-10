# SPDX-FileCopyrightText: GARDENA GmbH
#
# SPDX-License-Identifier: GPL-3.0-or-later

import logging

import pytest
from labgrid import ConsoleLoggingReporter
from labgrid.util.qmp import QMPMonitor

from labgrid.exceptions import NoResourceFoundError

from tfw.qemu import (
    qemu_test_environment_setup,
    read_parse_json_skipping_text, is_qemu_test_environment,
)

from tfw.network import ping_gateway, get_gateway_ip_address
from tfw.utils import remove_or_touch_and_restore_empty_file

logger = logging.getLogger(__name__)

ConsoleLoggingReporter.start(".")

# Workaround for QEMU printing non-JSON lines on stdout
# which breaks labgrid's QMPMonitor._read_parse_json.
QMPMonitor._read_parse_json = read_parse_json_skipping_text

# systemctl --wait blocks until the system reaches a final state, so this
# has to cover the rest of the boot and not just a round trip to the shell
TIMEOUT_SYSTEM_RUNNING = 300.0

def pytest_configure(config):

    config.addinivalue_line(
        "markers", "qemu_incompatible(reason): mark test not to run in qemu test environment"
    )


@pytest.fixture(scope="session")
def target(target):
    """Handle the qemu test setup.
    This is a no-op for targets without the 'qemu' feature, such as a real
    labgrid test jig in config/gateway.yaml.
    """
    with qemu_test_environment_setup(target):
        yield target


@pytest.fixture(scope="session", autouse=True)
def skip_incompatible_tests(target, request):
    """Skip tests that are incompatible with the target's features.
    Currently, only support for skipping tests marked as incompatible with QEMU
    is implemented.
    """
    is_qemu = is_qemu_test_environment(target)
    for item in request.node.items:
        for marker in item.iter_markers():
            if marker.name == "qemu_incompatible" and is_qemu:
                reason = f": {marker.args[0]}" if len(marker.args) > 0 else ""
                pytest.skip(f"Test is marked as qemu_incompatible{reason}")


@pytest.fixture(scope="session")
def shell(target):
    """Power-cycle the target and log in.

    Cycling on setup rather than cleaning up on teardown keeps the starting
    state independent of whatever a previous run left behind.
    """
    #target.get_driver("PowerProtocol").cycle()
    return target.get_driver("ShellDriver")


@pytest.fixture(scope="session")
def gateway_system_is_running(shell):
    stdout, _, exit_code = shell.run(
        "systemctl --wait is-system-running", timeout=TIMEOUT_SYSTEM_RUNNING
    )

    if exit_code != 0:
        logger.error(
            "systemctl --wait is-system-running failed with exit code %d, output: %s",
            exit_code,
            stdout,
        )
    else:
        logger.debug("systemctl --wait is-system-running succeeded")

    yield stdout, exit_code


@pytest.fixture(scope="session")
def gateway_network_active(gateway_system_is_running, shell):
    stdout, _, exit_code = shell.run(
        "systemctl is-active systemd-networkd", timeout=20
    )

    if exit_code != 0:
        logger.error(
            "systemctl is-active systemd-networkd failed with exit code %d, output: %s",
            exit_code,
            stdout,
        )
        raise RuntimeError("systemctl is-active systemd-networkd failed")
    elif len(stdout) == 1 and stdout[0].strip() == "active":
        return True

    return False


@pytest.fixture(scope="session")
def gateway_reachable_on_network(gateway_network_active, shell):
    """Check if the gateway is reachable on the network.

    Note: this is not a real IMCP ping, but a TCP connection attempt to port 80.
    """
    ip = get_gateway_ip_address(shell, protocol="ipv4")
    if not ping_gateway(ip):
        raise RuntimeError(f"Gateway {ip} is not reachable on the network")


def restart_firewall(shell):
    """Restore the firewall to its default state."""
    stdout, _, exit_code = shell.run("systemctl restart firewall")
    assert exit_code == 0, f"Failed to restart firewall: {stdout}"


@pytest.fixture(scope="session")
def enable_local_ssh_access(gateway_reachable_on_network, shell):
    """Enable local SSH access to the gateway for testing purposes."""
    with remove_or_touch_and_restore_empty_file(shell, "/etc/allow-local-ssh", touch=True):
        restart_firewall(shell)
        yield

    restart_firewall(shell)


@pytest.fixture(scope="session")
def gateway_ssh(enable_local_ssh_access, target, shell):
    """Return an SSHDriver connected to the gateway's eth0 IPv4 address."""
    try:
        network_service = target.get_resource("NetworkService")
    except NoResourceFoundError:
        pytest.skip("Target has no NetworkService resource, so SSH is not tested")
    network_service.address = get_gateway_ip_address(shell, protocol="ipv4")
    return target.get_driver("SSHDriver")
