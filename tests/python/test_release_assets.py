import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from release_assets import changelog_notes, package, sha256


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
            "partition-table": ("0x8000", "partition_table/partition-table.bin", b"parts"),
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

    def test_refuses_app_moved_to_another_slot(self):
        self.args["app"]["offset"] = "0x310000"
        with self.assertRaisesRegex(ValueError, "Unexpected offset"):
            self.package()

    def test_release_notes_use_matching_version(self):
        changelog = self.changelog + "\n## [1.0.0-rc.3] - 2026-09-09\n\nNotes.\n"
        self.assertEqual(changelog_notes(changelog, "v1.0.0-rc.3"), "Notes.\n")
