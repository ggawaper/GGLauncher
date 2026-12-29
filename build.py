"""Build GGLauncher on the native target OS using the current Python interpreter."""
import os
from pathlib import Path
import ssl
import sys

from PyInstaller.__main__ import run


def main():
    root = Path(__file__).resolve().parent
    os.chdir(root)
    args = ["--clean", "--noconfirm", "--name", "GGLauncher", "--specpath", "build",
            "--add-data", f"{root / 'ui'}:ui",
            "--add-data", f"{root / 'bundled' / 'ggpad' / '*.json'}:bundled/ggpad",
            "--collect-data", "minecraft_launcher_lib", "--collect-all", "webview"]
    if sys.platform == "win32":
        args += ["--onefile", "--windowed", "--icon", str(root / "ui/GGLauncher.ico")]
    elif sys.platform == "darwin":
        args += ["--onedir", "--windowed", "--icon", str(root / "ui/GGLauncher.png"),
                 "--osx-bundle-identifier", "app.gglauncher.desktop"]
    elif sys.platform == "linux":
        args += ["--onedir"]
    else:
        raise SystemExit("GGLauncher packages target Windows, macOS and Linux.")

    # Some Python distributions need a supplemental trust file beside ssl.py.
    ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    trust_file = Path(ssl.__file__).with_name("codex-rejected-cas.pem")
    if trust_file.is_file():
        args += ["--add-data", f"{trust_file}:."]
    run(args + [str(root / "launcher.py")])


if __name__ == "__main__":
    main()
