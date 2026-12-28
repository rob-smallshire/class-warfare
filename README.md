# Class Warfare

Robots written as Python classes fight in an arena. The game runs on the BBC Micro's 32016 second processor, in
[MicroPython for Acorn Panos](https://github.com/rob-smallshire/panos-micropython); the BBC Micro itself, a B+,
draws the battle at 25 frames a second with the game's own sprite code, moving each robot smoothly between the
places the game sends it a few times a second. The sprite code reaches the host through
[panos-beeb-host](https://github.com/rob-smallshire/panos-beeb-host).

Write a robot in the Panos editor ([docs/robots.md](docs/robots.md) says how), then:

    micropy classwar-py +a maze tracker-py sniper-py mine-py

Nothing here has run on real hardware: only in emulation, in [Beebium](https://github.com/rob-smallshire/beebium).

## What's here

| | |
|---|---|
| `classwar.py` | the game: the arenas, the robots' turns, the screen's furniture |
| `cmodules/cwengine` | its engine, a MicroPython C module: the robots' bodies, the bullets, the senses, the moves sent to the host |
| `cmodules/sprites` | the `sprites` module, for MicroPython on Panos |
| `host/sprites.asm`, `include/`, `src/` | the tanks themselves: 6502 code drawing them in the host, and the C library that drives it ([docs/sprites.md](docs/sprites.md)) |
| `tests/` | tests of the tanks: in emulation, and the host code in a 6502 simulator |
| `examples/sprites_demo.py` | six tanks circling, with no game: the sprites alone |
| `robots/` | four robots to fight: spinner, tracker, crawler, sniper |
| `tools/tank-shapes.py` | the tanks' designs, painted at every angle as `src/tank_shapes.c` |
| `tools/panos-battle.py` | a battle in emulation, with pictures of the screen |
| `tools/make-disc.py` | a hard disc to play on, in an emulated B+ with a 32016 second processor |

## Building

The game needs a MicroPython built with its modules, from panos-micropython's `ports/panos`, with panos-beeb-host
beside this repository (or BEEB_HOST_DIRPATH naming it):

    make VARIANT=float USER_C_MODULES=~/Code/class-warfare/cmodules BUILD=build-panos-classwar

and, to try battles without the screen, the same for the host:

    make TARGET=host VARIANT=float USER_C_MODULES=~/Code/class-warfare/cmodules BUILD=build-host-classwar
    build-host-classwar/micropython ~/Code/class-warfare/classwar.py robots/tracker.py robots/sniper.py

Then a battle in emulation, with pictures at 300 and 600 emulated seconds:

    VARIANT=classwar uv run --project ~/Code/panos-micropython python tools/panos-battle.py \
        --at 300 --at 600 --options "+a maze" robots/tracker.py robots/sniper.py

To play in an emulator, make a SCSI hard disc, build/disc/classwar.dat and classwar.dsc, with Panos and the game
in a directory ClassWar:

    uv run --project ~/Code/panos-micropython python tools/make-disc.py

Attach it to a B+ with a 32016 second processor and, at Panos's prompt:

    set dir adfs::0.$.ClassWar
    micropy classwar-mpy +a maze robots.tracker-py robots.sniper-py robots.crawler-py robots.spinner-py

classwar-mpy is the game compiled to bytecode, which starts in about 40 seconds at 6 MHz with two robots; classwar-py,
the same game from its source, takes more than a minute longer, compiling it.

## The rules

The game moves in ticks; at each, one robot thinks, in an order shuffled each round, and then every robot moves by
its standing orders and every bullet flies. A hit costs 10 of a robot's 100 health; the last robot left wins, or
after 3000 ticks (`+t`), or when the clock at the bottom right runs out (3 minutes, or `+m 2:30`), the healthiest.
The random seed (`+s`) decides the order of turns and where each robot starts, so the same robots, arena and seed give
the same battle, on Panos and on the host alike, as far as both go: the clock is real time, and the host has none.
