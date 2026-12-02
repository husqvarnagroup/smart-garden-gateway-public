# SPDX-FileCopyrightText: GARDENA GmbH
#
# SPDX-License-Identifier: GPL-3.0-or-later

import re

import pytest

from .iperf3 import MIN_THROUGHPUT, iperf3_throughput

pytestmark = pytest.mark.lg_feature("wifi")

PING_COUNT = 20
# The share of lost pings that is still accepted, in percent.
MAX_PING_LOSS = 10


def ping_loss(shell, address):
    """Pings from the gateway and returns the packet loss in percent."""
    stdout, _, _ = shell.run(f"ping -c {PING_COUNT} {address}", timeout=PING_COUNT + 30)
    match = re.search(r"(\d+)% packet loss", "\n".join(stdout))
    return int(match.group(1)) if match else 100


@pytest.mark.parametrize(
    "container_ap", ["wpa2-ccmp", "wpa2-tkip", "wpa-tkip", "wpa-mixed"], indirect=True
)
def test_station(shell, container_ap, gateway_station, iperf3_server):
    """Joins an AP in the container with the gateway and sends traffic both ways.

    With TKIP, the AP reported Michael MIC failures in frames sent by the
    HCGW (rtl8xxxu). Two of them within 60 s make it lock the gateway out
    for 60 s.
    """
    server = container_ap.address

    loss = ping_loss(shell, server)
    assert not container_ap.mic_failures(), "\n".join(container_ap.mic_failures())
    assert loss <= MAX_PING_LOSS

    from_gateway = iperf3_throughput(shell, server, reverse=False)
    to_gateway = iperf3_throughput(shell, server, reverse=True)
    print(
        f"Throughput with {container_ap.security}: {from_gateway / 1e6:.1f} Mbit/s"
        f" from the gateway, {to_gateway / 1e6:.1f} Mbit/s to the gateway"
    )
    assert not container_ap.mic_failures(), "\n".join(container_ap.mic_failures())
    assert from_gateway > MIN_THROUGHPUT
    assert to_gateway > MIN_THROUGHPUT
