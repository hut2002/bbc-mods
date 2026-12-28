"""Regression tests for the release packager; no game/runtime required."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "make-release.py"


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "tools").mkdir()
        (self.root / "manager").mkdir()
        self.script = self.root / "tools" / SCRIPT.name
        shutil.copyfile(SCRIPT, self.script)
        self.catalog = self.root / "manager" / "catalog.json"
        self.catalog.write_text('{"version":"0.0.0"}\n', encoding="utf-8")
        self.before = self.catalog.read_bytes()
        self.loader = self.make_file("loader.dll", b"loader")
        self.payload = self.make_file("payload.dll", b"payload")
        self.output = self.root / "dist"

    def make_file(self, name, data=b"fixture"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def pack(self, *plugins):
        cmd = [sys.executable, str(self.script), "--universal", "--loader",
               str(self.loader), "--payload", str(self.payload), "--version",
               "1.2.3", "--out", str(self.output)]
        for plugin in plugins:
            cmd.extend(["--plugin", str(plugin)])
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30)

    def rejected(self, result, message):
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)
        self.assertEqual(self.catalog.read_bytes(), self.before)
        self.assertFalse(self.output.exists(), "Invalid input must not create release output")

    def test_duplicate_plugin_names(self):
        a = self.make_file("one/example.dll")
        b = self.make_file("two/example.dll", b"different")
        self.rejected(self.pack(a, b), "duplicate plugin filename")

    def test_case_insensitive_collision(self):
        a = self.make_file("one/Example.dll")
        b = self.make_file("two/example.dll")
        self.rejected(self.pack(a, b), "duplicate plugin filename")

    def test_missing_plugin(self):
        self.rejected(self.pack(self.root / "missing.dll"), "plugin is not a file")

    def test_directory_is_not_plugin(self):
        path = self.root / "folder.dll"
        path.mkdir()
        self.rejected(self.pack(path), "plugin is not a file")

    def test_missing_payload(self):
        self.payload.unlink()
        self.rejected(self.pack(), "payload is not a file")

    def test_missing_loader(self):
        self.loader.unlink()
        self.rejected(self.pack(), "loader is not a file")

    def test_existing_release_preserved_on_invalid_input(self):
        good = self.pack()
        self.assertEqual(good.returncode, 0, good.stderr)
        snapshot = {p.name: p.read_bytes() for p in self.output.iterdir()}
        catalog = self.catalog.read_bytes()
        a = self.make_file("a/example.dll")
        b = self.make_file("b/example.dll")
        result = self.pack(a, b)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(snapshot, {p.name: p.read_bytes() for p in self.output.iterdir()})
        self.assertEqual(catalog, self.catalog.read_bytes())

    def test_missing_legacy_exe(self):
        result = subprocess.run(
            [sys.executable, str(self.script), "--exe", str(self.root / "missing.exe"),
             "--version", "1.2.3", "--out", str(self.output)],
            capture_output=True, text=True, timeout=30)
        self.rejected(result, "exe is not a file")

    def test_valid_legacy_exe(self):
        exe = self.make_file("launcher.exe", b"legacy")
        runtime = self.make_file("runtime/nested/readme.txt", b"runtime")
        result = subprocess.run(
            [sys.executable, str(self.script), "--exe", str(exe), "--runtime",
             str(runtime.parent.parent), "--version", "1.2.3", "--out", str(self.output)],
            capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads((self.output / "catalog.json").read_text())
        archive = self.output / data["package"]["file"]
        with zipfile.ZipFile(archive) as z:
            self.assertEqual(z.read("bin/launcher.exe"), b"legacy")
            self.assertEqual(z.read("bin/nested/readme.txt"), b"runtime")

    def test_valid_package_matches_catalog(self):
        a = self.make_file("one/a.dll", b"a")
        b = self.make_file("two/b.dll", b"b")
        result = self.pack(a, b)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads((self.output / "catalog.json").read_text())
        archive = self.output / data["universal"]["file"]
        self.assertEqual(data["universal"]["sha256"], hashlib.sha256(archive.read_bytes()).hexdigest())
        self.assertEqual(data["universal"]["size"], archive.stat().st_size)
        with zipfile.ZipFile(archive) as z:
            self.assertCountEqual(z.namelist(), ["bin/xinput1_4.dll", "bin/bbc_mods.dll", "bin/mods/a.dll", "bin/mods/b.dll"])
            for p in (a, b):
                self.assertEqual(z.read(f"bin/mods/{p.name}"), p.read_bytes())
                self.assertEqual(data["universal"]["plugins"][f"mods/{p.name}"], hashlib.sha256(p.read_bytes()).hexdigest())
        self.assertEqual(self.catalog.read_bytes(), (self.output / "catalog.json").read_bytes())

    def test_no_plugins(self):
        result = self.pack()
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads((self.output / "catalog.json").read_text())
        self.assertEqual(data["universal"]["plugins"], {})


if __name__ == "__main__":
    unittest.main()
