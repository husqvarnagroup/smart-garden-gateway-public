import hashlib
import os


def test_gateway_network_active(gateway_network_active):
    assert gateway_network_active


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
