"""Run a test installation on Windows and close only its own window."""
import subprocess
import time
from pathlib import Path
from engine import launch_args, read
import sys

root = Path(".test-data").resolve()
data = read(root/(sys.argv[1] if len(sys.argv)>1 else "test.json"))
game = root/"instances"/data["pack"]["loader"]
game.mkdir(parents=True, exist_ok=True)
args = launch_args(root, game, data["pack"], data["settings"])
log = game/"launcher.log"
with log.open("wb") as stream:
    proc = subprocess.Popen(args, cwd=game, stdout=stream, stderr=subprocess.STDOUT)
try:
    for _ in range(90):
        time.sleep(1)
        if proc.poll() is not None:
            break
        if "textures/atlas" in log.read_text(errors="replace"):
            time.sleep(7)
            break
    print(log.read_text(errors="replace")[-1400:])
finally:
    if proc.poll() is None:
        import ctypes
        from ctypes import wintypes
        user = ctypes.windll.user32
        @ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
        def close(hwnd, unused):
            pid = wintypes.DWORD()
            user.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
            if proc.pid == pid.value and user.IsWindowVisible(hwnd):
                user.PostMessageW(hwnd,16,0,0)
            return True
        user.EnumWindows(close,0)
        try:
            proc.wait(timeout=12)
        except subprocess.TimeoutExpired:
            proc.terminate()
    print("Exit",proc.wait())
