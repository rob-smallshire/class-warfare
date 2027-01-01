#!/usr/bin/env python3
"""Make Class Warfare's release discs and archive in dist/, named with the game's version.

    PANOS_PCC=.../panos-pcc uv run --project ~/Code/panos-micropython python tools/make-dist.py

MicroPython must be built first with the game's modules, as for tools/make-disc.py. The version is cwcommon.py's
VERSION, which bump-my-version keeps (.bumpversion.toml): 2026.1 gives, with _ for . in the names,

  classwar-2026_1-N.ssd       the game on DFS floppies, for a 32016 at 6 MHz: as many as it needs, as no DFS side
                              holds it whole, each with an install-cmd. The first makes the game's directory on the
                              hard disc, and each copies its files there; the one with micropy's last part joins the
                              parts. DFS has no directories, 7 letters a name and few types, so the files are kept
                              there under short names of the type -dat, and get their own names as they are copied.
  classwar-2026_1-music.ssd   the arenas' music, for a Music 5000: optional, installed after the game
  classwar-2026_1-extras.ssd  six extra arenas, with their music: optional, installed after the game
  classwar-2026_1-source.ssd  the game's source, in source, for reading, changing and running: optional too
  classwar-2026_1.adl         the game on an ADFS L floppy, a directory ClassWar as Panos keeps it on ADFS, with an
                              install-cmd to copy it to a hard disc: for a 32016 at 8 or 10 MHz, whose ADFS reads them.
                              The music too, if it fits, or else on classwar-2026_1-music.adl
  classwar-2026_1-extras.adl  the extra arenas, the same way
  classwar-2026_1-source.adl  the source, the same way
  classwar-2026_1.zip         everything, the extras too, in one directory ClassWar, for an Econet file server:
                              nothing to install
  classwar-2026_1.beebium-preset
                              a machine for Beebium, the emulator: a 128K Model B+ with the Large 32016 Second
                              Processor (10 MHz, 4 MB) and a Music 5000, and a hard disc with Panos and the game,
                              that starts Panos in the game's directory. The Panos is Daniel's 1.4f1, with Acorn's
                              faults fixed (github.com/drdpj/panos-modula2-fixed), on Beebium's own Panos disc
  classwar-2026_1-master.beebium-preset, classwar-2026_1-integra-b.beebium-preset
                              the same as a Master 128, and as a Model B with the Integra-B board. The Master's
                              CMOS must say HARD (*CONFIGURE HARD), which a preset can't: then SHIFT+BREAK starts
                              Panos. The Integra-B's IBOS says NOBOOT, so SHIFT+BREAK starts it there too

How Panos names files on each filing system is in acorn-32016-notes, filing-systems/names.md, and what to watch for
in making discs and archives in guides/discs-and-archives.md. tools/check-dist.py installs from them in emulation.
"""

import argparse
import hashlib
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

GAME_DIRPATH = Path(__file__).resolve().parent.parent
MICROPYTHON_DIRPATH = Path(os.environ.get("PANOS_MICROPYTHON_DIRPATH", Path.home() / "Code" / "panos-micropython"))
DIRECTORY = "adfs::0.$.ClassWar"     # where the install-cmds put the game, unless told another with -dir
ADL_FROM = "adfs::4.$.ClassWar"      # the ADFS floppy in drive 0, as Panos calls it
DFS_SECTORS = 800 - 2                # an 80-track side, less its catalogue
DFS_FILES = 31                       # a DFS side's catalogue
INSTALL_BYTES = 768                  # room kept on each DFS side for its install-cmd: its first lines, its last, and
INSTALL_FILE_BYTES = 64              # the joining of micropy-rif's parts; and a line for each file it copies
ADL_BYTES = 640 * 1024
ADL_INSTALL_BYTES = 4096             # room for an ADL's install-cmd, made after the rest is placed
STAMP = "1986-12-20T12:00:00"        # Panos 1.40 shows no date for 2026
# Daniel's fixed Panos: its disc 1 has the new PanosData, which is all its Upgrade puts on a hard disc
FIXED_PANOS_URL = ("https://github.com/drdpj/panos-modula2-fixed/releases/download/v1.4f1/"
                   "panos-1.4f1-disc-1.dsd")
FIXED_PANOS_SHA256 = "5d553904f0c7118c281cf5f9c3389f106b82932dae5e33e3432e777889478656"
PRESET_BASE = "model-b-plus-large-32016-copro"      # Beebium's: its hard disc, ROMs and second processor
# The other machines the game runs on, made from the B+'s preset: (the name's suffix, Beebium's model, the machine's
# name, what changes in preset.json, and what to do to start it)
OTHER_MACHINES = (
    ("master", "master-128", "Master 128",
     # The MOS's own DFS and ADFS. Its start-up options are in CMOS, so no startup
     {"sideways_bank": None, "startup": None},
     "Type *CONFIGURE HARD, then press SHIFT+BREAK to start Panos"),
    ("integra-b", "model-b-integra-b", "Model B with the Integra-B",
     # A Model B's 1770 DFS, and ADFS for the hard disc, in the motherboard's sockets; IBOS in 15. IBOS decides
     # whether BREAK boots
     {"storage": {"fdc_socket": {"id": "acorn-1770"}},
      "sideways_bank": {"slots": [{"slot": 1, "type": "rom", "image_uri": "acorn-dfs_2_26.rom"},
                                  {"slot": 2, "type": "rom", "image_uri": "acorn-adfs_1_30.rom"}]},
      "startup": None},
     "Press SHIFT+BREAK to start Panos"),
)
THUMBNAIL_SIZE = (680, 540)                          # as Beebium's own presets' pictures
# The extra arenas, on a disc of their own with their music: the rest come with the game (docs/gallery.md)
EXTRA_ARENAS = ("checkpoint", "collective", "dmz", "havana", "islands", "metro")
WIDEST = 78                          # the lines of the readmes, shown on Panos's 80 columns


def load(name, filepath):
    spec = importlib.util.spec_from_file_location(name, filepath)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def version():
    found = re.search(r'^VERSION = "([0-9.]+)"', (GAME_DIRPATH / "cwcommon.py").read_text(), re.MULTILINE)
    if not found:
        sys.exit("make-dist: no VERSION in cwcommon.py")
    return found.group(1)


class Disc:
    """oaknut's disc command, from the environment uv runs this in."""

    def __init__(self):
        self.command = Path(sys.executable).parent / "disc"

    def __call__(self, *arguments):
        subprocess.run([self.command, *map(str, arguments)], check=True, stdout=subprocess.DEVNULL)


def sectors(length):
    return max(1, math.ceil(length / 256))


def text(lines, widest=WIDEST):
    """LINES as a Panos text file. A readme's lines must fit the screen; a command file's are never shown."""
    lines = list(lines)
    for line in lines:
        if widest and len(line) > widest:
            sys.exit(f"make-dist: wider than {widest}: {line!r}")
    return "".join(line + "\n" for line in lines).encode("ascii")


def licence(make_dist):
    """licence-txt: Class Warfare's licence, which covers panos-beeb-host's library and the Music 5000 player
    adapted from Stratagem, under the same notice, and then what MicroPython's discs give for micropy: the port's,
    MicroPython's and PCC's library's."""
    notice = (GAME_DIRPATH / "LICENSE").read_text().rstrip()
    micropython = make_dist.licence()
    micropython = micropython[micropython.index("-" * 78):]
    return "\n".join([
        "CLASS WARFARE: the licences of what is in it",
        "",
        "Class Warfare, the library panos-beeb-host that it reaches the BBC Micro",
        "with, and the Music 5000 player adapted from Stratagem are under the MIT",
        "License below. micropy-rif is MicroPython for Panos, with the game's",
        "modules: its notices follow.",
        "",
        "-" * 78,
        notice,
        "",
        micropython,
    ])


def install_sectors(count):
    """The sectors kept on a DFS side for its install-cmd, which copies COUNT files"""
    return sectors(INSTALL_BYTES + INSTALL_FILE_BYTES * count)


def adl_bytes(files):
    """What FILES take on an ADL, an old-map ADFS floppy, in the game's tree (ClassWar, then each Panos name's
    directories and type, _rif and so on): its free space map, 2 sectors; the root, ClassWar and the tree's
    directories, 5 sectors each; and each file, in whole sectors"""
    directories = set()
    for panos_name, _, _ in files:
        *parts, leaf = panos_name.split(".")
        path = ""
        for part in [*parts, "_" + leaf.rpartition("-")[2]]:
            path += "." + part
            directories.add(path)
    return (2 + 5 * (2 + len(directories))) * 256 + sum(sectors(len(data)) * 256 for _, data, _ in files)


def fixed_panos_data(download_dirpath):
    """PanosData from Daniel's Panos 1.4f1 disc 1, fetched once into DOWNLOAD_DIRPATH: (the bytes, the load
    address, the exec address)"""
    from oaknut.dfs import DFS

    disc_filepath = download_dirpath / FIXED_PANOS_URL.rpartition("/")[2]
    if not disc_filepath.exists():
        download_dirpath.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(FIXED_PANOS_URL) as response:
            disc_filepath.write_bytes(response.read())
    if hashlib.sha256(disc_filepath.read_bytes()).hexdigest() != FIXED_PANOS_SHA256:
        sys.exit(f"make-dist: {disc_filepath} isn't the Panos 1.4f1 disc 1 expected: delete it to fetch it again")
    with DFS.from_file(disc_filepath, side=0) as disc:
        path = disc.root / "$.PanData"
        status = path.stat()
        return path.read_bytes(), status.load_address, status.exec_address


DFS_PY = "k.-"          # the DFS directory letter for -py, which Panos's own table leaves out: see classwar.cmd


def preset(preset_filepath, files, game_version, panos_data, cover, disc, work_dirpath):
    """A Beebium preset: PRESET_BASE's machine as a 128K Model B+ with a Music 5000, and its hard disc with the fixed
    Panos and FILES in $.ClassWar, which boots: the BBC's !BOOT starts Panos, and Panos's own startup, $.!Panos,
    ends in the game's directory. COVER, the splash screen's picture, is its thumbnail. Then the same on each of
    OTHER_MACHINES, beside it. The files made."""
    import beebium.server
    from oaknut.adfs import ADFS

    unpacked_dirpath = work_dirpath / "preset"
    unpacked_dirpath.mkdir()
    with zipfile.ZipFile(Path(beebium.server.preset_dirpath()) / f"{PRESET_BASE}.beebium-preset") as base:
        document = json.loads(base.read("preset.json"))
        hard_disc = next(extension["config"] for extension in document["extensions"]
                         if extension["name"] == "scsi-hard-disc")
        stem = hard_disc["image"].rpartition(".")[0]
        for suffix in (".dat", ".dsc"):
            (unpacked_dirpath / f"classwar{suffix}").write_bytes(base.read(stem + suffix))
    hard_disc["image"] = "classwar.dat"
    image_filepath = unpacked_dirpath / "classwar.dat"

    directories = set()
    for panos_name, _, _ in files:
        *parts, leaf = panos_name.split(".")
        path = "ClassWar"
        for part in [*parts, "_" + leaf.rpartition("-")[2]]:
            path += "." + part
            directories.add(path)
    for directory in ["ClassWar"] + sorted(directories, key=lambda path: (path.count("."), path)):
        disc("mkdir", f"{image_filepath}:{directory}")
        disc("set-datestamp", f"{image_filepath}:{directory}", STAMP)
    for panos_name, data, _ in files:
        *parts, leaf = panos_name.split(".")
        name, _, kind = leaf.rpartition("-")
        filepath = work_dirpath / "tree" / "preset" / panos_name
        filepath.parent.mkdir(parents=True, exist_ok=True)
        filepath.write_bytes(data)
        disc("put", "--meta-format", "none", "--filetype", "0xfff", "--datestamp", STAMP, "--access", "WR/R",
             f"{image_filepath}:{'.'.join(['ClassWar', *parts, '_' + kind, name])}", filepath)

    data, load_address, exec_address = panos_data
    with ADFS.from_file(image_filepath) as hard:
        # As Upgrade does, less the copy of the old one
        path = hard.root / "PanosLib" / "PanosData"
        path.write_bytes(data)
        path.set_load_address(load_address)
        path.set_exec_address(exec_address)
        startup = hard.root / "!Panos"
        startup.write_bytes(startup.read_bytes().rstrip(b"\n") + text([
            "",
            "$",
            "$ . Class Warfare's: robots, -py, on DFS floppies as k.NAME; without",
            "$ . a letter Panos can't save robot-py to dfs::0. Acorn left k to users",
            f"$ .Set File$dfs:-py\t{DFS_PY}",
            "$",
            "$ . Class Warfare's: start in its directory",
            "$ set dir adfs::0.$.ClassWar",
            f"$ .echo Class Warfare {game_version}. To play, type: classwar",
        ]))
        # The library set first: a Master configured NODIR doesn't
        (hard.root / "!BOOT").write_bytes(b"*LIB $.Library\r*Panos\r")
        hard.boot_option = 3        # *EXEC !BOOT

    document.update({
        "model": "model-b-plus-128k",
        "name": f"Class Warfare {game_version}",
        "release_date": "1986",
        "description": "Class Warfare on Panos 1.4f1: 128K Model B+, Large 32016 Second Processor (10 MHz, 4 MB), "
                       "Music 5000, and a hard disc with the game in adfs::0.$.ClassWar",
        "startup": {"auto_boot": True},
    })
    document.pop("machine_description", None)
    document["extensions"].append({"name": "hybrid-music-5000"})
    (unpacked_dirpath / "preset.json").write_text(json.dumps(document, indent=2) + "\n")

    from PIL import Image
    picture = cover.convert("RGB")
    picture.thumbnail(THUMBNAIL_SIZE, Image.LANCZOS)
    thumbnail = Image.new("RGB", THUMBNAIL_SIZE)
    thumbnail.paste(picture, ((THUMBNAIL_SIZE[0] - picture.width) // 2, (THUMBNAIL_SIZE[1] - picture.height) // 2))
    thumbnail.quantize(256).save(unpacked_dirpath / "thumbnail.png", optimize=True)

    server_filepath = beebium.server.executable_filepath()
    subprocess.run([server_filepath, "model-b-plus-128k", "export-preset", unpacked_dirpath, "--output",
                    preset_filepath], check=True, stdout=subprocess.DEVNULL)
    made = [preset_filepath]

    # The same hard disc, on the other machines the game runs on
    for suffix, model, machine, changes, starting in OTHER_MACHINES:
        machine_dirpath = work_dirpath / f"preset-{suffix}"
        shutil.copytree(unpacked_dirpath, machine_dirpath)
        other = json.loads(json.dumps(document))
        for key, value in changes.items():
            if value is None:
                other.pop(key, None)
            else:
                other[key] = value
        other.update({
            "model": model,
            "name": f"Class Warfare {game_version} ({machine})",
            "description": f"Class Warfare on Panos 1.4f1: {machine}, Large 32016 Second Processor (10 MHz, 4 MB), "
                           f"Music 5000, and a hard disc with the game in adfs::0.$.ClassWar. {starting}.",
        })
        (machine_dirpath / "preset.json").write_text(json.dumps(other, indent=2) + "\n")
        other_filepath = preset_filepath.with_name(f"{preset_filepath.stem}-{suffix}{preset_filepath.suffix}")
        subprocess.run([server_filepath, model, "export-preset", machine_dirpath, "--output", other_filepath],
                       check=True, stdout=subprocess.DEVNULL)
        made.append(other_filepath)
    return made


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=GAME_DIRPATH / "dist")
    parser.add_argument("--work", type=Path, default=GAME_DIRPATH / "build" / "make-dist")
    arguments = parser.parse_args()

    panos_link = load("panos_link", MICROPYTHON_DIRPATH / "tools" / "panos-link.py")
    micropython_dist = load("micropython_dist", MICROPYTHON_DIRPATH / "tools" / "make-dist.py")
    make_disc = load("make_disc", GAME_DIRPATH / "tools" / "make-disc.py")
    make_splash = load("make_splash", GAME_DIRPATH / "tools" / "make-splash.py")
    from PIL import Image

    game_version = version()
    stem = f"classwar-{game_version.replace('.', '_')}"
    work_dirpath = arguments.work.resolve()
    if work_dirpath.exists():
        shutil.rmtree(work_dirpath)
    work_dirpath.mkdir(parents=True)
    panos_link.link("classwar", work_dirpath / "link", work_dirpath)
    out_dirpath = arguments.out.resolve()
    out_dirpath.mkdir(parents=True, exist_ok=True)
    for old_filepath in out_dirpath.glob("classwar-*"):
        old_filepath.unlink()
    disc = Disc()

    # Every file, by its Panos name in the game's directory, with its name on DFS: the game, the music, the source
    game = [
        ("micropy-rif", (work_dirpath / "micropy-classwar-rif").read_bytes(), None),
        ("classwar-mpy", make_disc.bytecode(GAME_DIRPATH / "classwar.py"), "game"),
        ("classwar-cmd", (GAME_DIRPATH / "classwar.cmd").read_bytes(), "start"),
        ("check-cmd", (GAME_DIRPATH / "check.cmd").read_bytes(), "check"),
        ("setup-vdu", make_splash.SETUP_VDU, "vdu"),
        ("logo-dat", (GAME_DIRPATH / "art" / "logo.dat").read_bytes(), "logo"),
        ("splash-scr", make_splash.screen_bytes(make_splash.cover(Image.open(GAME_DIRPATH / "art" / "splash.png"))),
         "cover"),
    ]
    for number, robot_filepath in enumerate(sorted((GAME_DIRPATH / "robots").glob("*.py")), 1):
        source = robot_filepath.read_bytes()
        for line_number, line in enumerate(source.decode().splitlines(), 1):
            if len(line) > make_disc.ROBOT_WIDEST:
                sys.exit(f"make-dist: {robot_filepath}:{line_number} is wider than {make_disc.ROBOT_WIDEST}")
        game.append((f"robots.{robot_filepath.stem}-py", source, f"rob{number}"))
    arena_names = sorted(path.stem for path in (GAME_DIRPATH / "arenas").glob("*.arn"))
    for name in arena_names:
        if len(name) > 10:
            sys.exit(f"make-dist: arenas/{name}.arn: ADFS and Panos keep 10 letters of a name at most")
    if missing := set(EXTRA_ARENAS) - set(arena_names):
        sys.exit(f"make-dist: no extra arenas {', '.join(sorted(missing))}")
    music, extras = [], []
    for number, name in enumerate(arena_names, 1):
        extra = name in EXTRA_ARENAS
        (extras if extra else game).append(
            (f"arenas.{name}-arn", (GAME_DIRPATH / "arenas" / f"{name}.arn").read_bytes(), f"map{number}"))
        (extras if extra else game).append(
            (f"arenas.{name}-art", (GAME_DIRPATH / "arenas" / f"{name}.art").read_bytes(), f"pic{number}"))
        if (GAME_DIRPATH / "arenas" / f"{name}.mus").exists():
            (extras if extra else music).append(
                (f"arenas.{name}-mus", (GAME_DIRPATH / "arenas" / f"{name}.mus").read_bytes(), f"mus{number}"))
    # The source in its own directory, source, which an import of the source's searches first (sys.path[0] is the
    # script's directory): beside the bytecode, -py before -mpy, the bytecode's imports would compile the source
    source = [("source.classwar-py", (GAME_DIRPATH / "classwar.py").read_bytes(), "source")] + [
        (f"source.{module}-py", (GAME_DIRPATH / f"{module}.py").read_bytes(), dfs_name)
        for module, dfs_name in zip(make_disc.GAME_MODULES, ("scomm", "srobot", "sgame", "sscrn"))]
    for _, data, _ in game + music + extras + source:
        if not data:
            sys.exit("make-dist: an empty file, which DFS can't keep safely")

    licence_data = licence(micropython_dist).encode("ascii")
    readme_data = text(line.replace("@VERSION@", game_version)
                       for line in (GAME_DIRPATH / "panos" / "readme.txt").read_text().splitlines())
    made = []

    def disc_readme(lines):
        return text([f"CLASS WARFARE {game_version}", ""] + lines)

    # The DFS floppies. Each set: (what, its files, the discs' names, the disc's titles, the last line of its install)
    def dfs_set(files, names, title, first_lines, finish, makes_directories=False, directories=()):
        """FILES on as many DFS sides as they need, micropy-rif split among them: each side's files, as (the Panos
        name, the data, the DFS name), the parts of micropy-rif as part1-rif, part2-rif... The whole files go
        first, then the parts fill the space they leave: so that DFS's 31 names a side don't leave space unused"""
        licence_sectors = sectors(len(licence_data))
        sides = [[]]
        # Each side's catalogue and readme-txt, and its files; and the first's licence-txt, which its install copies:
        # the others leave it out, for room
        used = [4 + licence_sectors]

        def full(side, data):
            """Whether DATA would overfill SIDE, with its install-cmd, which grows with the files it copies"""
            return used[side] + sectors(len(data)) + install_sectors(len(sides[side]) + 1) > DFS_SECTORS

        whole = [entry for entry in files if entry[2] is not None]
        parted = [data for _, data, dfs_name in files if dfs_name is None]
        # The whole files first, leaving a name on each side for a part of micropy-rif, if there is one
        most = DFS_FILES - 3 - (1 if parted else 0)
        for panos_name, data, dfs_name in whole:
            if full(-1, data) or len(sides[-1]) >= most:
                sides.append([])
                used.append(4)
            sides[-1].append((panos_name, data, f"d.{dfs_name}"))
            used[-1] += sectors(len(data))
        # Then micropy-rif, in parts that fill what the sides have left, and more sides if need be
        parts = 0
        side = 0
        for data in parted:
            offset = 0
            while offset < len(data):
                if side == len(sides):
                    sides.append([])
                    used.append(4)
                room = DFS_SECTORS - used[side] - install_sectors(len(sides[side]) + 1)
                if room < 8 or len(sides[side]) + 3 >= DFS_FILES:
                    side += 1
                    continue
                piece = data[offset:offset + room * 256]
                parts += 1
                sides[side].append((f"part{parts}", piece, f"r.part{parts}"))
                used[side] += sectors(len(piece))
                offset += len(piece)
        count = len(sides)
        for number, side in enumerate(sides, 1):
            name = names(number, count)
            image_filepath = out_dirpath / name
            disc("create", image_filepath, "--title", title(number, count)[:12])
            lines = [
                f"$ .key Dir[{DIRECTORY}]",
                f"$ . Install Class Warfare {game_version} on a hard disc: {first_lines(number, count)}",
                f"$ . With this disc in drive 0:",
                f"$ .    dfs::0.install                    into {DIRECTORY}",
                "$ .    dfs::0.install -dir NAME          or into the directory NAME",
            ]
            if makes_directories and number == 1:
                # Only the first: the rest go where it made them. Without -force, a directory that is there
                # already gives "Already exists" and the command file goes on; with it, create would replace the
                # directory, and refuse one with files in it
                lines += ["$ create -dir <Dir>", "$ create -dir <Dir>.robots", "$ create -dir <Dir>.arenas"]
            if number == 1:
                lines += [f"$ create -dir <Dir>.{directory}" for directory in directories]
            for panos_name, data, dfs_name in side:
                letter, _, leaf = dfs_name.partition(".")
                kind = {"r": "rif", "d": "dat"}[letter]
                if panos_name.startswith("part"):
                    lines.append(f"$ copy dfs::0.{leaf}-{kind} -to <Dir>.micropy{panos_name[4:]}-rif -force")
                else:
                    lines.append(f"$ copy dfs::0.{leaf}-{kind} -to <Dir>.{panos_name} -force")
            if parts and any(panos_name == f"part{parts}" for panos_name, _, _ in side):
                # copy appends each file after the first to the one it makes
                pieces = ",".join(f"<Dir>.micropy{n}-rif" for n in range(1, parts + 1))
                lines.append(f"$ copy {pieces} -to <Dir>.micropy-rif -force")
                lines += [f"$ delete <Dir>.micropy{n}-rif -noconfirm" for n in range(1, parts + 1)]
            if makes_directories and number == 1:
                lines.append("$ copy dfs::0.licence-txt -to <Dir>.licence-txt -force")
            if number < count:
                lines.append(f"$ .echo Now put disc {number + 1} in drive 0, and type: dfs::0.install -dir <Dir>")
            else:
                lines += finish
            install = text(lines, None)
            if sectors(len(install)) > install_sectors(len(side)):
                sys.exit(f"make-dist: {name}'s install-cmd is longer than install_sectors allows for")

            def add(inner, data):
                filepath = work_dirpath / "dfs" / name / inner
                filepath.parent.mkdir(parents=True, exist_ok=True)
                filepath.write_bytes(data)
                disc("put", "--meta-format", "none", f"{image_filepath}:{inner}", filepath)

            add("e.install", install)
            add("t.readme", disc_readme(readme_lines(number, count)))
            if number == 1:
                add("t.licence", licence_data)
            for panos_name, data, dfs_name in side:
                add(dfs_name, data)
            made.append(image_filepath)
        return count

    play = [
        "$ set dir <Dir>",
        f"$ .echo Class Warfare {game_version} is in <Dir>, now the current directory. Type: classwar",
    ]

    def readme_lines(number, count):
        return [
            f"Disc {number} of {count} of the game, to install on a hard disc, with the",
            "Panos prompt's current directory where you like. Put disc 1 in drive 0, and:",
            "   dfs::0.install                 into adfs::0.$.ClassWar, or",
            "   dfs::0.install -dir NAME       into the directory NAME",
            "Then each next disc, and the line the one before it gives. Then, in the",
            "game's directory:",
            "   classwar",
            "To have the arenas' music, with a Music 5000, install the music disc too,",
            "classwar-...-music.ssd, the same way. Its readme-txt says how to play.",
            "For six more arenas, install classwar-...-extras.ssd the same way.",
        ]

    game_count = dfs_set([("readme-txt", readme_data, "guide")] + game, lambda number, count: f"{stem}-{number}.ssd",
                         lambda number, count: f"CLASSWAR {number}",
                         lambda number, count: f"disc {number} of {count}.", play, makes_directories=True)

    def extra_set(files, what, title, about, directories=()):
        nonlocal readme_lines

        def lines(number, count):
            return [about, "", "Install the game first, then put this disc in drive 0, and type:",
                    "   dfs::0.install                 into adfs::0.$.ClassWar, or",
                    "   dfs::0.install -dir NAME       into the directory NAME, where the game is"]

        readme_lines = lines
        dfs_set(files, lambda number, count: f"{stem}-{what}.ssd", lambda number, count: title,
                lambda number, count: f"the {what}.",
                [f"$ .echo The {what} of Class Warfare {game_version} is in <Dir>."], directories=directories)

    extra_set(music, "music", "CW MUSIC", "The arenas' music, for a Music 5000, each arena's own.")
    extra_set(extras, "extras", "CW EXTRAS", "Six extra arenas, with barriers, and their music.")
    extra_set(source, "source", "CW SOURCE", "The game's source, in source: micropy source.classwar-py",
              ("source",))

    # ADFS and NFS keep name-type as _type.name: the file name in the directory _type, with the RISC OS filetype
    # &FFF, which Panos gives every file, and a date in the 1980s
    def tree(image_filepath, files, install):
        disc("create", image_filepath)
        directories = set()
        for panos_name, _, _ in files:
            *parts, leaf = panos_name.split(".")
            path = "ClassWar"
            for part in [*parts, "_" + leaf.rpartition("-")[2]]:
                path += "." + part
                directories.add(path)
        for directory in ["ClassWar"] + sorted(directories, key=lambda path: (path.count("."), path)):
            disc("mkdir", f"{image_filepath}:{directory}")
            disc("set-datestamp", f"{image_filepath}:{directory}", STAMP)
        for panos_name, data, _ in files:
            *parts, leaf = panos_name.split(".")
            name, _, kind = leaf.rpartition("-")
            filepath = work_dirpath / "tree" / image_filepath.name / panos_name
            filepath.parent.mkdir(parents=True, exist_ok=True)
            filepath.write_bytes(data)
            inner = ".".join(["ClassWar", *parts, "_" + kind, name])
            disc("put", "--meta-format", "none", "--filetype", "0xfff", "--datestamp", STAMP, "--access", "WR/R",
                 f"{image_filepath}:{inner}", filepath)
        made.append(image_filepath)

    def adl_install(files, what, finish, makes_directories=False, directories=()):
        lines = [
            f"$ .key Dir[{DIRECTORY}],From[{ADL_FROM}]",
            f"$ . Copy {what} from this ADFS floppy to a hard disc:",
            f"$ .    {ADL_FROM}.install             into {DIRECTORY}",
            f"$ .    {ADL_FROM}.install -dir NAME   or into the directory NAME",
        ]
        if makes_directories:
            lines += ["$ create -dir <Dir>", "$ create -dir <Dir>.robots", "$ create -dir <Dir>.arenas"]
        lines += [f"$ create -dir <Dir>.{directory}" for directory in directories]
        for panos_name, _, _ in files:
            if panos_name != "install-cmd":
                lines.append(f"$ copy <From>.{panos_name} -to <Dir>.{panos_name} -force")
        return text(lines + finish, None)

    common = [("readme-txt", readme_data, None), ("licence-txt", licence_data, None)]
    adl_music = adl_bytes(game + common + music) + ADL_INSTALL_BYTES <= ADL_BYTES
    adl_game = game + common + (music if adl_music else [])
    adl_game.append(("install-cmd", adl_install(adl_game, f"Class Warfare {game_version}", play, True), None))
    tree(out_dirpath / f"{stem}.adl", adl_game, True)
    if not adl_music:
        files = music + [("install-cmd", adl_install(music, "the arenas' music",
                                                     [f"$ .echo The music is in <Dir>."]), None)]
        tree(out_dirpath / f"{stem}-music.adl", files, True)
    files = extras + [("install-cmd", adl_install(extras, "the extra arenas",
                                                  ["$ .echo The extra arenas are in <Dir>.arenas."]), None)]
    tree(out_dirpath / f"{stem}-extras.adl", files, True)
    files = source + [("install-cmd", adl_install(source, "the game's source",
                                                  [f"$ .echo The source is in <Dir>.source: micropy source.classwar-py"],
                                                  directories=("source",)), None)]
    tree(out_dirpath / f"{stem}-source.adl", files, True)
    tree(out_dirpath / f"{stem}.zip", game + music + extras + source + common, False)
    made += preset(out_dirpath / f"{stem}.beebium-preset", game + music + extras + source + common, game_version,
                   fixed_panos_data(GAME_DIRPATH / "build" / "downloads"),
                   Image.open(GAME_DIRPATH / "art" / "splash.png"), disc, work_dirpath)

    for filepath in made:
        shown_filepath = filepath.relative_to(GAME_DIRPATH) if filepath.is_relative_to(GAME_DIRPATH) else filepath
        print(f"{filepath.stat().st_size:8d}  {shown_filepath}")
    print(f"make-dist: {game_count} game floppies; the music {'on' if adl_music else 'beside'} the game's ADL")


if __name__ == "__main__":
    main()
