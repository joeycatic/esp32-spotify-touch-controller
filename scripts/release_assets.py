"""Package the four separately flashable images from a 7B build."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


CHIP = "esp32s3"
ESPTOOL_VERSION = "5.3.1"
FLASH_SETTINGS = {"flash_mode": "dio", "flash_freq": "80m", "flash_size": "16MB"}
SECTOR = 0x1000
# Erasing each image's final partial sector must also stay within its range.
PARTS = {
    "bootloader": (0x0, 0x8000, "bootloader.bin"),
    "partition-table": (0x8000, 0x9000, "partition-table.bin"),
    "otadata": (0xE000, 0x10000, "ota_data_initial.bin"),
    "app": (0x10000, 0x310000, "spotify_7b.bin"),
}
VERSION = re.compile(r"v[0-9][0-9A-Za-z._+-]*\Z")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def check_size(role, size):
    start, limit, _ = PARTS[role]
    # IDF's gen_esp32part.py pads the complete partition-table binary to 3 KiB.
    exact_sizes = {"partition-table": 0xC00, "otadata": 2 * SECTOR}
    if not 0 < size <= limit - start or size != exact_sizes.get(role, size):
        raise ValueError(f"Invalid {role} image size for the 7B layout ({size} bytes)")


def changelog_notes(changelog, version):
    sections = re.split(r"^## \[([^\]]+)\][^\n]*\n", changelog, flags=re.MULTILINE)
    notes = dict(zip(sections[1::2], sections[2::2]))
    exact = notes.get(version[1:]) or notes.get(version)
    body = (exact or notes.get("Unreleased", "")).strip()
    if not body:
        raise ValueError(f"No changelog notes for {version} or Unreleased")
    return body + "\n"


def load_manifest(directory):
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if (manifest["schema"] != 1 or manifest["chip"] != CHIP or
            manifest["flash_settings"] != FLASH_SETTINGS or
            not VERSION.fullmatch(manifest["version"]) or
            not re.fullmatch(r"[0-9a-f]{40}", manifest["commit"])):
        raise ValueError("Not a supported 7B release manifest")
    parts = manifest["images"]
    if len(parts) != len(PARTS) or {part["role"] for part in parts} != PARTS.keys():
        raise ValueError("Expected exactly the four 7B flash images")
    for part in parts:
        role = part["role"]
        offset, _, name = PARTS[role]
        if part["offset"] != hex(offset) or part["file"] != name:
            raise ValueError(f"Unexpected offset or filename for {role}")
        data = (directory / name).read_bytes()
        check_size(role, len(data))
        if part["size"] != len(data) or part["sha256"] != sha256(data):
            raise ValueError(f"SHA-256 or size mismatch for {name}")
        if role == "otadata" and data != b"\xff" * len(data):
            raise ValueError("Initial OTA data must select app0 by default")
    manifest["images"] = sorted(parts, key=lambda part: int(part["offset"], 16))
    return manifest


def package(build, output, version, commit, changelog):
    if not VERSION.fullmatch(version) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Expected a v-prefixed release version and a full Git commit hash")
    args = json.loads((build / "flasher_args.json").read_text(encoding="utf-8"))
    if args["extra_esptool_args"]["chip"] != CHIP or args["flash_settings"] != FLASH_SETTINGS:
        raise ValueError("Unexpected 7B chip or flash settings in flasher_args.json")
    images = []
    payloads = {}
    flash_files = {}
    for role, (offset, _, name) in PARTS.items():
        part = args[role]
        if int(part["offset"], 16) != offset or part["encrypted"] != "false":
            raise ValueError(f"Unexpected offset or encryption for {role}")
        source = (build / part["file"]).resolve()
        if not source.is_relative_to(build.resolve()) or source.name != name:
            raise ValueError(f"Unexpected source image for {role}")
        data = source.read_bytes()
        check_size(role, len(data))
        if role == "otadata" and data != b"\xff" * len(data):
            raise ValueError("Initial OTA data must select app0 by default")
        images.append({"role": role, "offset": hex(offset), "file": name,
                       "size": len(data), "sha256": sha256(data)})
        payloads[name] = data
        flash_files[part["offset"]] = part["file"]
    if args["flash_files"] != flash_files:
        raise ValueError("flasher_args.json disagrees with its per-image offsets or files")
    manifest = {"schema": 1, "version": version, "commit": commit, "chip": CHIP,
                "flash_settings": FLASH_SETTINGS, "images": images}
    payloads["manifest.json"] = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
    checksums = "".join(f"{sha256(data)}  {name}\n" for name, data in sorted(payloads.items()))
    payloads["SHA256SUMS"] = checksums.encode("ascii")
    payloads["release-notes.md"] = changelog_notes(changelog, version).encode("utf-8")
    output.mkdir(parents=True, exist_ok=False)
    for name, data in payloads.items():
        (output / name).write_bytes(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", help="Git tag, for example v1.0.0-rc.4")
    parser.add_argument("--build-dir", type=Path, default=Path("build/firmware-idf"))
    parser.add_argument("--output-dir", type=Path, default=Path("build/release-assets"))
    args = parser.parse_args()
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        changelog = Path("CHANGELOG.md").read_text(encoding="utf-8")
        package(args.build_dir, args.output_dir, args.version, commit, changelog)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Could not package release assets: {error}\n")


if __name__ == "__main__":
    main()
