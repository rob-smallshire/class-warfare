#!/usr/bin/env python3
"""Install Class Warfare from its floppies in dist/ on emulated Panos, as a player would, and play.

    uv run --project ~/Code/panos-micropython python tools/check-dist.py

On a fresh copy of the 6 MHz preset's hard disc: the game's DFS floppies in drive 0 in turn, dfs::0.install for the
first and the line each gives for the next, then the music's, the extras' and the source's. Then, in the directory
they made, the game must give its version and play a round of two robots to its end, and another in an extra arena,
and the source must run too.

Then on the Large 32016 Second Processor, the Cambridge Workstation's 10 MHz board, whose ADFS 1.30 reads ADFS
floppies (1.40, for the 6 MHz board, has no floppy driver): the game's ADFS floppy in drive 0, which Panos calls
adfs::4, and its install, the extras', the source's, and the game played on the hard disc. The zip is not tried,
as Beebium has no file server set up for Panos. The preset and the harness are panos-micropython's (PANOS_MICROPYTHON_DIRPATH).

Last, the game's own Beebium presets: the B+'s must start Panos 1.4f1 by itself, in the game's directory, and play;
the Master's, once its CMOS says HARD, and the Integra-B's, each started with SHIFT+BREAK, must give the version and
play a round.
"""

import argparse
import importlib.util
import os
import re
import shutil
import sys
import time
from pathlib import Path

GAME_DIRPATH = Path(__file__).resolve().parent.parent
MICROPYTHON_DIRPATH = Path(os.environ.get("PANOS_MICROPYTHON_DIRPATH", Path.home() / "Code" / "panos-micropython"))
LARGE_PRESET = "model-b-plus-large-32016-copro"
DIRECTORY = "adfs::0.$.ClassWar"
ROUND = "micropy classwar-mpy +b +m 0:20 +n robots.tracker-py robots.sniper-py"
# An extra arena's: the DMZ puts the two either side of its barrier, so they fight across it
EXTRA_ROUND = "micropy classwar-mpy +b +a dmz +m 0:20 +n robots.tracker-py robots.sniper-py"


def load(name, filepath):
    spec = importlib.util.spec_from_file_location(name, filepath)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--work", type=Path, default=GAME_DIRPATH / "build" / "check-dist")
    parser.add_argument("--speed", default="50")
    parser.add_argument("--adfs-only", action="store_true", help="only the ADFS floppies, on the 10 MHz board")
    parser.add_argument("--preset-only", action="store_true", help="only the Beebium presets")
    parser.add_argument("--bplus-only", action="store_true", help="not the Master's or the Integra-B's presets")
    arguments = parser.parse_args()
    panos_test = load("panos_test", MICROPYTHON_DIRPATH / "tools" / "panos-test.py")
    version = re.search(r'^VERSION = "([0-9.]+)"', (GAME_DIRPATH / "cwcommon.py").read_text(), re.MULTILINE).group(1)
    stem = f"classwar-{version.replace('.', '_')}"

    work_dirpath = arguments.work.resolve()
    if work_dirpath.exists():
        shutil.rmtree(work_dirpath)
    work_dirpath.mkdir(parents=True)
    # Copies, as the guest may write to a disc
    for disc_filepath in (GAME_DIRPATH / "dist").glob(f"{stem}*"):
        shutil.copyfile(disc_filepath, work_dirpath / disc_filepath.name)
    game_discs = sorted(work_dirpath.glob(f"{stem}-[0-9]*.ssd"), key=lambda path: int(path.stem.rpartition("-")[2]))
    if not game_discs:
        sys.exit(f"check-dist: no {stem}-N.ssd in dist: run tools/make-dist.py")
    failures = 0

    def booted(preset_filepath, model="model-b-plus-128k", starting=(), body=None):
        """The game's preset, as it starts: STARTING typed at the BBC's own prompt (SHIFT+BREAK pressed for
        "SHIFT+BREAK"), then nothing until Panos says how to play; then BODY, or play"""
        nonlocal failures
        machine_dirpath = work_dirpath / f"preset-{model}"
        (machine_dirpath / "console").mkdir(parents=True)
        os.environ["BEEBIUM_CONSOLE_DIRPATH"] = str(machine_dirpath / "console")
        from beebium.console.session import Console
        console = Console.launch(f"check-dist-{model}", preset=str(preset_filepath), model=model,
                                 server_args=["--speed", arguments.speed])
        panos = panos_test.Panos(machine_dirpath, arguments.speed)
        panos.console = console
        try:
            if starting:
                started = time.time()
                while not console.screen().rstrip().endswith(("*", ">")) and time.time() - started < 120:
                    time.sleep(1)
            for line in starting:
                if line == "SHIFT+BREAK":
                    console._bbc.keyboard.shift_break()
                else:
                    console._bbc.keyboard.type(line + "\r")
                    time.sleep(2)
            started = time.time()
            while "To play, type: classwar" not in console.screen() and time.time() - started < 600:
                time.sleep(2)
            screen = console.screen()
            print(f"-> (the preset, started)\n{screen.rstrip()}", flush=True)
            for expected in ("Panos 1.4f1", "adfs::0.$.ClassWar", f"Class Warfare {version}. To play, type: classwar"):
                if expected not in screen:
                    print(f"check-dist: the preset's start did not give {expected!r}")
                    failures += 1

            def step(line, timeout=600):
                text, at_prompt, seconds = panos.run(line, timeout=timeout)
                print(f"-> {line}    ({seconds:.0f} s)\n{text.rstrip()}", flush=True)
                if not at_prompt:
                    sys.exit("check-dist: no prompt")
                return text.replace("\r", "")

            (body or play)(step)
        finally:
            panos.stop()

    def played(step):
        """On the other machines: the version, and a round"""
        step(f"set dir {DIRECTORY}")
        expect(step("micropy classwar-mpy +V"), f"Class Warfare {version}", "the version")
        expect(step(ROUND, timeout=3600), ", seed 1:", "a round")

    def machine(preset, body):
        """Start PRESET on a fresh copy of its hard disc, start Panos, and run BODY."""
        machine_dirpath = work_dirpath / preset
        (machine_dirpath / "console").mkdir(parents=True)
        panos_test.PRESET = preset
        panos_test.preset_disc_filepaths(machine_dirpath)
        panos = panos_test.Panos(machine_dirpath, arguments.speed)
        try:
            panos.console = panos.Console.launch(f"check-dist-{preset}", preset=preset, server_args=[
                "--speed", arguments.speed, "--scsi-hdd", f"id=disc:image={machine_dirpath / 'disc.dat'}"])
            panos.run("*Panos", timeout=120)

            def step(line, timeout=600):
                text, at_prompt, seconds = panos.run(line, timeout=timeout)
                print(f"-> {line}    ({seconds:.0f} s)\n{text.rstrip()}", flush=True)
                if not at_prompt:
                    sys.exit("check-dist: no prompt")
                return text.replace("\r", "")

            def insert(disc_filepath):
                drive = panos.console._bbc.disc.drive(0)
                if not drive.is_empty:
                    drive.eject()
                    drive.wait_for_eject()
                drive.insert(disc_filepath)

            body(step, insert)
        finally:
            panos.stop()

    def expect(text, expected, what):
        nonlocal failures
        # Installing into a directory that is there already gives "Error in create", and goes on
        errors = text.replace("Error in create", "")
        if expected not in text or "Error" in errors or "Traceback" in text:
            print(f"check-dist: {what} did not give {expected!r}")
            failures += 1

    def play(step):
        """The installed game, in its directory: its version, a round, and the source."""
        step(f"set dir {DIRECTORY}")
        expect(step("micropy classwar-mpy +V"), f"Class Warfare {version}", "the version")
        expect(step(ROUND, timeout=3600), ", seed 1:", "a round")
        expect(step(EXTRA_ROUND, timeout=3600), ", seed 1:", "a round in the DMZ")
        expect(step("micropy source.classwar-py +V", timeout=1200), f"Class Warfare {version}", "the source")
        expect(step("copy licence-txt"), "MIT License", "licence-txt")

    def floppies(step, insert):
        for number, disc_filepath in enumerate(game_discs, 1):
            insert(disc_filepath)
            text = step("dfs::0.install" if number == 1 else f"dfs::0.install -dir {DIRECTORY}")
            expect(text, "", f"installing from {disc_filepath.name}")
        expect(text, f"Class Warfare {version} is in {DIRECTORY}", "installing the game")
        for what in ("music", "extras", "source"):
            insert(work_dirpath / f"{stem}-{what}.ssd")
            expect(step("dfs::0.install"), f"The {what} of Class Warfare {version} is in {DIRECTORY}",
                   f"installing the {what}")
        play(step)

    def adfs_floppies(step, insert):
        insert(work_dirpath / f"{stem}.adl")
        expect(step("adfs::4.$.ClassWar.install"), f"Class Warfare {version} is in {DIRECTORY}",
               "installing the game's ADL")
        if (work_dirpath / f"{stem}-music.adl").exists():
            insert(work_dirpath / f"{stem}-music.adl")
            expect(step("adfs::4.$.ClassWar.install"), "The music is in", "installing the music's ADL")
        insert(work_dirpath / f"{stem}-extras.adl")
        expect(step("adfs::4.$.ClassWar.install"), "The extra arenas are in", "installing the extras' ADL")
        insert(work_dirpath / f"{stem}-source.adl")
        expect(step("adfs::4.$.ClassWar.install"), "The source is in", "installing the source's ADL")
        play(step)

    if not (arguments.adfs_only or arguments.preset_only):
        machine(panos_test.PRESET, floppies)
    if not arguments.preset_only:
        machine(LARGE_PRESET, adfs_floppies)
    booted(work_dirpath / f"{stem}.beebium-preset")
    if not arguments.bplus_only:
        booted(work_dirpath / f"{stem}-master.beebium-preset", "master-128", ["*CONFIGURE HARD", "SHIFT+BREAK"],
               played)
        booted(work_dirpath / f"{stem}-integra-b.beebium-preset", "model-b-integra-b", ["SHIFT+BREAK"], played)
    print("check-dist: all as expected" if failures == 0 else f"check-dist: {failures} failed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
