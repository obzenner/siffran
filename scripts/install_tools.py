#!/usr/bin/env python3
"""Install the pinned command-line tools the checks run into ``.cache/tools/bin`` (``make tools-install``).

``scripts/tools.json`` names each tool once: its version, the release URL template, and per platform the archive and
its SHA-256. For this machine's platform each archive is fetched with ``curl`` into memory, its digest compared with the
recorded one before anything is read from it, and only the member whose file name is the tool's name is written, by
an atomic rename, mode 0755. Nothing is extracted to disk by path, so an archive cannot place a file anywhere else.
A tool whose stamp (``.cache/tools/<tool>.json``: version and digest) already matches is left alone, so a second run
fetches nothing. A digest that differs, a platform the manifest does not list, or a manifest of any other shape is
refused with one line and nothing is installed.

The Makefile puts ``.cache/tools/bin`` on every recipe's ``PATH`` once it exists. Standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "scripts" / "tools.json"
DEST = ROOT / ".cache" / "tools"
TOOL_NAME = re.compile(r"[a-z][a-z0-9-]{0,63}")
PLATFORMS = ("darwin-arm64", "darwin-x86_64", "linux-arm64", "linux-x86_64")
TOOL_KEYS = {"version", "url", "assets"}
ASSET_KEYS = {"asset", "sha256"}
MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
FETCH_SECONDS = 120


class ToolError(Exception):
    pass


def this_platform() -> str:
    system = platform.system().lower()
    machine = {"amd64": "x86_64", "aarch64": "arm64"}.get(platform.machine().lower(), platform.machine().lower())
    return f"{system}-{machine}"


def load_manifest(path: Path) -> dict:
    """The manifest, exactly shaped: every tool has exactly its keys and every asset a lowercase 64-hex digest."""
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ToolError(f"{path}: unreadable ({exc})") from exc
    if type(manifest) is not dict or not manifest:
        raise ToolError(f"{path}: must be a non-empty object of tools")
    for name, tool in manifest.items():
        if type(name) is not str or TOOL_NAME.fullmatch(name) is None:
            raise ToolError(f"{path}: tool name {name!r} is malformed")
        if type(tool) is not dict or set(tool) != TOOL_KEYS:
            raise ToolError(f"{path}: {name} must have exactly {sorted(TOOL_KEYS)}")
        if type(tool["version"]) is not str or not tool["version"] or type(tool["url"]) is not str \
                or not tool["url"].startswith("https://") or "{asset}" not in tool["url"]:
            raise ToolError(f"{path}: {name} needs a version and an https URL template with {{asset}}")
        assets = tool["assets"]
        if type(assets) is not dict or not assets or not set(assets) <= set(PLATFORMS):
            raise ToolError(f"{path}: {name} assets must be keyed by {', '.join(PLATFORMS)}")
        for key, asset in assets.items():
            if type(asset) is not dict or set(asset) != ASSET_KEYS or type(asset["asset"]) is not str \
                    or "/" in asset["asset"] or type(asset["sha256"]) is not str or len(asset["sha256"]) != 64 \
                    or any(c not in "0123456789abcdef" for c in asset["sha256"]):
                raise ToolError(f"{path}: {name} {key} needs an archive name and a lowercase sha256")
    return manifest


def fetch(url: str) -> bytes:
    curl = shutil.which("curl")
    if curl is None:
        raise ToolError("curl is not on PATH (make tools-install fetches with it)")
    done = subprocess.run([curl, "-fsSL", "--retry", "3", "--max-filesize", str(MAX_ARCHIVE_BYTES), url],
                          capture_output=True, timeout=FETCH_SECONDS, check=False)
    if done.returncode != 0:
        raise ToolError(f"{url}: download failed ({done.stderr.decode('utf-8', 'replace').strip() or done.returncode})")
    return done.stdout


def member(archive: bytes, binary: str) -> bytes:
    """The bytes of the one regular file named ``binary`` (at any depth) in a tar archive of any compression."""
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:*") as tar:
        hits = [item for item in tar.getmembers() if item.isfile() and item.name.rsplit("/", 1)[-1] == binary]
        if len(hits) != 1:
            raise ToolError(f"the archive holds {len(hits)} files named {binary}, not one")
        handle = tar.extractfile(hits[0])
        assert handle is not None
        return handle.read()


def install(name: str, tool: dict, key: str, dest: Path) -> str:
    asset = tool["assets"].get(key)
    if asset is None:
        raise ToolError(f"{name} {tool['version']} has no pinned archive for {key}")
    stamp_path = dest / f"{name}.json"
    target = dest / "bin" / name
    stamp = {"version": tool["version"], "sha256": asset["sha256"]}
    try:
        if json.loads(stamp_path.read_text(encoding="utf-8")) == stamp and os.access(target, os.X_OK):
            return f"{name} {tool['version']} already installed"
    except (OSError, ValueError):
        pass
    url = tool["url"].format(version=tool["version"], asset=asset["asset"])
    archive = fetch(url)
    digest = hashlib.sha256(archive).hexdigest()
    if digest != asset["sha256"]:
        raise ToolError(f"{asset['asset']}: sha256 {digest} is not the pinned {asset['sha256']}")
    data = member(archive, name)
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=target.parent, prefix=f".{name}-")
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
        os.chmod(temporary, 0o755)
        os.replace(temporary, target)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    stamp_path.write_text(json.dumps(stamp) + "\n", encoding="utf-8")
    return f"{name} {tool['version']} installed ({asset['asset']}, sha256 verified)"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Install the pinned command-line tools into .cache/tools/bin.")
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--dest", type=Path, default=DEST)
    parser.add_argument("--platform", default=None, help=f"one of {', '.join(PLATFORMS)} (default: this machine)")
    args = parser.parse_args(argv)
    key = args.platform or this_platform()
    try:
        manifest = load_manifest(args.manifest)
        if key not in PLATFORMS:
            raise ToolError(f"platform {key} is not one of {', '.join(PLATFORMS)}")
        args.dest.mkdir(parents=True, exist_ok=True)
        ignore = args.dest.parent / ".gitignore"
        if args.dest.parent.name == ".cache" and not ignore.exists():
            ignore.write_text("*\n", encoding="utf-8")
        for name in sorted(manifest):
            print(install(name, manifest[name], key, args.dest))
    except (ToolError, OSError, tarfile.TarError, subprocess.TimeoutExpired) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
