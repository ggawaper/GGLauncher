"""Opt-in integration test. Downloads game files into .test-data only."""
from pathlib import Path
import subprocess
import sys
import uuid
from engine import Install, launch_args, catalog, loaders, save, VERSION

def report(label, n, count):
    if n == count or n % 250 == 0:
        print(label, n, count, flush=True)

if __name__ == "__main__":
    root = Path(".test-data").resolve()
    game = root/"instances"/"smoke"
    game.mkdir(parents=True, exist_ok=True)
    pack = dict(version="1.21.1", loader="Vanilla", build="")
    print("Versions", len(catalog(root)), flush=True)
    pack["installed"], pack["component"] = Install(root, report).install(pack, game)
    settings = dict(nick="Player", ram=2, uuid=uuid.uuid4().hex, java="")
    args = launch_args(root, game, pack, settings)
    save(root/"test.json", {"pack":pack,"settings":settings})
    print("Command", args[0], len(args), flush=True)
    print("Fabric", loaders("1.21.1","Fabric")[:2], "Forge", loaders("1.21.1","Forge")[:2], flush=True)
