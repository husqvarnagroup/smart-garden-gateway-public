# Labgrid SSH Test Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make `test_gateway_ssh_access` run `expr 2 + 3` over SSH with labgrid's `SSHDriver`, using a gateway IP read at runtime.

**Architecture:** The serial shell reads the gateway IPv4 address. The test writes that address into the `NetworkService` resource. `SSHDriver` connects with the address. SSH picks the key from the default key files, so no key path is configured.

**Tech Stack:** Python 3.12, pytest, labgrid (installed in `labgrid/.venv`), OpenSSH client.

**Spec:** `docs/superpowers/specs/2026-12-01-labgrid-ssh-test-design.md`

## Global Constraints

- The SSH user is `root`.
- Login uses the key that the gateway is provisioned with. The config has no key path.
- The gateway IP is not in any `--lg-env` file. It is read at runtime.
- No SSH test runs on the QEMU target.
- Work happens in `labgrid/`. Run commands from that directory.

## Review Focus

- The gateway does not accept SSH on port 22. The test fails and the message names the gateway IP. Covered by Task 2, Step 1.
- The QEMU target has no `NetworkService`. The SSH test is skipped, not errored. Covered by Task 3, Step 1.
- The test fails after enabling the firewall rule. The `enable_local_ssh_access` fixture restores the firewall. Covered by Task 2, Step 6 (hardware check).

The spec's other possible inputs do not apply. `get_gateway_ip_address` already rejects a missing IPv4 address, and labgrid disables host key checking for this connection.

---

### Task 1: Add the `NetworkService` resource to the gateway config

**Files:**
- Modify: `labgrid/config/gateway.yaml`
- Commit also: `docs/superpowers/specs/2026-12-01-labgrid-ssh-test-design.md` (approved design doc, not yet committed)

**Interfaces:**
- Consumes: nothing.
- Produces: resource named `NetworkService` on target `main`, with `username: root` and `address: ""`. Task 2 sets `address` at runtime.

- [ ] **Step 1: Find out how labgrid's `get_resource` handles a missing resource**

Run: `grep -n "def get_resource" -A 12 labgrid/.venv/lib/python3.12/site-packages/labgrid/target.py`
Expected: the method signature, and the return value for a missing resource. Note this result. Task 3 depends on it.

- [ ] **Step 2: Add the resource to `config/gateway.yaml`**

Under `targets: main: resources:`, add a second entry after `USBSerialPort`:

```yaml
      - NetworkService:
          address: ""
          username: root
```

Add a comment above the entry: `# The address is set at runtime from the gateway's eth0 IPv4 address.`

- [ ] **Step 3: Load the resource in labgrid**

Run:

```bash
cd labgrid
uv run python - <<'EOF'
from labgrid import Environment
target = Environment('config/gateway.yaml').get_target()
print(target.get_resource('NetworkService'))
EOF
```

Expected: a `NetworkService` object printed. No exception.

- [ ] **Step 4: Commit**

```bash
git add labgrid/config/gateway.yaml docs/superpowers/specs/2026-12-01-labgrid-ssh-test-design.md
git commit -m "tests: Add NetworkService resource for SSH access"
```

---

### Task 2: Run the SSH command with `SSHDriver`

**Files:**
- Modify: `labgrid/tests/test_network.py:28-33`

**Interfaces:**
- Consumes: `NetworkService` resource from Task 1. `get_gateway_ip_address(shell, protocol="ipv4")` from `tfw/network.py`. `enable_local_ssh_access` fixture already in the file.
- Produces: session fixture `gateway_ssh` returning the `SSHDriver` object with `run(command) -> (stdout: list[str], stderr: list[str], exit_code: int)`.

- [ ] **Step 1: Write the failing test**

Replace the body of `test_gateway_ssh_access` so it reads:

```python
def test_gateway_ssh_access(enable_local_ssh_access, gateway_ssh):
    """Test that we can SSH into the gateway after enabling local SSH access."""
    stdout, _, exit_code = gateway_ssh.run("expr 2 + 3")
    assert exit_code == 0, f"Failed to run command over SSH: {stdout}"
    assert stdout[0] == "5"
```

Remove the `# todo` comment line.

- [ ] **Step 2: Run the test. It must fail.**

Run: `cd labgrid && uv run pytest --lg-env config/gateway.yaml tests/test_network.py::test_gateway_ssh_access -v`
Expected: FAIL with `fixture 'gateway_ssh' not found`.

- [ ] **Step 3: Add the `gateway_ssh` fixture to `tests/test_network.py`**

Add after `enable_local_ssh_access`:

```python
@pytest.fixture(scope="session")
def gateway_ssh(enable_local_ssh_access, target, shell):
    """Return an SSHDriver connected to the gateway's eth0 IPv4 address."""
    network_service = target.get_resource("NetworkService")
    network_service.address = get_gateway_ip_address(shell, protocol="ipv4")
    return target.get_driver("SSHDriver")
```

Do not add a key path. SSH picks the default key.

- [ ] **Step 4: Run the test on the gateway. It must pass.**

Run: `cd labgrid && uv run pytest --lg-env config/gateway.yaml tests/test_network.py::test_gateway_ssh_access -v`
Expected: PASS. The log shows an SSH connection to the gateway IP. The gateway must be attached.

- [ ] **Step 5: Read the log output**

Run: `grep -i "ssh\|error\|warn" console_main | tail -n 40` and read the pytest output.
Expected: no unexpected SSH warnings. Fix only issues from this task.

- [ ] **Step 6: Read the firewall state after the run (hardware)**

After the run, from the serial shell (`labgrid-client console` or the pytest log), run `ls /etc/allow-local-ssh`.
Expected: `No such file or directory`. The fixture removed the file.

- [ ] **Step 7: Commit**

```bash
git add labgrid/tests/test_network.py
git commit -m "tests: Use SSH instead of the serial shell for gateway SSH test"
```

---

### Task 3: Skip the SSH test on the QEMU target

**Files:**
- Modify: `labgrid/tests/test_network.py` (`gateway_ssh` fixture)

**Interfaces:**
- Consumes: the `get_resource` behavior noted in Task 1, Step 1. `gateway_ssh` from Task 2.
- Produces: `gateway_ssh` calls `pytest.skip` for a target with no `NetworkService`.

- [ ] **Step 1: Write the failing check**

If the QEMU image is not built, build it first from the repo root: `./scripts/bbwrapper.sh qemuarm gardena-image-foss-bnw`

Then run: `cd labgrid && uv run pytest --lg-env config/qemu.yaml tests/test_network.py::test_gateway_ssh_access -v`
Expected: ERROR at setup, because `target.get_resource("NetworkService")` fails or returns `None` on the QEMU target. Record the exact error.

- [ ] **Step 2: Add a skip for a missing resource**

In `gateway_ssh`, before the address is set:

```python
    network_service = target.get_resource("NetworkService")
    if network_service is None:
        pytest.skip("Target has no NetworkService resource, so SSH is not tested")
```

If Step 1 showed that `get_resource` raises instead of returning `None`, catch that labgrid exception and call `pytest.skip` in the handler. Use the exception class named in the Step 1 error.

- [ ] **Step 3: Run the QEMU test. It must skip.**

Run: `cd labgrid && uv run pytest --lg-env config/qemu.yaml tests/test_network.py::test_gateway_ssh_access -v`
Expected: SKIPPED with the message from Step 2.

- [ ] **Step 4: Run the gateway test. It must pass.**

Run: `cd labgrid && uv run pytest --lg-env config/gateway.yaml tests/test_network.py::test_gateway_ssh_access -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add labgrid/tests/test_network.py
git commit -m "tests: Skip gateway SSH test on targets without NetworkService"
```

---

## Notes for the executor

- Hardware is needed for Task 2 and Task 3, Step 4. The QEMU check in Task 3 needs a built image.
- The client has a direct route to the gateway. Remote-exporter setup is out of scope for this plan. The exporter config still needs a `proxy` entry on `NetworkService` later.
- Do not add a `proxy` or `LG_PROXY` setting in this plan.
