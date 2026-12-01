import hashlib
import os

import pytest
from labgrid.exceptions import NoResourceFoundError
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


@pytest.fixture(scope="session")
def gateway_ssh(enable_local_ssh_access, target, shell):
    """Return an SSHDriver connected to the gateway's eth0 IPv4 address."""
    try:
        network_service = target.get_resource("NetworkService")
    except NoResourceFoundError:
        pytest.skip("Target has no NetworkService resource, so SSH is not tested")
    network_service.address = get_gateway_ip_address(shell, protocol="ipv4")
    return target.get_driver("SSHDriver")


# TODO Remove this test when a real test using SSH is implemented
def test_gateway_ssh_access(gateway_ssh):
    """Test that we can SSH into the gateway after enabling local SSH access."""
    stdout, _, exit_code = gateway_ssh.run("expr 2 + 3")
    assert exit_code == 0, f"Failed to run command over SSH: {stdout}"
    assert stdout[0] == "5"


# TODO Remove this test when a real test using SCP is implemented
def test_gateway_scp_upload(gateway_ssh, tmp_path):
    """Test that a random file copied over SCP arrives unchanged in /tmp."""
    payload = os.urandom(4096)
    local_file = tmp_path / "random.bin"
    local_file.write_bytes(payload)
    remote_file = "/tmp/scp-test-random.bin"

    gateway_ssh.put(str(local_file), remote_file)
    try:
        stdout, _, exit_code = gateway_ssh.run(f"sha256sum {remote_file}")
        assert exit_code == 0, f"Failed to hash {remote_file}: {stdout}"
        assert stdout[0].split()[0] == hashlib.sha256(payload).hexdigest()
    finally:
        pass
        #gateway_ssh.run(f"rm -f {remote_file}")
