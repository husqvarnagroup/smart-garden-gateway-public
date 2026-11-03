import pytest
from tfw.network import get_gateway_ip_address

from tfw.utils import remove_or_touch_and_restore_empty_file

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


def test_gateway_network_active(gateway_network_active):
    assert gateway_network_active

def test_gateway_ping(gateway_reachable_on_network):
    assert gateway_reachable_on_network


def test_gateway_ssh_access(enable_local_ssh_access, shell):
    """Test that we can SSH into the gateway after enabling local SSH access."""
    ip = get_gateway_ip_address(shell, protocol="ipv4")
    # todo: use SSH instead of shell.run to test SSH access
    stdout, _, exit_code = shell.run("expr 2 + 3")
    assert exit_code == 0, f"Failed to run command over SSH: {stdout}"
    assert stdout[0] == "5"
