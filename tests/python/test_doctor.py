import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


DOCTOR = Path(__file__).resolve().parents[2] / "scripts" / "doctor.sh"


@unittest.skipUnless(os.name == "posix", "POSIX doctor")
class DoctorTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.idf = self.root / "idf"
        self.tools = self.root / "tools"
        self.port = self.root / "uart1"
        self.port.touch()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.env = {**os.environ, "IDF_PATH": str(self.idf), "IDF_TOOLS_PATH": str(self.tools),
                    "PORT": str(self.port), "PATH": f"{self.bin}:{os.environ['PATH']}"}

    def fake_executable(self, path, body):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    def check_doctor(self):
        paths_before = sorted(self.root.rglob("*"))
        result = subprocess.run(["bash", DOCTOR], cwd=self.root, env=self.env,
                                capture_output=True, text=True)
        self.assertEqual(paths_before, sorted(self.root.rglob("*")))
        return result

    def test_missing_install_prints_clone_and_leaves_path_absent(self):
        result = self.check_doctor()
        self.assertEqual(result.returncode, 1)
        self.assertIn("git clone --recursive --branch v5.5.5", result.stdout)
        self.assertFalse(self.idf.exists())
        self.assertFalse(self.tools.exists())

    def test_wrong_version_requests_new_checkout(self):
        (self.idf / "tools").mkdir(parents=True)
        (self.idf / "tools" / "idf.py").touch()
        self.fake_executable(self.bin / "git", "echo v5.5.4")
        result = self.check_doctor()
        self.assertEqual(result.returncode, 1)
        self.assertIn("found v5.5.4", result.stdout)
        self.assertIn("esp-idf-v5.5.5", result.stdout)

    def test_ready_idf_and_python_environment_pass(self):
        (self.idf / "tools").mkdir(parents=True)
        (self.idf / "tools" / "idf.py").touch()
        self.fake_executable(self.bin / "git", "echo v5.5.5")
        for tool in ("curl", "tar", "g++"):
            self.fake_executable(self.bin / tool, "exit 0")
        self.fake_executable(self.tools / "python_env/idf5.5_py3.12_env/bin/python", 'test "$1" = -B')
        result = self.check_doctor()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("OK  ESP-IDF v5.5.5", result.stdout)
        self.assertIn("OK  ESP-IDF Python environment", result.stdout)


@unittest.skipUnless(shutil.which("pwsh"), "PowerShell unavailable")
class PowerShellDoctorTests(unittest.TestCase):
    def test_missing_install_prints_clone_and_leaves_path_absent(self):
        with tempfile.TemporaryDirectory() as scratch:
            idf = Path(scratch) / "idf"
            tools = Path(scratch) / "tools"
            result = subprocess.run([
                "pwsh", "-NoProfile", "-File", DOCTOR.with_suffix(".ps1"),
                "-IdfPath", idf, "-IdfToolsPath", tools,
            ], cwd=scratch, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("git clone --recursive --branch v5.5.5", result.stdout)
            self.assertFalse(idf.exists())
            self.assertFalse(tools.exists())
