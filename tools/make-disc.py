#!/usr/bin/env python3
"""Make a SCSI hard disc for an emulated B+ with a 32016 second processor, ready to play Class Warfare on.

    PANOS_PCC=.../panos-pcc uv run --project ~/Code/panos-micropython python tools/make-disc.py

The disc is Beebium's Panos disc (from its preset model-b-plus-32016-copro) with a directory ClassWar holding
micropy, a MicroPython linked with the game's engine and beeb.sprites, the game as classwar-py and the robots in
robots. MicroPython must be built first, in panos-micropython's ports/panos (PANOS_MICROPYTHON_DIRPATH,
~/Code/panos-micropython by default):

    make VARIANT=float BEEB_HOST_DIRPATH=~/Code/panos-beeb-host USER_C_MODULES=~/Code/class-warfare/cmodules \
        BUILD=build-panos-classwar

with the same PANOS_PCC, as the link uses that compiler's library. It is linked on emulated Panos, which takes a few
minutes. The disc goes to build/disc/classwar.dat and classwar.dsc.
"""

import argparse
import importlib.util
import os
import shutil
import zipfile
from pathlib import Path

GAME_DIRPATH = Path(__file__).resolve().parent.parent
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


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=GAME_DIRPATH / "build" / "disc")
    parser.add_argument("--work", type=Path, default=GAME_DIRPATH / "build" / "make-disc")
    parser.add_argument("--speed", default="50")
    arguments = parser.parse_args()

    panos_link = load("panos_link", MICROPYTHON_DIRPATH / "tools" / "panos-link.py")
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
        put(game, "classwar-py", (GAME_DIRPATH / "classwar.py").read_bytes())
        for robot_filepath in sorted((GAME_DIRPATH / "robots").glob("*.py")):
            put(game, f"robots.{robot_filepath.stem}-py", robot_filepath.read_bytes())
    print(f"make-disc: {out_dirpath / 'classwar.dat'}, with micropy of {len(program)} bytes")


if __name__ == "__main__":
    main()
