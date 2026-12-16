import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from build_flash_page import build_page
from release_assets import changelog_notes, package, sha256
from update_7b import checked_update, selected_slot


class ReleaseAssetTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        root = Path(scratch.name)
        self.build = root / "build"
        self.output = root / "release"
        self.build.mkdir()
        self.changelog = "# Changelog\n\n## [Unreleased]\n\n- Future work.\n"
        self.commit = "0123456789abcdef0123456789abcdef01234567"
        self.images = {
            "bootloader": ("0x0", "bootloader/bootloader.bin", b"boot"),
            "partition-table": ("0x8000", "partition_table/partition-table.bin", b"p" * 3072),
            "otadata": ("0xe000", "ota_data_initial.bin", b"\xff" * 8192),
            "app": ("0x10000", "spotify_7b.bin", b"app"),
        }
        self.args = {
            "flash_settings": {"flash_mode": "dio", "flash_freq": "80m", "flash_size": "16MB"},
            "extra_esptool_args": {"chip": "esp32s3"},
            "flash_files": {},
        }
        for role, (offset, name, data) in self.images.items():
            path = self.build / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            self.args[role] = {"offset": offset, "file": name, "encrypted": "false"}
            self.args["flash_files"][offset] = name

    def package(self):
        (self.build / "flasher_args.json").write_text(json.dumps(self.args))
        package(self.build, self.output, "v1.0.0-rc.4", self.commit, self.changelog)

    def test_manifest_matches_flasher_args_and_payload_bytes(self):
        self.package()
        manifest_path = self.output / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        release_files = {part["offset"]: part["file"] for part in manifest["images"]}
        self.assertEqual(release_files, {offset: Path(name).name
                                        for offset, name in self.args["flash_files"].items()})
        self.assertEqual(manifest["version"], "v1.0.0-rc.4")
        self.assertEqual(manifest["commit"], self.commit)
        self.assertEqual(manifest["flash_settings"], self.args["flash_settings"])
        self.assertEqual(manifest["chip"], "esp32s3")
        for image in manifest["images"]:
            data = (self.output / image["file"]).read_bytes()
            self.assertEqual(data, self.images[image["role"]][2])
            self.assertEqual(image["size"], len(data))
            self.assertEqual(image["sha256"], sha256(data))
        sums = {name: digest for digest, name in
                (line.split() for line in (self.output / "SHA256SUMS").read_text().splitlines())}
        self.assertEqual(set(sums), {*release_files.values(), "manifest.json"})
        for name, digest in sums.items():
            self.assertEqual(digest, sha256((self.output / name).read_bytes()))
        self.assertEqual((self.output / "release-notes.md").read_text(), "- Future work.\n")

    def test_refuses_a_flash_map_with_extra_images(self):
        self.args["flash_files"]["0x9000"] = "nvs.bin"
        with self.assertRaisesRegex(ValueError, "disagrees"):
            self.package()
        self.assertFalse(self.output.exists())

    def test_refuses_partition_image_that_reaches_nvs(self):
        (self.build / "partition_table/partition-table.bin").write_bytes(b"a" * 4097)
        with self.assertRaisesRegex(ValueError, "partition-table image size"):
            self.package()
        self.assertFalse(self.output.exists())

    def test_refuses_truncated_partition_table(self):
        (self.build / "partition_table/partition-table.bin").write_bytes(b"p" * 3071)
        with self.assertRaisesRegex(ValueError, "partition-table image size"):
            self.package()
        self.assertFalse(self.output.exists())

    def test_refuses_app_moved_to_another_slot(self):
        self.args["app"]["offset"] = "0x310000"
        with self.assertRaisesRegex(ValueError, "Unexpected offset"):
            self.package()

    def test_release_notes_use_matching_version(self):
        changelog = self.changelog + "\n## [1.0.0-rc.3] - 2026-09-09\n\nNotes.\n"
        self.assertEqual(changelog_notes(changelog, "v1.0.0-rc.3"), "Notes.\n")

    def test_browser_manifest_and_fresh_commands_match_release_images(self):
        self.package()
        root = self.build.parent
        source = root / "html"
        vendor = root / "npm/dist/web"
        source.mkdir()
        vendor.mkdir(parents=True)
        (vendor.parent.parent / "LICENSE").write_text("Fixture")
        for name in ("index.html", "flash.css", "flash.js"):
            (source / name).touch()
        site = root / "site"
        build_page(source, site, vendor, "owner/project", self.output)
        release = json.loads((site / "release.json").read_text())
        web_manifest = site / release["manifest"]
        generated = json.loads(web_manifest.read_text())
        self.assertTrue(generated["new_install_prompt_erase"])
        self.assertEqual(len(release["commands"]), 4)
        self.assertEqual(generated["builds"], [{"chipFamily": "ESP32-S3", "parts": [
            {"path": Path(name).name, "offset": int(offset, 16)}
            for offset, name in sorted(self.args["flash_files"].items(),
                                       key=lambda pair: int(pair[0], 16))
        ]}])
        for platform in release["commands"]:
            for offset, name in self.args["flash_files"].items():
                self.assertIn(f"{offset} {Path(name).name}", platform["fresh"])
            self.assertNotIn("write-flash", platform["update"])
        with ZipFile(site / release["firmware"]) as archive:
            self.assertEqual(set(archive.namelist()), {"manifest.json", *(
                Path(name).name for name in self.args["flash_files"].values())})

    def check_update(self, ota=None, failure=None, version="5.3.1"):
        commands = []

        def fake_esptool(command, **_kwargs):
            commands.append(command[1:])
            if command[-1] == "version":
                return subprocess.CompletedProcess(command, 0, stdout=f"esptool v{version}\n")
            if failure and failure in command:
                raise subprocess.CalledProcessError(1, command)
            if "read-flash" in command:
                Path(command[-1]).write_bytes(ota)
            return subprocess.CompletedProcess(command, 0)

        with patch("update_7b.shutil.which", return_value="esptool"):
            try:
                checked_update(Path("esptool"), "serial-port", self.output, run=fake_esptool)
            finally:
                self.commands = commands

    def test_checked_update_writes_only_bootloader_table_and_app_after_checks(self):
        self.package()
        # Real ESP-IDF CRC for sequence 1, independent of the production parser.
        entry = struct.pack("<I20sII", 1, b"\xff" * 20, 2, 0x4743989A)
        self.check_update(entry + b"\xff" * (8192 - len(entry)))
        self.assertIn("verify-flash", self.commands[1])
        self.assertEqual(self.commands[2][-3:-1], ["0xe000", "8192"])
        write = self.commands[3]
        self.assertIn("write-flash", write)
        self.assertEqual(write[-6::2], ["0x0", "0x8000", "0x10000"])
        self.assertNotIn("--erase-all", write)

    def test_update_refuses_mismatched_partition_table_before_writing(self):
        self.package()
        with self.assertRaisesRegex(ValueError, "partition table"):
            self.check_update(failure="verify-flash")
        self.assertEqual(len(self.commands), 2)

    def test_update_refuses_app1_before_writing(self):
        self.package()
        entry = struct.pack("<I20sII", 2, b"\xff" * 20, 2, 0x55F63774)
        with self.assertRaisesRegex(ValueError, "selects app1"):
            self.check_update(entry + b"\xff" * (8192 - len(entry)))
        self.assertEqual(len(self.commands), 3)

    def test_update_refuses_tampered_firmware_before_connecting(self):
        self.package()
        (self.output / "spotify_7b.bin").write_bytes(b"BAD")
        with self.assertRaisesRegex(ValueError, "SHA-256 or size mismatch"):
            self.check_update()
        self.assertEqual(self.commands, [["version"]])

    def test_update_refuses_wrong_tool_version_before_connecting(self):
        self.package()
        with self.assertRaisesRegex(ValueError, "Use standalone esptool 5.3.1"):
            self.check_update(version="5.3.2")
        self.assertEqual(self.commands, [["version"]])

    def test_ota_selection_accepts_erased_sectors_and_rejects_bad_crc(self):
        self.assertEqual(selected_slot(b"\xff" * 8192), 0)
        with self.assertRaisesRegex(ValueError, "corrupt"):
            selected_slot(b"\x01" + b"\xff" * 8191)
