#!/usr/bin/env python3
"""Run a battle on emulated Panos, with pictures of the screen as it goes.

    VARIANT=classwar uv run --project ~/Code/panos-micropython python tools/panos-battle.py \
        [--at 20 --at 60] [--every 10] [--options "+a citadel +s 7"] robots/tracker.py robots/sniper.py ...

Uses panos-micropython's tools/panos-test.py (PANOS_MICROPYTHON_DIRPATH, ~/Code/panos-micropython by default) to make
a hard disc with MicroPython, which must be built with the game's modules (make VARIANT=float
USER_C_MODULES=~/Code/class-warfare/cmodules FROZEN_MANIFEST=$HOME/Code/class-warfare/manifest.py
BUILD=build-panos-classwar in its ports/panos), linked on this machine, and runs

    micropy classwar-py [options] robots.NAME-py ...

with each robot file on the disc as robots.NAME-py. It saves the screen at each --at, in emulated seconds after the
battle starts, and at the end, as OUT/battle-SECONDS.png and OUT/battle-end.png, and prints what the game printed.
"""

import argparse
import importlib.util
import os
import sys
from pathlib import Path

GAME_DIRPATH = Path(__file__).resolve().parent.parent
MICROPYTHON_DIRPATH = Path(os.environ.get("PANOS_MICROPYTHON_DIRPATH", Path.home() / "Code" / "panos-micropython"))


def load_panos_test():
    spec = importlib.util.spec_from_file_location("panos_test", MICROPYTHON_DIRPATH / "tools" / "panos-test.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_disc_modules():
    """The game's modules beside classwar.py, as tools/make-disc.py has them"""
    spec = importlib.util.spec_from_file_location("make_disc", GAME_DIRPATH / "tools" / "make-disc.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.GAME_MODULES


def put(disc, panos_name, data):
    """A file on the disc as Panos names it: work.robots.tracker-py is work.robots._py.tracker"""
    *directories, leaf = panos_name.split(".")
    name, _, kind = leaf.rpartition("-")
    path = disc.root
    for directory in [*directories, "_" + kind]:
        path = path / directory
        if not path.exists():
            path.mkdir()
    (path / name).write_bytes(data)


def save(panos, png_filepath):
    image = panos.console._bbc.video.capture_frame().to_pil_image().convert("RGB")
    image.resize((640, 512)).save(png_filepath)
    print(f"panos-battle: {png_filepath}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("robots", nargs="+", type=Path)
    parser.add_argument("--options", default="", help="the game's options, such as \"-a citadel -s 7\"")
    parser.add_argument("--at", type=float, action="append", default=[], help="emulated seconds to take a picture at")
    parser.add_argument("--every", type=float, help="also a picture every so many emulated seconds, from the first --at")
    parser.add_argument("--out", type=Path, default=GAME_DIRPATH / "build" / "shots")
    parser.add_argument("--work", type=Path, default=GAME_DIRPATH / "build" / "panos-battle")
    parser.add_argument("--speed", default="50")
    parser.add_argument("--timeout", type=float, default=3600, help="emulated seconds for the battle")
    arguments = parser.parse_args()

    panos_test = load_panos_test()
    from oaknut.adfs import ADFS

    work_dirpath = arguments.work.resolve()
    if work_dirpath.exists():
        import shutil
        shutil.rmtree(work_dirpath)
    (work_dirpath / "console").mkdir(parents=True)
    arguments.out.mkdir(parents=True, exist_ok=True)
    panos_test.make_disc(work_dirpath, [])
    names = []
    with ADFS.from_file(work_dirpath / "disc.dat") as disc:
        for module in ("classwar", *make_disc_modules()):
            put(disc, f"work.{module}-py", (GAME_DIRPATH / f"{module}.py").read_bytes())
        for arena_filepath in sorted((GAME_DIRPATH / "arenas").glob("*.ar[nt]")):
            put(disc, f"work.arenas.{arena_filepath.stem}-{arena_filepath.suffix[1:]}", arena_filepath.read_bytes())
        for robot_filepath in arguments.robots:
            name = f"robots.{robot_filepath.stem}-py"
            if name not in names:
                put(disc, "work." + name, robot_filepath.read_bytes())
            names.append(name)

    panos = panos_test.Panos(work_dirpath, arguments.speed)
    try:
        panos.start()
        command = " ".join(["micropy classwar-py +b", arguments.options, *names]).replace("  ", " ")
        print(f"panos-battle: {command}")
        start = panos.seconds()
        result = panos.console.run(command, prompt="->", wait=False)
        output = []
        times = sorted(arguments.at)
        if arguments.every and times:
            times = [times[0] + i * arguments.every for i in range(int((arguments.timeout - times[0]) / arguments.every))]
        for at in times:
            wait = at - (panos.seconds() - start)
            if wait > 0:
                result = panos.console.read(prompt="->", timeout=wait)
                output.append(result.data)
                if result.at_prompt:
                    break
            save(panos, arguments.out / f"battle-{at:g}.png")
        else:
            result = panos.console.read(prompt="->", timeout=arguments.timeout)
            output.append(result.data)
        save(panos, arguments.out / "battle-end.png")
        print(f"panos-battle: {panos.seconds() - start:.1f} emulated seconds")
        print(b"".join(output).decode("utf-8", "replace").replace("\r", ""))
    finally:
        panos.stop()


if __name__ == "__main__":
    main()
