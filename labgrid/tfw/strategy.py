# SPDX-FileCopyrightText: GARDENA GmbH
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""labgrid strategy that boots the gateway.

The environment configuration loads this module through its "imports" list.
"""

import enum
from typing import ClassVar

import attr
from labgrid.factory import target_factory
from labgrid.step import step
from labgrid.strategy import Strategy, StrategyError, never_retry


class Status(enum.Enum):
    unknown = 0
    off = 1
    shell = 2
    booted = 3


@target_factory.reg_driver
@attr.s(eq=False)
class GatewayStrategy(Strategy):
    """Boots the gateway.

    The states build on each other. "shell" powers the gateway on and logs in
    on the serial console. "booted" waits until systemd has finished booting.
    A transition to a state that is already covered by the current state does
    nothing.

    The output and exit code of "systemctl is-system-running" are in
    system_state.
    """

    bindings: ClassVar[dict[str, str]] = {
        "power": "PowerProtocol",
        "console": "ConsoleProtocol",
        "shell": "ShellDriver",
    }

    status = attr.ib(default=Status.unknown)
    # "systemctl is-system-running --wait" blocks until the boot has finished,
    # so this covers the rest of the boot.
    system_running_timeout = attr.ib(
        default=300.0, validator=attr.validators.instance_of(float)
    )

    def __attrs_post_init__(self):
        super().__attrs_post_init__()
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
            Status.booted: self._await_system_running,
        }
        for stage_status, stage in stages.items():
            if self.status.value < stage_status.value <= status.value:
                stage()
                self.status = stage_status

    def _power_off(self):
        self.target.deactivate(self.shell)
        self.target.activate(self.power)
        self.power.off()

    @step()
    def _boot_to_shell(self):
        self._power_off()
        self.system_state = None

        self.target.activate(self.console)
        self.power.cycle()
        self.target.activate(self.shell)

    @step()
    def _await_system_running(self):
        stdout, _, exit_code = self.shell.run(
            "systemctl is-system-running --wait", timeout=self.system_running_timeout
        )
        self.system_state = (stdout, exit_code)
