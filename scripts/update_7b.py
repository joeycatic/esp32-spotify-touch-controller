"""Update a provisioned Waveshare 7B with a verified release and esptool."""

import argparse
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import zlib

from release_assets import CHIP, ESPTOOL_VERSION, PARTS, SECTOR, load_manifest


def selected_slot(data):
    if len(data) != 2 * SECTOR:
        raise ValueError("Could not read both OTA metadata sectors")
    sequences = []
    for offset in (0, SECTOR):
        header = data[offset:offset + 32]
        if header == b"\xff" * 32:
            continue
        sequence, state, checksum = struct.unpack("<I20xII", header)
        # Match ESP-IDF bootloader_common_ota_select_crc and reject surprises.
        if (sequence in (0, 0xFFFFFFFF) or state not in (0, 1, 2, 3, 4, 0xFFFFFFFF) or
                checksum != zlib.crc32(header[:4], 0xFFFFFFFF)):
            raise ValueError("OTA metadata is corrupt or unrecognized")
        if state not in (3, 4):  # ESP_OTA_IMG_INVALID and ESP_OTA_IMG_ABORTED
            sequences.append(sequence)
    if not sequences and data != b"\xff" * len(data):
        raise ValueError("OTA metadata has no valid boot selection")
    return (max(sequences, default=1) - 1) % 2


def run_esptool(command, **kwargs):
    # esptool is a separate executable. Restore its system library search path.
    env = os.environ.copy()
    if getattr(sys, "frozen", False):
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.kernel32.SetDllDirectoryW(None)
        elif sys.platform.startswith("linux"):
            original = env.get("LD_LIBRARY_PATH_ORIG")
            if original is None:
                env.pop("LD_LIBRARY_PATH", None)
            else:
                env["LD_LIBRARY_PATH"] = original
    return subprocess.run(command, env=env, **kwargs)


def checked_update(esptool, port, firmware, *, run=run_esptool):
    executable = shutil.which(os.fspath(esptool.resolve()))
    if executable is None:
        raise ValueError(f"esptool executable not found at {esptool}")
    version = run([executable, "version"], check=True, capture_output=True, text=True)
    if not re.search(rf"(?m)^esptool v{re.escape(ESPTOOL_VERSION)}\s*$", version.stdout):
        raise ValueError(f"Use standalone esptool {ESPTOOL_VERSION}")

    with TemporaryDirectory(prefix="spotctl-update-") as temporary:
        work = Path(temporary)
        # Flash only the verified copies, even if the Downloads folder changes.
        for name in ("manifest.json", *(part[2] for part in PARTS.values())):
            shutil.copyfile(firmware / name, work / name)
        manifest = load_manifest(work)
        images = {part["role"]: part for part in manifest["images"]}
        prefix = [executable, "--chip", CHIP, "--port", port]
        partition = images["partition-table"]
        ota = images["otadata"]
        ota_readback = work / "ota-readback.bin"
        try:
            run(prefix + ["--after", "no-reset-stub", "verify-flash",
                          partition["offset"], str(work / partition["file"])], check=True)
        except subprocess.CalledProcessError as error:
            raise ValueError("Could not verify the live partition table. Update cancelled before writing.") from error
        run(prefix + ["--before", "no-reset", "--after", "no-reset-stub", "read-flash",
                      ota["offset"], str(ota["size"]), str(ota_readback)], check=True)
        if selected_slot(ota_readback.read_bytes()) != 0:
            raise ValueError("This board selects app1. Update cancelled before writing.")

        settings = manifest["flash_settings"]
        command = prefix + ["--before", "no-reset", "write-flash", "--flash-mode",
                            settings["flash_mode"], "--flash-size", settings["flash_size"],
                            "--flash-freq", settings["flash_freq"]]
        for part in manifest["images"]:
            if part["role"] != "otadata":
                command.extend((part["offset"], str(work / part["file"])))
        run(command, check=True)  # esptool verifies each written image.


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "Connect one ESP32-S3-Touch-LCD-7B via UART1 / USB TO UART and route the CH343 DIP "
        "switch to the ESP32. Keep that board connected throughout the update. "
        "The update keeps NVS and OTA selection. UNVERIFIED ON HARDWARE."))
    parser.add_argument("--port", required=True, help="UART1 port (for example COM4 or /dev/ttyACM0)")
    parser.add_argument("--esptool", type=Path, required=True,
                        help=f"path to Espressif's standalone esptool {ESPTOOL_VERSION} executable")
    parser.add_argument("--firmware", type=Path, default=Path.cwd(),
                        help="directory containing manifest.json and the four release images (default: current folder)")
    args = parser.parse_args(argv)
    try:
        checked_update(args.esptool, args.port, args.firmware)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Update failed: {error}\nDisconnect all power for ten seconds before reconnecting UART1.\n")
    print("Update written and verified. Disconnect all power for ten seconds before reconnecting UART1.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
