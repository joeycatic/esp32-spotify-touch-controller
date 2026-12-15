"""Stage the static installer and generate manifests and commands from a release."""

import argparse
import json
from pathlib import Path
import re
import shutil
from zipfile import ZIP_DEFLATED, ZipFile

from release_assets import CHIP, ESPTOOL_VERSION, load_manifest


PLATFORMS = (
    ("Linux x64", "linux-x64", "/dev/ttyACM0", ""),
    ("macOS Apple silicon", "macos-arm64", "/dev/cu.usbserial-DEVICE", ""),
    ("macOS Intel", "macos-x64", "/dev/cu.usbserial-DEVICE", ""),
    ("Windows x64", "windows-x64", "COM4", ".exe"),
)


def write_json(path, content):
    path.write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8")


def build_page(source, output, vendor, repository, assets=None):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Expected the GitHub repository as OWNER/REPO")
    manifest = load_manifest(assets) if assets is not None else None
    output.mkdir(parents=True, exist_ok=False)
    for name in ("index.html", "flash.css", "flash.js"):
        shutil.copyfile(source / name, output / name)
    shutil.copytree(vendor, output / "vendor")
    shutil.copyfile(vendor.parent.parent / "LICENSE", output / "vendor" / "LICENSE")
    releases = f"https://github.com/{repository}/releases"
    if manifest is None:
        write_json(output / "release.json", {"releases": releases})
        return

    version = manifest["version"]
    folder = output / "firmware" / version
    folder.mkdir(parents=True)
    parts = []
    pairs = []
    with ZipFile(folder / "firmware-7b.zip", "w", compression=ZIP_DEFLATED) as archive:
        archive.write(assets / "manifest.json", "manifest.json")
        for image in manifest["images"]:
            name, offset = image["file"], image["offset"]
            shutil.copyfile(assets / name, folder / name)
            archive.write(folder / name, name)
            parts.append({"path": name, "offset": int(offset, 16)})
            pairs.extend((offset, name))

    write_json(folder / "web-manifest.json", {
        "name": "ESP32 Spotify Touch Controller (Waveshare 7B)",
        "version": version,
        "new_install_prompt_erase": True,
        "new_install_improv_wait_time": 0,
        "builds": [{"chipFamily": "ESP32-S3", "parts": parts}],
    })
    settings = manifest["flash_settings"]
    write_args = ["write-flash", "--flash-mode", settings["flash_mode"], "--flash-size",
                  settings["flash_size"], "--flash-freq", settings["flash_freq"], *pairs]
    commands = []
    for label, platform, port, extension in PLATFORMS:
        prefix = ".\\" if extension else "./"
        updater = f"spotctl-update-{platform}{extension}"
        esptool = f"{prefix}esptool{extension}"
        commands.append({
            "platform": label,
            "fresh": " ".join([esptool, "--chip", CHIP, "--port", port, *write_args]),
            "update": f"{prefix}{updater} --port {port} --esptool {esptool}",
            "updater": f"{releases}/download/{version}/{updater}",
        })
    write_json(output / "release.json", {
        "version": version,
        "releases": releases,
        "details": f"{releases}/tag/{version}",
        "manifest": f"./firmware/{version}/web-manifest.json",
        "firmware": f"./firmware/{version}/firmware-7b.zip",
        "esptool": f"https://github.com/espressif/esptool/releases/tag/v{ESPTOOL_VERSION}",
        "esptoolVersion": ESPTOOL_VERSION,
        "commands": commands,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, help="directory of verified release downloads")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repository", default="joeycatic/esp32-spotify-touch-controller")
    args = parser.parse_args()
    source = Path(__file__).resolve().parents[1] / "docs" / "flash"
    vendor = source / "node_modules" / "esp-web-tools" / "dist" / "web"
    try:
        build_page(source, args.output, vendor, args.repository, args.assets)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Could not stage the installer: {error}\n")


if __name__ == "__main__":
    main()
