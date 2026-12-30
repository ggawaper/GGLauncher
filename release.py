"""Archive this host's frozen launcher and generate SHA-256 checksums."""
import hashlib
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path
import platform
import sys
import tarfile
import zipfile

from engine import VERSION

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"


def write_notices():
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    notices = ["GGLauncher — third-party notices", "Python", (
        python_license.read_text(encoding="utf-8") if python_license.is_file()
        else "https://docs.python.org/3/license.html")]
    packages = ["minecraft-launcher-lib", "pywebview", "requests", "certifi", "charset-normalizer",
                "idna", "urllib3", "bottle", "filelock", "Pillow", "typing-extensions", "packaging",
                "proxy_tools", "PyInstaller"]
    if sys.platform == "win32":
        packages += ["pythonnet", "cffi", "clr-loader", "pycparser"]
        notices.append("Microsoft Edge WebView2 — https://www.nuget.org/packages/Microsoft.Web.WebView2/")
    elif sys.platform == "darwin":
        packages += ["pyobjc-core"] + [f"pyobjc-framework-{name}" for name in (
            "Cocoa", "Quartz", "WebKit", "Security", "UniformTypeIdentifiers")]
    else:
        packages += ["QtPy", "PySide6", "PySide6_Addons", "PySide6_Essentials", "shiboken6"]
        qt_version = distribution("PySide6").version
        qt_series = ".".join(qt_version.split(".")[:2])
        notices.append(
            "Qt and Qt for Python — LGPLv3/GPL licenses for the included modules\n"
            "https://www.gnu.org/licenses/lgpl-3.0.html\n"
            "https://doc.qt.io/qt-6/licensing.html\n"
            f"https://download.qt.io/archive/qt/{qt_series}/{qt_version}/single/\n"
            f"https://github.com/qtproject/pyside-pyside-setup/tree/v{qt_version}\n"
            "The Qt libraries are dynamically linked and can be replaced in the unpacked application."
        )
    for package in packages:
        try:
            installed = distribution(package)
        except PackageNotFoundError:
            continue
        notices.append(f"{installed.metadata['Name']} {installed.version}")
        for file in installed.files or ():
            if file.name.lower().startswith(("license", "copying", "notice")) and any(
                    part.endswith(".dist-info") for part in file.parts):
                notices.append(file.locate().read_text(encoding="utf-8", errors="replace"))
    notices.append("proxy_tools — MIT License. https://github.com/jtushman/proxy_tools")
    notices.append("PyInstaller bootloader — https://pyinstaller.org/en/stable/license.html")
    path = DIST / "THIRD-PARTY.txt"
    path.write_text("\n\n".join(notices), encoding="utf-8")
    return path


def unix_archive(target, application, documents, deck=False):
    archive = DIST / f"GGLauncher-{VERSION}-{target}.tar.gz"
    with tarfile.open(archive, "w:gz", compresslevel=5) as output:
        output.add(application, arcname=application.name)
        for path in documents:
            output.add(path, arcname=path.name)
        if deck:
            output.add(ROOT / "packaging" / "steam-deck.sh", arcname="GGLauncher/SteamDeck.sh",
                       filter=make_executable)
    return archive


def make_executable(member):
    member.mode = 0o755
    return member


def main():
    machine = platform.machine().lower()
    arch = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(machine)
    if sys.platform == "win32" and arch == "x64":
        application = DIST / "GGLauncher.exe"
    elif sys.platform == "darwin" and arch in ("x64", "arm64"):
        application = DIST / "GGLauncher.app"
    elif sys.platform == "linux" and arch == "x64":
        application = DIST / "GGLauncher"
    else:
        raise SystemExit(f"No release target for {sys.platform}/{machine}.")
    executable = {
        "win32": application,
        "darwin": application / "Contents" / "MacOS" / "GGLauncher",
        "linux": application / "GGLauncher",
    }[sys.platform]
    if not executable.is_file():
        raise SystemExit(f"Run build.py first. Missing {executable}")

    documents = [ROOT / "README.md", write_notices()]
    if sys.platform == "win32":
        archive = DIST / f"GGLauncher-{VERSION}-win-{arch}.zip"
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as output:
            for path in [application, *documents]:
                output.write(path, path.name)
        with zipfile.ZipFile(archive) as output:
            if output.testzip() is not None:
                raise RuntimeError(f"Invalid ZIP archive: {archive}")
        artifacts = [application, archive]
    elif sys.platform == "darwin":
        artifacts = [unix_archive(f"macos-{arch}", application, documents)]
    else:
        artifacts = [unix_archive(f"linux-{arch}", application, documents),
                     unix_archive("steam-deck", application, documents, deck=True)]

    sums = []
    for path in artifacts:
        with path.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        sums.append(f"{checksum}  {path.name}\n")
        print(path)
    (DIST / "SHA256SUMS.txt").write_text("".join(sums), encoding="ascii", newline="\n")


if __name__ == "__main__":
    main()
