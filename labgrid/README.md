# Overview

This directory contains tests for the GARDENA smart Gateway that drive the
gateway over its serial console with [labgrid](https://labgrid.readthedocs.io/).

Only a serial adapter whose RTS line switches the gateway's power is 
required to run the tests on a real gateway.

It's expected that the test run on a Linux machine.

## Flashing the Gateway

Currently there is no strategy implemented in labgrid that flashes an image to the gateway. So
it's necessary to update the gateway manually to the desired image before running the tests.

## Quick Start

### Configure Serial Adapter

To use a custom serial adapter change the serial port in `config/gateway.yaml` to the one in use.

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

The build directory and deploy path are fixed
(`build-qemuarm/tmp/deploy/images/gardena-sg-qemuarm`), so no extra
configuration is needed. If the image was not built yet, the tests stop
with an error that names the missing `*.qemuboot.conf` file.

If a run is killed rather than stopped, a `qemu-system-arm` process stays
behind, because labgrid never reaches `on_deactivate`. Check with
`pgrep -a qemu-system-arm` and end it before the next run.

## Distributed Setup

The serial adapter may be connected to another host than the one that
runs the tests. The playbook `ansible/exporter.yml` sets up a labgrid
coordinator and exporter as systemd services on that host. Set
`labgrid_serial_path` to the `ID_PATH` of the adapter, then run:

```
ansible-playbook -i <exporter-host>, -K -e labgrid_serial_path=<id-path> \
    ansible/exporter.yml
```

The coordinator only listens on localhost. The client reaches it, and the
serial port, through SSH. Create a place for the gateway once:

```
export LG_PROXY=<exporter-host>
uv run labgrid-client -p gateway create
uv run labgrid-client -p gateway add-match '<exporter-host>/gateway/*'
```

Lock the place before running the tests and unlock it afterwards:

```
uv run labgrid-client -p gateway lock
uv run labgrid-client -p gateway unlock
```
