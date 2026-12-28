# Class Warfare

Robots written as Python classes fight in an arena. The game runs on the BBC Micro's 32016 second processor, in
[MicroPython for Acorn Panos](https://github.com/rob-smallshire/panos-micropython); the BBC Micro itself, a B+,
draws the battle at 25 frames a second with the game's own sprite code, moving each robot smoothly between the
places the game sends it a few times a second, and makes the sounds itself, writing the sound chip: the shots, hits
and explosions the game tells it of, and the engines of the three tanks that moved last, rumbling. The sprite code reaches the host through
[panos-beeb-host](https://github.com/rob-smallshire/panos-beeb-host).

Write a robot in the Panos editor ([docs/robots.md](docs/robots.md) says how), put it in the game's `robots`
directory, and in the game's directory type:

    classwar

The cover shows while the game starts. Then choose the robots, with UP, DOWN and SPACE, and the arena, with LEFT and
RIGHT, and press RETURN to fight. ESCAPE stops a round; the results stay in the arena until a key, which goes back to choosing, as before.
ESCAPE there goes back to Panos, to edit a robot. Q turns the sound, and an arena's music, off and on. Other ways to start, and `+n`, no
Ministry of Engagement (see the rules):

    micropy classwar-mpy mine                              choose from the directory mine
    micropy classwar-mpy robots.tracker-py mine-py         these robots, with no choosing: one will do, to try it
    micropy classwar-mpy +a bloc +m 2:30 ...               in Eastern Bloc (arenas.bloc-arn), rounds of at most
                                                           2 minutes 30 seconds

Nothing here has run on real hardware: only in emulation, in [Beebium](https://github.com/rob-smallshire/beebium).

## What's here

| | |
|---|---|
| `classwar.py` | the game: the robots' turns, choosing, the screen's furniture |
| `arenas/` | the arenas: each a text file of its walls, starts and colours, and its picture (see below) |
| `art/arenas/`, `tools/make-arena.py` | the arenas' pictures, painted by the tool, and the tool, which paints them and makes them into the game's |
| `cmodules/cwengine` | its engine, a MicroPython C module: the robots' bodies, the bullets, the senses, the moves sent to the host |
| `cmodules/sprites` | the `sprites` module, for MicroPython on Panos |
| `host/sprites.asm`, `include/`, `src/` | the tanks themselves: 6502 code drawing them in the host, and the C library that drives it ([docs/sprites.md](docs/sprites.md)) |
| `tests/` | tests of the tanks: in emulation, and the host code in a 6502 simulator |
| `examples/sprites_demo.py` | six tanks circling, with no game: the sprites alone |
| `robots/` | four robots to fight: spinner, tracker, crawler, sniper |
| `art/music/`, `tools/make-music.py`, `tools/m5/`, `host/music/` | arenas' music: the scores, the tool that makes each into a sideways RAM bank's image (`arenas/NAME.mus`), its compiler, and the Music 5000 player, adapted from Stratagem's |
| `art/logo.txt`, `tools/make-logo.py` | the logo at the top of the panel, a pixel map, made into the cells the game draws in each arena's colours (`art/logo.dat`) |
| `tools/new-robot.py` | a new robot from a template: `python3 tools/new-robot.py NAME` writes `robots/NAME.py` |
| `tools/tank-shapes.py` | the tanks' designs, painted at every angle as `src/tank_shapes.c` |
| `tools/panos-battle.py` | a battle in emulation, with pictures of the screen |
| `tools/make-disc.py` | a hard disc to play on, in an emulated B+ with a 32016 second processor |
| `classwar.cmd`, `art/splash.png`, `tools/make-splash.py` | the command file that starts the game, and the cover it shows meanwhile, made into a MODE 1 screen |

## Building

The game needs a MicroPython built with its modules, from panos-micropython's `ports/panos`, with panos-beeb-host
beside this repository (or BEEB_HOST_DIRPATH naming it):

    make VARIANT=float USER_C_MODULES=~/Code/class-warfare/cmodules BUILD=build-panos-classwar

and, to try battles without the screen, the same for the host:

    make TARGET=host VARIANT=float USER_C_MODULES=~/Code/class-warfare/cmodules BUILD=build-host-classwar
    build-host-classwar/micropython ~/Code/class-warfare/classwar.py robots/tracker.py robots/sniper.py

Then a battle in emulation, with pictures at 300 and 600 emulated seconds:

    VARIANT=classwar uv run --project ~/Code/panos-micropython python tools/panos-battle.py \
        --at 300 --at 600 --options "+a citadel" robots/tracker.py robots/sniper.py

To play in an emulator, make a SCSI hard disc, build/disc/classwar.dat and classwar.dsc, with Panos and the game
in a directory ClassWar:

    uv run --project ~/Code/panos-micropython python tools/make-disc.py

Attach it to a B+ with a 32016 second processor and, at Panos's prompt:

    set dir adfs::0.$.ClassWar
    classwar

classwar-cmd shows the cover (`star load`s it into the BBC Micro's screen memory) within about 8 seconds, and the
robots to choose from come about 40 seconds later, at 6 MHz. It runs classwar-mpy, the game compiled to bytecode;
classwar-py, the same game from its source, takes more than a minute longer to start, compiling it. Reading a robot
the first time takes a few seconds too, as MicroPython compiles it; after that it is kept for the next round.

`tools/make-splash.py --preview cover.png` shows how the cover looks in MODE 1's four colours.

## Arenas

An arena is a text file in `arenas`, which can be edited in the Panos editor: notes; `name` and the words shown under
the scores; `palette` and its four colours (VDU 19's 0 to 7, the floor's first: the tanks take the other three); and
32 rows of 32 cells, each 8 pixels square, `#` a wall, `.` open, and `1` to `6` where the robots start. A round uses
the first starts, as many as it has robots, and gives them out at random. Some arenas are fair, their starts in pairs
a half turn apart (`1` and `2`, `3` and `4`, `5` and `6`); the newer four are not, their first starts the privileged
ones, inside the walls or already processed, and the luck of the draw decides who is born there. The cells round the
edge are walls.

The eight: Eastern Bloc, Walled Garden, The Works, Lunar Plain; The Gauntlet, a queue snaking down to the processing
hall; The Citadel, the Ministry's headquarters by night, walls within walls; Panopticon, a watchtower over a yard and
the wings off it; and Members Only, a golf club, the members in their grounds and everyone else on the course.

Its picture, NAME.art beside it, is what the screen shows: any picture at all, painted or drawn, as long as its
walls are about where the cells are. A tank stops at a wall cell, wherever the picture puts its edge, so a tree's
crown can spill over or fall short of its cells. Without a picture the walls are drawn as outlines. The host puts the
picture into the screen before the round, and the tanks are drawn over it and keep it.

    uv run --with pillow python tools/make-arena.py draw arenas/garden.arn garden     paint art/arenas/garden.png
    uv run --with pillow python tools/make-arena.py convert arenas/garden.arn \
        --preview build/garden-check.png                                            make arenas/garden.art from it

`draw` paints a picture from the walls in a theme (bloc, garden, moon, works, gauntlet, citadel, panopticon or
members). `convert` turns any picture, at any size,
drawn square as the screen shows it, into the arena's colours; its preview outlines the wall cells and marks the
starts. A 256 by 256 picture is about 9 KB, coded by runs; it takes the game a few seconds to put on the screen, at 6 MHz.

An arena may have music too, NAME.mus beside it, for a Music 5000. It plays through the round if the host has a
sideways RAM bank free (a B+ 128K, say); without one, or without the board, the arena is as it was. Every arena has
its own, each original and played on the board's 16 channels at most, to the arena's theme:

| Arena | Its music |
|---|---|
| Eastern Bloc | a May Day parade march in D minor: trumpets and horns, the tuba, the snare, a choir and a piccolo |
| Walled Garden | a light orchestra's swing: piano, glockenspiel, strings, brass and a whistler, quite unsuited to combat |
| The Works | the machines: a pumping bass, anvil, press and steam, a cold riff, a conveyor belt and the factory whistle |
| Lunar Plain | the space age as 1960s films heard it: a theremin over vibraphone, a satellite beeping, the static |
| The Gauntlet | the queue's muzak: a bland bossa nova, the clock ticking, the chime, a semitone higher each time round |
| The Citadel | the Ministry by night, 12/8: an organ's drone, an ostinato, a heartbeat, the bell, horns and timpani |
| Panopticon | the watchtower, in 5/4: a searchlight sliding, a ticking pulse, a cold motif and the alarm |
| Members Only | the golf club's minuet, for string quartet and harpsichord, a ball struck at the end of each part |

Q turns the music off and on with the rest of the sound. Each score uses art/music/NAME-orchestra.m5 for its
instruments, or art/music/orchestra.m5 if it has none:

    uv run python tools/make-music.py garden          art/music/garden.m5, with art/music/orchestra.m5, as arenas/garden.mus

The score's notation is in `tools/m5/score.py`. The music needs beebasm, as the tanks' host code does.

## The rules

The game moves in ticks; at each, one robot thinks, in an order shuffled each round, and then every robot moves by
its standing orders and every bullet flies. A hit costs 10 of a robot's 100 health. The round ends when one robot is
left, or after 3000 ticks (`+t`), or when the clock at the bottom right runs out (3 minutes, or `+m 2:30`); the most
points win: 10 for each hit landed, 50 for each robot destroyed, 25 for surviving and 50 more for being the last one
left. A robot destroyed bursts apart with a roar; when only one is left, the round goes on for a few seconds more on
the screen, the survivor alone, though the score is settled. A robot that only hides can't win.

Nor can it hide for long. The Ministry of Engagement watches for a robot that keeps to one place, landing no hits:
after about 300 ticks it sounds the alarm, pips coming faster and higher until it fires, names the robot in the panel, and hovers crosshairs over the
zone the robot kept to; 60 ticks later the crosshairs fire on it, four times, each shot flashing first. A robot that
drives out of the zone escapes; one that stays is hit, and the Ministry comes for it sooner next time. Robots are
told of the warning ([docs/robots.md](docs/robots.md)). `+n` leaves the Ministry out.
The random seed (`+s`) decides the order of turns and where each robot starts, so the same robots, arena and seed give
the same battle, on Panos and on the host alike, as far as both go: the clock is real time, and the host has none.
