# SPDX-FileCopyrightText: GARDENA GmbH
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""labgrid strategy that boots the gateway and measures the boot times.

The environment configuration loads this module through its "imports" list.
"""

import enum
import re
import time
from typing import ClassVar

import attr
from labgrid.factory import target_factory
from labgrid.step import step
from labgrid.strategy import Strategy, StrategyError, never_retry
from labgrid.util import Timeout
from pexpect import TIMEOUT

IPV4_ADDRESS = re.compile(r"inet (\d+\.\d+\.\d+\.\d+)/")


class Status(enum.Enum):
    unknown = 0
    off = 1
    shell = 2
    ssh = 3
    booted = 4


@target_factory.reg_driver
@attr.s(eq=False)
class GatewayStrategy(Strategy):
    """Boots the gateway and measures the time from power-on to each boot stage.

    The states build on each other. "shell" powers the gateway on, logs in on
    the serial console and registers the SSH key of the ShellDriver. "ssh"
    connects over SSH. "booted" waits until systemd has finished booting.
    A transition to a state that is already covered by the current state does
    nothing.

    The measured times are in boot_times, in seconds after power-on. The time
    the SSHDriver took to connect is in ssh_connect_time, in seconds. The
    output and exit code of "systemctl is-system-running" are in system_state.
    """

    bindings: ClassVar[dict[str, str]] = {
        "power": "PowerProtocol",
        "console": "ConsoleProtocol",
        "shell": "ShellDriver",
        "ssh": "SSHDriver",
    }

    status = attr.ib(default=Status.unknown)
    # "systemctl is-system-running --wait" blocks until the boot has finished,
    # so this covers the rest of the boot.
    system_running_timeout = attr.ib(
        default=300.0, validator=attr.validators.instance_of(float)
    )

    def __attrs_post_init__(self):
        super().__attrs_post_init__()
        self._power_on_time = None
        self.boot_times = {}
        self.ssh_connect_time = None
        self.system_state = None

    @never_retry
    @step(args=["status"])
    def transition(self, status, *, step):
        if not isinstance(status, Status):
            status = Status[status]

        if status == Status.unknown:
            raise StrategyError(f"can not transition to {status}")

        if status == Status.off:
            self._power_off()
            self.status = status
            return

        if self.status.value >= status.value:
            step.skip("nothing to do")
            return

        stages = {
            Status.shell: self._boot_to_shell,
            Status.ssh: self._connect_ssh,
            Status.booted: self._await_system_running,
        }
        for stage_status, stage in stages.items():
            if self.status.value < stage_status.value <= status.value:
                stage()
                self.status = stage_status

    def _power_off(self):
        self.target.deactivate(self.ssh)
        self.target.deactivate(self.shell)
        self.target.activate(self.power)
        self.power.off()

    @step()
    def _boot_to_shell(self):
        self._power_off()
        self.boot_times.clear()
        self.ssh_connect_time = None
        self.system_state = None

        self.target.activate(self.console)
        self.power.cycle()
        self._power_on_time = time.monotonic()

        self.console.expect(self.shell.login_prompt, timeout=self.shell.login_timeout)
        self._record("serial_login_prompt")

        # Logs in and registers the SSH key.
        self.target.activate(self.shell)

    @step()
    def _connect_ssh(self):
        networkservice = self.ssh.networkservice
        if not networkservice.address:
            networkservice.address = self._wait_for_address()
            self.logger.info("Gateway has the address %s", networkservice.address)

        # The SSHDriver retries until its connection_timeout expires.
        start = time.monotonic()
        self.target.activate(self.ssh)
        self.ssh_connect_time = time.monotonic() - start
        self.logger.info("Connected over SSH in %.1f s", self.ssh_connect_time)
        self._record("ssh")

    def _wait_for_address(self):
        """Return the first IPv4 address of the gateway that is reachable from outside.

        Loopback and link-local addresses are ignored. Kernel messages on the
        console can break the output of a command, so a command that times out
        is run again.
        """
        timeout = Timeout(self.ssh.connection_timeout)
        while not timeout.expired:
            try:
                stdout, _, _ = self.shell.run("ip -4 addr show", timeout=10)
            except TIMEOUT:
                self.logger.warning("Reading the address timed out, retrying")
                continue
            for address in IPV4_ADDRESS.findall("\n".join(stdout)):
                if not address.startswith(("127.", "169.254.")):
                    return address
            time.sleep(1)

        raise StrategyError(
            f"gateway has no IPv4 address after {self.ssh.connection_timeout} s"
        )

    @step()
    def _await_system_running(self):
        stdout, _, exit_code = self.shell.run(
            "systemctl is-system-running --wait", timeout=self.system_running_timeout
        )
        self._record("system_running")
        self.system_state = (stdout, exit_code)

    def _record(self, stage):
        elapsed = time.monotonic() - self._power_on_time
        self.boot_times[stage] = elapsed
        self.logger.info("Reached %s %.1f s after power-on", stage, elapsed)
