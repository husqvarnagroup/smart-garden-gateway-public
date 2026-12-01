# Overview

This directory contains tests for the GARDENA smart Gateway that drive the
gateway over its serial console with [labgrid](https://labgrid.readthedocs.io/).

Only a serial adapter whose DTR line switches the gateway's power is
required to run the tests on a real gateway. The test host also needs a
network connection to the gateway, because some tests use SSH.

It's expected that the test run on a Linux machine.

## Flashing the Gateway

Currently there is no strategy implemented in labgrid that flashes an image to the gateway. So
it's necessary to update the gateway manually to the desired image before running the tests.

## Quick Start

### Configure Serial Adapter

To use a custom serial adapter change the serial port in `config/gateway.yaml` to the one in use.

On macOS, use `config/gateway-mac.yaml` instead of `config/gateway.yaml`. It
names the serial port by its device file, because udev is not available. Set
the device file in `LG_SERIAL_PORT`:

```
LG_SERIAL_PORT=/dev/cu.usbserial-110 uv run pytest --lg-env config/gateway-mac.yaml tests/
```

### Setup Test Project


Install uv first. Follow the [uv installation guide](https://docs.astral.sh/uv/getting-started/installation/).

If `pipx` is available, you can also run:

```
pipx install uv
```

Install project dependencies:

```
cd labgrid
uv sync --python 3.12
```

### Run Tests

```
uv run pytest --lg-env config/gateway.yaml tests/
```

### Boot Sequence and Boot Times

The `GatewayStrategy` in `tfw/strategy.py` boots the gateway at the start of
each test run. It does the following:

1. Power-cycles the gateway.
2. Waits for the login prompt on the serial console and logs in.
3. Adds the public key `ssh/id_ed25519.pub` to `authorized_keys` of root.
   The key pair is created on the first run. The `ssh` directory is not
   tracked by git.
4. Reads the gateway's IPv4 address over the serial console and connects over
   SSH. Set `address` of the `NetworkService` in `config/gateway.yaml` to
   skip the lookup.
5. Waits until `systemctl is-system-running --wait` returns.

The time from power-on to the serial login prompt, the SSH connection and the
end of the boot is measured. `tests/test_boot.py` compares these times with the
`boot_time_limits` option of the environment configuration. The times are also
written to the JUnit XML report as properties when pytest runs with
`--junitxml`.

### Console Log

Each test run writes the serial console output to the file `console_main` in the directory where the
tests are run.

## Running against QEMU

The suite runs without the bench against a QEMU instance of the same image.
Build the image first, then select the QEMU environment (from the repository root):

```
./scripts/bbwrapper.sh qemuarm gardena-image-foss-bnw
cd labgrid
uv run pytest --lg-env config/qemu.yaml tests/
```

SSH connects to a free local port, which QEMU forwards to port 22 of the
guest.

The build directory and deploy path are fixed
(`build-qemuarm/tmp/deploy/images/gardena-sg-qemuarm`), so no extra
configuration is needed. If the image was not built yet, the tests stop
with an error that names the missing `*.qemuboot.conf` file.

If a run is killed rather than stopped, a `qemu-system-arm` process stays
behind, because labgrid never reaches `on_deactivate`. Check with
`pgrep -a qemu-system-arm` and end it before the next run.

