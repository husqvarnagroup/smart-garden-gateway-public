# SPDX-FileCopyrightText: GARDENA GmbH
#
# SPDX-License-Identifier: GPL-3.0-or-later

import json

IPERF3_DURATION = 10
# The throughput required in each direction, in bits per second.
MIN_THROUGHPUT = 4e6


def iperf3_throughput(shell, server, reverse):
    """Runs the iperf3 client on the gateway and returns the bits per second."""
    cmd = f"iperf3 --client {server} --json --time {IPERF3_DURATION}"
    if reverse:
        cmd += " --reverse"
    output = shell.run_check(cmd, timeout=IPERF3_DURATION + 30)
    return json.loads("\n".join(output))["end"]["sum_received"]["bits_per_second"]
