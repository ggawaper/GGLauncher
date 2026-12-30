"""Assemble a self-contained macOS app with target-specific CPython and wheels on Linux."""
import hashlib
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

from PIL import Image


def build(arch, work):
    cpu = {"arm64": "aarch64", "x64": "x86_64"}[arch]
    version = re.search(r'^VERSION = "([0-9.]+)"$', Path("engine.py").read_text(), re.M)[1]
    app = work / "GGLauncher.app"
    contents = app / "Contents"
    resources = contents / "Resources"
    resources.mkdir(parents=True)
    binary = contents / "MacOS/GGLauncher"
    binary.parent.mkdir()
    runtime = resources / "python"
    subprocess.run(["uv", "python", "install", "--no-bin", "--install-dir", str(work / "runtime"),
                    f"cpython-3.12-macos-{cpu}-none"], check=True)
    distribution, = (work / "runtime").glob("cpython-3.12.*-macos-*-none")
    distribution.rename(runtime)
    requirements = [line for line in Path("requirements.txt").read_text().splitlines()
                    if not line.startswith("pyinstaller")]
    deps = work / "runtime.txt"
    deps.write_text("\n".join(requirements))
    site = runtime / "lib/python3.12/site-packages"
    subprocess.run(["uv", "pip", "install", "--python-platform", f"{cpu}-apple-darwin",
                    "--python-version", "3.12", "--target", str(site), "-r", str(deps)],
                   env={**os.environ, "MACOSX_DEPLOYMENT_TARGET": "14.0"}, check=True)
    source = resources / "launcher"
    shutil.copytree("ui", source / "ui")
    for module in ("launcher", "account", "appearance", "desktop_test", "engine", "game_skin",
                   "item_icons", "mod_catalog", "mods", "network_test", "transfers"):
        shutil.copyfile(f"{module}.py", source / f"{module}.py")
    bundled = source / "bundled/ggpad"
    bundled.mkdir(parents=True)
    for name in ("compatibility.json", "sha256.json"):
        shutil.copyfile(Path("bundled/ggpad") / name, bundled / name)
    Image.open("ui/GGLauncher.png").save(resources / "GGLauncher.icns")
    metadata = dict(CFBundleName="GGLauncher", CFBundleIdentifier="app.gglauncher.desktop",
                    CFBundlePackageType="APPL", CFBundleExecutable=binary.name,
                    CFBundleIconFile="GGLauncher.icns", CFBundleShortVersionString=version,
                    CFBundleVersion=version, LSMinimumSystemVersion="14.0", NSHighResolutionCapable=True)
    (contents / "Info.plist").write_bytes(plistlib.dumps(metadata))
    binary.write_text("""#!/bin/sh
set -eu
cd "$(dirname "$0")/../Resources"
exec ./python/bin/python3.12 -E -s -B ./launcher/launcher.py "$@"
""")
    binary.chmod(0o755)
    subprocess.run(["sh", "-n", str(binary)], check=True)
    for module in ("webview", "minecraft_launcher_lib", "PIL", "objc", "WebKit", "Cocoa", "requests"):
        if not (site / module).is_dir():
            raise RuntimeError(f"Missing package: {module}")
    expected = "arm64" if arch == "arm64" else "x86_64"
    for path in [runtime / "bin/python3.12", *runtime.rglob("*.so"), *runtime.rglob("*.dylib")]:
        kind = subprocess.check_output(["file", "-Lb", str(path)], text=True)
        if "Mach-O" not in kind or expected not in kind:
            raise RuntimeError(f"Wrong architecture: {path} ({kind})")
    for path in app.rglob("*"):
        if path.is_symlink() and (path.readlink().is_absolute() or not path.resolve(strict=True).is_relative_to(app)):
            raise RuntimeError(f"Nonportable link: {path}")
    archive = Path(f"dist/GGLauncher-{version}-macos-{arch}.tar.gz")
    archive.parent.mkdir(exist_ok=True)
    with tarfile.open(archive, "w:gz", compresslevel=5) as output:
        output.add(app, arcname=app.name)
        output.add("README.md")
    with archive.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    (archive.parent / "SHA256SUMS.txt").write_text(f"{checksum}  {archive.name}\n")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        build(sys.argv[1], Path(directory))
