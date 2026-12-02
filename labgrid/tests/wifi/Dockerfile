# SPDX-FileCopyrightText: GARDENA GmbH
#
# SPDX-License-Identifier: GPL-3.0-or-later

# Image for the Wi-Fi tests. busybox provides udhcpc and its default script.
# hostapd and dnsmasq run the AP that the gateway joins as a station.
FROM alpine:3.24
RUN apk add --no-cache wpa_supplicant hostapd dnsmasq iw iproute2 iperf3
