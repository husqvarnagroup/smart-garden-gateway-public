# SPDX-FileCopyrightText: GARDENA GmbH
#
# SPDX-License-Identifier: GPL-3.0-or-later

import re
from dataclasses import dataclass

import pytest

from .iperf3 import MIN_THROUGHPUT, iperf3_throughput

pytestmark = pytest.mark.lg_feature("wifi")

PING_COUNT = 20
PING_INTERVAL = 0.2
# The share of lost pings that is still accepted, in percent.
MAX_PING_LOSS = 10
# The limits of the round-trip time, in milliseconds.
MAX_PING_AVG = 5.5
MAX_PING_MDEV = 7.0

# The channels and 802.11 modes that the gateway joins.
CHANNELS = [1, 6, 11, 12, 13]
MODES = ["b", "g", "n"]

# The tx power that iw reports in station mode, by the output of uname -m.
# The HCGW limits it to 15 dBm in wpa_supplicant@.service (SG-16157). The
# LCGW uses a regulatory.db with 10 dBm less.
TX_POWER = {
    "armv5tejl": 14.0,  # HCGW
    "mips": 10.0,  # LCGW
}

# 25 bytes in UTF-8. Escaped as in the output of iw, the SSID takes 55
# characters, more than the 32 bytes an SSID may have (SG-17089).
UNICODE_SSID = "éléphant français 🐘"


def iw_escaped(ssid):
    """Returns the SSID as iw prints it, with non-printable bytes as \\xNN."""
    data = ssid.encode()
    chars = []
    for i, byte in enumerate(data):
        if 0x20 < byte < 0x7F and byte != ord("\\"):
            chars.append(chr(byte))
        elif byte == 0x20 and 0 < i < len(data) - 1:
            chars.append(" ")
        else:
            chars.append(f"\\x{byte:02x}")
    return "".join(chars)


@dataclass
class PingStats:
    loss: float
    avg: float | None
    mdev: float | None


def ping(wifi, address):
    """Pings the gateway from the container and returns the statistics.

    The loss is in percent and the round-trip times are in milliseconds.
    Without any reply, there are no round-trip times.
    """
    _, output = wifi.run(
        "ping", "-c", str(PING_COUNT), "-i", str(PING_INTERVAL), str(address)
    )
    loss = re.search(r"([\d.]+)% packet loss", output)
    rtt = re.search(
        r"rtt min/avg/max/mdev = [\d.]+/([\d.]+)/[\d.]+/([\d.]+) ms", output
    )
    return PingStats(
        loss=float(loss.group(1)) if loss else 100.0,
        avg=float(rtt.group(1)) if rtt else None,
        mdev=float(rtt.group(2)) if rtt else None,
    )


def check_ping(stats):
    """Checks the packet loss and the round-trip time."""
    print(
        f"Ping: {stats.loss:g}% loss, average {stats.avg} ms,"
        f" standard deviation {stats.mdev} ms"
    )
    assert stats.loss <= MAX_PING_LOSS
    assert stats.avg <= MAX_PING_AVG
    assert stats.mdev <= MAX_PING_MDEV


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

    stats = ping(container_ap.wifi, gateway_station)
    assert not container_ap.mic_failures(), "\n".join(container_ap.mic_failures())
    check_ping(stats)

    from_gateway = iperf3_throughput(shell, server, reverse=False)
    to_gateway = iperf3_throughput(shell, server, reverse=True)
    print(
        f"Throughput with {container_ap.security}: {from_gateway / 1e6:.1f} Mbit/s"
        f" from the gateway, {to_gateway / 1e6:.1f} Mbit/s to the gateway"
    )
    assert not container_ap.mic_failures(), "\n".join(container_ap.mic_failures())
    assert from_gateway > MIN_THROUGHPUT
    assert to_gateway > MIN_THROUGHPUT


@pytest.mark.parametrize("container_ap", ["wpa2-ccmp"], indirect=True)
@pytest.mark.parametrize("container_ap_ssid", [UNICODE_SSID], ids=["unicode"])
def test_station_unicode_ssid(shell, container_ap, gateway_station):
    """Joins an AP with a Unicode SSID with the gateway.

    The gateway is configured through wpa_supplicant directly, not through
    the web interface.
    """
    stdout = shell.run_check("iw dev wlan0 link")
    ssids = [line.strip().removeprefix("SSID: ") for line in stdout if "SSID: " in line]
    assert ssids == [iw_escaped(UNICODE_SSID)]

    check_ping(ping(container_ap.wifi, gateway_station))


@pytest.mark.parametrize("container_ap", ["wpa2-ccmp"], indirect=True)
@pytest.mark.parametrize("container_ap_channel", CHANNELS, ids=lambda c: f"ch{c}")
@pytest.mark.parametrize("container_ap_mode", MODES, ids=lambda m: f"802.11{m}")
def test_station_channel(shell, container_ap, gateway_station):
    """Joins an AP on the given channel and in the given 802.11 mode.

    Checks the channel and the tx power that iw reports, and the round-trip
    time of pings from the container.
    """
    machine = shell.run_check("uname -m")[0].strip()
    if machine not in TX_POWER:
        pytest.fail(f"No tx power known for {machine}")

    info = "\n".join(shell.run_check("iw dev wlan0 info"))
    print(info)
    channel = container_ap.channel
    frequency = 2407 + 5 * channel
    assert f"channel {channel} ({frequency} MHz)" in info
    assert f"txpower {TX_POWER[machine]:.2f} dBm" in info

    check_ping(ping(container_ap.wifi, gateway_station))
