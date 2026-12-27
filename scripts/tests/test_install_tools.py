#!/usr/bin/env python3
"""The pinned tool installer: digest before extraction, one named member, atomic install, idempotent stamp, closed
manifest shape. Archives are built here and the fetch is replaced, so nothing touches the network."""
from __future__ import annotations

import hashlib
import io
import json
import os
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import install_tools  # noqa: E402

PLATFORM = "linux-x86_64"


def archive(files: dict[str, bytes], mode: str = "w:xz") -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode=mode) as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


class InstallerTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.dest = self.root / ".cache" / "tools"
        self.fetched: list[str] = []
        self.served = archive({"tool-x86_64/README.md": b"readme", "tool-x86_64/tool": b"#!/bin/sh\necho 1.0\n"})
        original = install_tools.fetch
        self.addCleanup(setattr, install_tools, "fetch", original)
        install_tools.fetch = self.fetch

    def fetch(self, url: str) -> bytes:
        self.fetched.append(url)
        return self.served

    def manifest(self, digest: str | None = None, **override) -> Path:
        tool = {"version": "1.0.0", "url": "https://example.invalid/v{version}/{asset}",
                "assets": {PLATFORM: {"asset": "tool.tar.xz",
                                      "sha256": digest or hashlib.sha256(self.served).hexdigest()}}}
        tool.update(override)
        path = self.root / "tools.json"
        path.write_text(json.dumps({"tool": tool}))
        return path

    def main(self, manifest: Path, platform: str = PLATFORM) -> int:
        return install_tools.main(["--manifest", str(manifest), "--dest", str(self.dest), "--platform", platform])

    def test_installs_the_named_member_executable_from_the_pinned_url(self):
        self.assertEqual(self.main(self.manifest()), 0)
        target = self.dest / "bin" / "tool"
        self.assertEqual(target.read_bytes(), b"#!/bin/sh\necho 1.0\n")
        self.assertTrue(os.access(target, os.X_OK))
        self.assertEqual(self.fetched, ["https://example.invalid/v1.0.0/tool.tar.xz"])
        self.assertEqual((self.root / ".cache" / ".gitignore").read_text(), "*\n")
        self.assertEqual(sorted(p.name for p in (self.dest / "bin").iterdir()), ["tool"])

    def test_a_second_run_with_the_same_pin_fetches_nothing(self):
        manifest = self.manifest()
        self.assertEqual(self.main(manifest), 0)
        self.assertEqual(self.main(manifest), 0)
        self.assertEqual(len(self.fetched), 1)

    def test_a_new_pin_is_fetched_again(self):
        self.assertEqual(self.main(self.manifest()), 0)
        self.assertEqual(self.main(self.manifest(version="1.0.1")), 0)
        self.assertEqual(len(self.fetched), 2)

    def test_a_digest_mismatch_installs_nothing(self):
        self.assertEqual(self.main(self.manifest(digest="0" * 64)), 1)
        self.assertFalse((self.dest / "bin" / "tool").exists())
        self.assertFalse((self.dest / "tool.json").exists())

    def test_an_archive_without_exactly_one_named_member_is_refused(self):
        for files in ({"other": b"x"}, {"a/tool": b"1", "b/tool": b"2"}):
            with self.subTest(files=sorted(files)):
                self.served = archive(files, "w:gz")
                self.assertEqual(self.main(self.manifest()), 1)
                self.assertFalse((self.dest / "bin" / "tool").exists())

    def test_a_platform_without_a_pin_is_refused(self):
        self.assertEqual(self.main(self.manifest(), platform="darwin-arm64"), 1)
        self.assertEqual(self.main(self.manifest(), platform="plan9-mips"), 1)
        self.assertEqual(self.fetched, [])

    def test_the_manifest_shape_is_closed(self):
        bad = (
            {"version": "1", "url": "https://x/{asset}", "assets": {}},
            {"version": "1", "url": "http://x/{asset}", "assets": {PLATFORM: {"asset": "a", "sha256": "0" * 64}}},
            {"version": "1", "url": "https://x/", "assets": {PLATFORM: {"asset": "a", "sha256": "0" * 64}}},
            {"version": "1", "url": "https://x/{asset}", "assets": {PLATFORM: {"asset": "a", "sha256": "A" * 64}}},
            {"version": "1", "url": "https://x/{asset}", "assets": {PLATFORM: {"asset": "../a", "sha256": "0" * 64}}},
            {"version": "1", "url": "https://x/{asset}", "assets": {"linux-sparc": {"asset": "a", "sha256": "0" * 64}}},
            {"version": "1", "url": "https://x/{asset}", "assets": {PLATFORM: {"asset": "a", "sha256": "0" * 64}},
             "extra": 1},
        )
        for tool in bad:
            with self.subTest(tool=tool):
                path = self.root / "bad.json"
                path.write_text(json.dumps({"tool": tool}))
                with self.assertRaises(install_tools.ToolError):
                    install_tools.load_manifest(path)

    def test_the_committed_manifest_is_well_formed_and_pins_every_ci_platform(self):
        manifest = install_tools.load_manifest(install_tools.MANIFEST)
        for name, tool in manifest.items():
            with self.subTest(tool=name):
                self.assertEqual(set(tool["assets"]), set(install_tools.PLATFORMS))


if __name__ == "__main__":
    unittest.main()
