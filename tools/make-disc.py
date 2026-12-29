#!/usr/bin/env python3
"""Make a SCSI hard disc for an emulated B+ with a 32016 second processor, ready to play Class Warfare on.

    PANOS_PCC=.../panos-pcc uv run --project ~/Code/panos-micropython python tools/make-disc.py

The disc is Beebium's Panos disc (from its preset model-b-plus-32016-copro) with a directory ClassWar holding
micropy, a MicroPython linked with the game's modules, cwengine and sprites; the game, compiled to bytecode by
mpy-cross from PyPI (through uvx), as classwar-mpy and its modules, cwcommon-mpy and the rest, with their source in
source (micropy source.classwar-py runs it), which starts minutes later; the robots in
robots; the arenas, with their pictures and any music, in arenas; and classwar-cmd, which shows the cover (splash-scr, from art/splash.png by tools/make-splash.py, with
setup-vdu) while the game starts. MicroPython must be built first, in panos-micropython's ports/panos (PANOS_MICROPYTHON_DIRPATH,
~/Code/panos-micropython by default):

    make VARIANT=float USER_C_MODULES=~/Code/class-warfare/cmodules \
        BUILD=build-panos-classwar

with the same PANOS_PCC, as the link uses that compiler's library: PCC 0.6.0 or later, whose panos-pcc --link links it
on this machine, in under a second. The disc goes to build/disc/classwar.dat and classwar.dsc.
"""

import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROBOT_WIDEST = 78                   # the Panos editor's lines: robots are edited there
# The game's modules beside classwar.py, each compiled by itself, imported by it: as -mpy beside classwar-mpy, and
# their source, with classwar-py's, in the directory source, so that the source doesn't shadow the bytecode
GAME_MODULES = ("cwcommon", "cwrobot", "cwgame", "cwscreen")
GAME_DIRPATH = Path(__file__).resolve().parent.parent
MPY_CROSS = "mpy-cross==1.29.0.post2"     # the MicroPython of the port, 1.29
MICROPYTHON_DIRPATH = Path(os.environ.get("PANOS_MICROPYTHON_DIRPATH", Path.home() / "Code" / "panos-micropython"))


def load(name, filepath):
    spec = importlib.util.spec_from_file_location(name, filepath)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def put(directory, panos_name, data):
    """A file as Panos keeps it on ADFS: robots.tracker-py is robots._py.tracker"""
    *directories, leaf = panos_name.split(".")
    name, _, kind = leaf.rpartition("-")
    path = directory
    for part in [*directories, "_" + kind]:
        path = path / part
        if not path.exists():
            path.mkdir()
    (path / name).write_bytes(data)


def bytecode(source_filepath):
    """The source compiled by mpy-cross, named as the source for tracebacks"""
    with tempfile.TemporaryDirectory() as temporary_dirpath:
        output_filepath = Path(temporary_dirpath) / (source_filepath.stem + ".mpy")
        subprocess.run(["uvx", "--from", MPY_CROSS, "mpy-cross", "-o", str(output_filepath), source_filepath.name],
                       cwd=source_filepath.parent, check=True)
        return output_filepath.read_bytes()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=GAME_DIRPATH / "build" / "disc")
    parser.add_argument("--work", type=Path, default=GAME_DIRPATH / "build" / "make-disc")
    parser.add_argument("--speed", default="50")
    arguments = parser.parse_args()

    panos_link = load("panos_link", MICROPYTHON_DIRPATH / "tools" / "panos-link.py")
    make_splash = load("make_splash", GAME_DIRPATH / "tools" / "make-splash.py")
    from PIL import Image
    import beebium.server
    from oaknut.adfs import ADFS

    work_dirpath = arguments.work.resolve()
    work_dirpath.mkdir(parents=True, exist_ok=True)
    panos_link.link("classwar", work_dirpath / "link", work_dirpath, arguments.speed)
    program = (work_dirpath / "micropy-classwar-rif").read_bytes()

    out_dirpath = arguments.out.resolve()
    if out_dirpath.exists():
        shutil.rmtree(out_dirpath)
    out_dirpath.mkdir(parents=True)
    preset_filepath = Path(beebium.server.preset_dirpath()) / f"{panos_link.panos_test.PRESET}.beebium-preset"
    with zipfile.ZipFile(preset_filepath) as preset:
        for name in preset.namelist():
            if Path(name).suffix in (".dat", ".dsc"):
                (out_dirpath / ("classwar" + Path(name).suffix)).write_bytes(preset.read(name))
    with ADFS.from_file(out_dirpath / "classwar.dat") as disc:
        game = disc.root / "ClassWar"
        game.mkdir()
        put(game, "micropy-rif", program)
        put(game, "classwar-mpy", bytecode(GAME_DIRPATH / "classwar.py"))
        put(game, "source.classwar-py", (GAME_DIRPATH / "classwar.py").read_bytes())
        for module in GAME_MODULES:
            put(game, f"{module}-mpy", bytecode(GAME_DIRPATH / f"{module}.py"))
            put(game, f"source.{module}-py", (GAME_DIRPATH / f"{module}.py").read_bytes())
        put(game, "classwar-cmd", (GAME_DIRPATH / "classwar.cmd").read_bytes())
        put(game, "setup-vdu", make_splash.SETUP_VDU)
        put(game, "logo-dat", (GAME_DIRPATH / "art" / "logo.dat").read_bytes())
        put(game, "splash-scr", make_splash.screen_bytes(make_splash.cover(
            Image.open(GAME_DIRPATH / "art" / "splash.png"))))
        for robot_filepath in sorted((GAME_DIRPATH / "robots").glob("*.py")):
            text = robot_filepath.read_bytes()
            for number, line in enumerate(text.decode().splitlines(), 1):
                if len(line) > ROBOT_WIDEST:
                    sys.exit(f"make-disc: {robot_filepath}:{number} is {len(line)} characters, wider than the "
                             f"Panos editor's {ROBOT_WIDEST}")
            put(game, f"robots.{robot_filepath.stem}-py", text)
        arena_filepaths = (GAME_DIRPATH / "arenas").iterdir()
        for arena_filepath in sorted(p for p in arena_filepaths if p.suffix in (".arn", ".art", ".mus")):
            put(game, f"arenas.{arena_filepath.stem}-{arena_filepath.suffix[1:]}", arena_filepath.read_bytes())
    print(f"make-disc: {out_dirpath / 'classwar.dat'}, with micropy of {len(program)} bytes")


if __name__ == "__main__":
    main()
