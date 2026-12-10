import logging
import re
import time
from collections import namedtuple
from datetime import datetime, timedelta
from pathlib import Path

import pytest

logger = logging.getLogger(__name__)

# TODO: REMOVE just for development
handler = logging.FileHandler("test_rm.log", encoding="utf-8")
logger.addHandler(handler)

# NOTES:
# │    Item   │                     Path                     │             Meaning               │                      Remarks                           │
# | --------- | -------------------------------------------- | --------------------------------- | ------------------------------------------------------ |
# │ bundled   │ /usr/share/gardena/firmware/<PV>/gateway.bin │ RM firmware shipped in this image │ Recipe do_install                                      │
# │ current   │ /usr/share/gardena/firmware/current          │ Symlink to the bundled version    | path used by rm-flashtool                              |
# │ latest    │ /etc/rm-firmware-version.latest              │ Target version for the RM         │ same version as current/bundeled                       │
# │ installed │ /etc/rm-firmware-version                     │ Version last flashed to the RM    │ written by rm-flashtool after flashing the RM firmware |
# Reading the version from the RM would yield  he same version as in /etc/rm-firmware-version.

TEST_FIRMWARE = (
    Path(__file__).parent.parent
    / "test-data"
    / "gateway-firmware-zephyr-3.6.1"
    / "zephyr.bin"
)

FirmwareWithVersion = namedtuple("FirmwareWithVersion", ["path", "version"])

TEST_FIRMWARE_PATH = "/tmp/zephyr.bin"
TEST_FIRMWARE_VERSION = "3.6.1"

@pytest.mark.parametrize("script", [
    "lb_radio_gateway",
    "rm-flashing",
])
def test_rm_scripts_as_shell(shell, script):
    """Test that the scripts are shell scripts and not Python anymore."""
    # There is no `file` command in the gateway, so we check the shebang line instead.
    shebang = shell.run_check(f"head -n 1 /usr/bin/{script}")
    assert shebang[0] == "#!/bin/sh"

def test_rm_flashtool_removed(shell):
    # The rm-flashtool script was merged into rm-flashing.
    shell.run_check(f"test ! -e /usr/bin/rm-flashtool")
    # Make sure that these files still exist.
    shell.run_check(f"test -e /usr/bin/rm-flashing")
    shell.run_check(f"test -e /usr/bin/lb_radio_gateway")


def test_using_sim3u_flasher(shell):
    shell.run_check(f"grep sim3u-flasher /usr/bin/rm-flashing")
    output, _, exit_code = shell.run(f"grep -i openocd /usr/bin/rm-flashing")
    assert exit_code != 0, f"rm-flashtool should not use openocd: {output}"


#@pytest.mark.skip("Not yet implemented: check that openocd is not in the rootfs")
def test_openocd_not_in_rootfs(shell):
    out = shell.run_check(f"find /usr/bin/ -iname openocd")
    assert len(out) == 0, f"openocd should not be in the rootfs: {out}"


def shell_run_check_read_single_line(shell, command):
    stdout = shell.run_check(command)
    return stdout[0].strip()


@pytest.fixture(scope="function")
def restore_original_gateway_firmware(shell):
    """Replace the firmware link with an empty directory and restore the link afterwards."""
    current_fw_dir = "/usr/share/gardena/firmware/current"
    original_version = shell_run_check_read_single_line(shell, f"readlink {current_fw_dir}")
    assert re.match(r"^\d+\.\d+\.\d+$", original_version), f"Unexpected firmware directory: {original_version}"
    shell.run_check(f"rm -rf {current_fw_dir} && mkdir {current_fw_dir}")
    yield original_version
    shell.run_check(f"rm -rf {current_fw_dir} && ln -s {original_version} {current_fw_dir}")
    flash_rm(shell)


def read_fw_version_from_api(shell) -> str:
    for attempt in range(3):
        command = "/usr/bin/lb_radio_gateway -u /run/lemonbeatd/radiomodule_api get_app_version"
        stdout, _, status_code = shell.run(command, timeout=120)
        if status_code != 0:
            logger.debug(f"Attempt {attempt + 1}: Failed to read RM firmware version from API: {stdout}")
            time.sleep(attempt + 1)  # Wait longer for each attempt
            continue
        version_from_api = stdout[0].strip()
        return version_from_api

    raise Exception("Failed to read RM firmware version from API after 3 attempts")


def read_fw_version_on_rm(shell):
    version_from_api = read_fw_version_from_api(shell)

    etc_file_to_read = "/etc/rm-firmware-version"
    version_from_file = shell_run_check_read_single_line(shell, f"cat {etc_file_to_read}")
    logger.info(f"RM firmware version on radio module ({etc_file_to_read}): {version_from_file}")

    assert version_from_file == version_from_api, f"Expected RM version {version_from_file}, got {version_from_api}"
    return version_from_file


def configure_firmware_to_install(shell, firmware: FirmwareWithVersion):
    original_gateway_firmware = "/usr/share/gardena/firmware/current/gateway.bin"
    logger.info(f"Installing RM firmware {firmware.path} with version {firmware.version} as {original_gateway_firmware}")
    shell.run_check(f"cp {firmware.path} {original_gateway_firmware}")
    shell.run_check(f"echo {firmware.version} > /etc/rm-firmware-version.latest")
    logger.info(f"RM firmware version on rootfs (/etc/rm-firmware-version.latest): {firmware.version}")


def log_rm_firmware_versions(shell):
    version_target = shell_run_check_read_single_line(shell, "cat /etc/rm-firmware-version.latest")
    version_on_rm = shell_run_check_read_single_line(shell, "cat /etc/rm-firmware-version")
    logger.info(f"RM firmware version on rootfs:       {version_target}")
    logger.info(f"RM firmware version on radio-module: {version_on_rm}")

def flash_rm(shell):
    logger.info("Flashing RM firmware")
    logger.info("Before flashing, RM firmware versions:")
    log_rm_firmware_versions(shell)
    shell.run_check("/usr/bin/rm-flashing", timeout=120)
    time.sleep(1)
    shell.run_check("systemctl restart reset-rm")
    shell.run_check(f"systemctl reset-failed")
    shell.run_check("systemctl restart lemonbeatd lwm2mserver cloudadapter fwrolloutd", timeout=120)
    time.sleep(1)
    logger.info("After flashing, RM firmware versions:")
    log_rm_firmware_versions(shell)


def assert_rm_version(shell, expected_version):
    logger.info(f"Asserting RM firmware version is {expected_version}")
    version = read_fw_version_on_rm(shell)
    assert version == expected_version, (
        f"Expected RM version {expected_version}, got {version}"
    )

# @pytest.mark.skip
@pytest.mark.qemu_incompatible("RM firmware flashing is not supported in QEMU")
def test_flash_rm(restore_original_gateway_firmware, gateway_system_is_running, gateway_ssh, shell):
    version_from_usr_share = restore_original_gateway_firmware

    original_firmware = FirmwareWithVersion(path=f"/usr/share/gardena/firmware/{version_from_usr_share}/gateway.bin", version=version_from_usr_share)
    gateway_ssh.put(str(TEST_FIRMWARE), TEST_FIRMWARE_PATH)
    old_firmware = FirmwareWithVersion(path=TEST_FIRMWARE_PATH, version=TEST_FIRMWARE_VERSION)

    logger.info(
        f"#################### Starting test_flash_rm: original firmware {original_firmware.version}, old firmware {old_firmware.version} ####################")

    datetime_start = datetime.now()
    datetime_end = datetime_start + timedelta(minutes=2)
    logger.info(f"Test started at {datetime_start.isoformat()} expected to end at {datetime_end.isoformat()}")
    iteration = 0
    while datetime.now() <  datetime_end:
        logger.info(f"============================== Flashing RM firmware test (iteration {iteration}) ==============================")
        logger.info(f"Test time {datetime_start.isoformat()}")
        configure_firmware_to_install(shell, old_firmware)
        flash_rm(shell)
        assert_rm_version(shell, old_firmware.version)

        configure_firmware_to_install(shell, original_firmware)
        flash_rm(shell)
        assert_rm_version(shell, original_firmware.version)
        iteration += 1
