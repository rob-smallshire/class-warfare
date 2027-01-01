# Developing Class Warfare

How the game is made, built and tested. To play it, or to write robots, see the [README](../README.md).

The game runs on the BBC Micro's 32016 second processor, in
[MicroPython for Acorn Panos](https://github.com/rob-smallshire/panos-micropython). The BBC Micro itself, a B+, a
Master 128 or a Model B with the Integra-B, draws the battle at 25 frames a second with the game's own sprite code.
It moves each robot smoothly between the places the game sends it a few times a second, and it makes the sounds,
writing the sound chip itself: the shots, hits and explosions the game tells it of, the Ministry's siren, and the
time running out. The sprite code reaches
the host through [panos-beeb-host](https://github.com/rob-smallshire/panos-beeb-host).

It is developed and tested in emulation, in [Beebium](https://github.com/rob-smallshire/beebium). Version 2026.5 has
also run on real hardware: a Master 128 with a 10 MHz 32016 and 1 MB, under Panos 1.4f1, from an Econet file server.

## What's here

| | |
|---|---|
| `classwar.py` | the game's start: its options, and running rounds, leagues and tournaments |
| `cwcommon.py` | what the game's parts share: the constants, the colours, the clock, the random numbers, the cover |
| `cwrobot.py` | what a robot is given, loading a robot's file, and checking a robot (`+c`) |
| `cwgame.py` | the arenas, a round, and leagues and tournaments |
| `cwscreen.py` | the screens: the font, the logo, choosing, setting up, the round's side, the results |
| `robots/` | the robots: spinner, tracker, crawler, sniper and hawk |
| `arenas/` | the arenas: each a text file of its walls, starts and colours, its picture, and its music ([arenas.md](arenas.md)) |
| `cmodules/cwengine` | the engine, a MicroPython C module: the robots' bodies, the bullets, the senses, the Ministry, the moves sent to the host |
| `cmodules/sprites` | the `sprites` module, for MicroPython on Panos |
| `host/sprites.asm`, `include/`, `src/` | the tanks themselves: 6502 code drawing them in the host, and the C library that drives it ([sprites.md](sprites.md)) |
| `host/music/` | the Music 5000 player, adapted from Stratagem's |
| `tests/` | tests of the tanks: in emulation, and the host code in a 6502 simulator |
| `examples/sprites_demo.py` | six tanks circling, with no game: the sprites alone |
| `art/arenas/`, `tools/make-arena.py` | the arenas' pictures, and the tool that paints them and makes them into the game's |
| `art/music/`, `tools/make-music.py`, `tools/m5/` | the arenas' music: the scores, and the tool and compiler that make each into a sideways RAM bank's image |
| `art/logo.txt`, `tools/make-logo.py` | the logo at the top of the panel, a pixel map, made into the cells the game draws in each arena's colours (`art/logo.dat`) |
| `classwar.cmd`, `art/splash.png`, `tools/make-splash.py` | the command file that starts the game, and the cover it shows meanwhile, made into a MODE 1 screen |
| `tools/new-robot.py` | a new robot from a template |
| `tools/tank-shapes.py` | the tanks' designs, painted at every angle as `src/tank_shapes.c` |
| `tools/panos-battle.py` | a battle in emulation, with pictures of the screen |
| `tools/make-disc.py` | the disc to play on |
| `tools/make-dist.py`, `tools/check-dist.py`, `panos/readme.txt` | the release's floppies and zip, the check that installs from them, and the readme they install |
| `.bumpversion.toml`, `.github/workflows/build.yml` | the version, and the build that tests, makes the discs and publishes a release |

## Building

The game needs a MicroPython built with its C modules and its Python frozen in, from panos-micropython's
`ports/panos`, with panos-beeb-host beside this repository (or `BEEB_HOST_DIRPATH` naming it):

    make VARIANT=float USER_C_MODULES=~/Code/class-warfare/cmodules \
        FROZEN_MANIFEST=$HOME/Code/class-warfare/manifest.py BUILD=build-panos-classwar

and, to try battles without the screen, the same for the host:

    make TARGET=host VARIANT=float USER_C_MODULES=~/Code/class-warfare/cmodules \
        FROZEN_MANIFEST=$HOME/Code/class-warfare/manifest.py BUILD=build-host-classwar

`manifest.py` freezes the modules `cwcommon`, `cwrobot`, `cwgame` and `cwscreen` into the program as bytecode (24
KB): they live there, not in the heap, and nothing reads them from the disc. A change to them needs MicroPython
built again (make doesn't see a changed manifest's flags: after adding or removing one, delete the build directory),
unless their source is beside the script: an import looks in the script's directory before the frozen modules.
`classwar.py` itself stays a file, `classwar-mpy`. `micropython-lib`, a submodule of MicroPython, must be checked
out, though the game uses none of it: MicroPython's build insists. So must MicroPython's own `mpy-cross`, which
compiles the modules to freeze them: `make -C micropython/mpy-cross` in panos-micropython.
    build-host-classwar/micropython ~/Code/class-warfare/classwar.py robots/tracker.py robots/sniper.py

On the host the game has no screen and no clock: it plays the battle and prints the results. Every option works
there too (`+L` and `+K` print each round and the final table), which makes it the quick way to try a robot over
many rounds.

After a change to `host/sprites.asm`, make the host code again, as `src/sprites_code.c`; it needs beebasm:

    uv run --project ~/Code/panos-beeb-host python ~/Code/panos-beeb-host/tools/assemble-host.py --project .

## The disc

    uv run --project ~/Code/panos-micropython python tools/make-disc.py

makes a SCSI hard disc, `build/disc/classwar.dat` and `classwar.dsc`, with Panos and the game in a directory
`ClassWar`. It links micropy from the Panos build, with the game's modules frozen in, compiles the game's start to
bytecode with mpy-cross (`classwar-mpy`, which starts minutes sooner than the source), puts the source in the
directory `source` (run it from the game's directory as `micropy source.classwar-py`), and puts in every robot and
arena. The game is in modules because MicroPython compiles a module whole, in the heap: one file of all of it no
longer fitted. The source is in its own directory because an import looks in the script's directory first: beside
`classwar-mpy`, the source would be compiled instead of the frozen modules being used.

classwar-cmd shows the cover (`star load`s it into the BBC Micro's screen memory) within about 8 seconds, and the
robots to choose from come about 40 seconds later, at 6 MHz. Reading a robot the first time takes a few seconds too,
as MicroPython compiles it; after that it is kept for the next round.

`tools/make-splash.py --preview cover.png` shows how the cover looks in MODE 1's four colours.

## Releases

The version is `VERSION` in `cwcommon.py`, kept by [bump-my-version](https://github.com/callowayproject/bump-my-version)
(`.bumpversion.toml`): YYYY.N, the year and the release within it. To release:

    uvx bump-my-version bump n          # 2026.1 -> 2026.2, committed and tagged v2026.2
    git push --follow-tags

The tag makes `.github/workflows/build.yml` build everything, make the discs, install from them in emulation, and
publish them as the tag's release. To make the discs here:

    uv run --project ~/Code/panos-micropython python tools/make-dist.py     # into dist/
    uv run --project ~/Code/panos-micropython python tools/check-dist.py    # install from them, and play

`tools/make-dist.py` says what each disc holds. DFS has no directories, short names and few types, so on the DFS
floppies every file is `-dat` under a short name, and each disc's `install-cmd` copies its files into the game's
directory under their own names, joining the parts of micropy, which no DFS side holds whole.

## Tests

The host code, in a 6502 simulator: drawing, moving and turning the tanks, the bullets, the clock and the scores,
and every sound, byte by byte as written to the sound chip:

    uv run --with py65 python tests/tanks_sim.py

A battle in emulation, with pictures at 300 and 600 emulated seconds:

    VARIANT=classwar uv run --project ~/Code/panos-micropython python tools/panos-battle.py \
        --at 300 --at 600 --options "+a citadel" robots/tracker.py robots/sniper.py

## How it works

- **Turns.** The game moves in ticks. At each, one robot thinks, and then the engine moves every robot by its
  standing orders and every bullet.
- **Choosing the next turn.** On Panos, the next turn goes to the robot that has spent least time thinking so far
  (only its own `think` is timed). Elsewhere, with no clock, turns go round in an order shuffled by the seed, so the
  host's battles are the same every time.
- **Showing it.** On the screen, each tick ends with the engine sending the host where each tank and bullet is. The
  host glides them there over the next few fields, so the display runs at 25 frames a second however slowly the
  32016 thinks.
- **Timing.** `+T` reports where the time went: thinking, moving and showing, the slowest ticks, and each robot's
  turns and thinking time.
