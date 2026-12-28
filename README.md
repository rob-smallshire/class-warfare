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

## Leagues and tournaments

Choosing, take any number of robots, more than the six a round holds if you have them, and press L for a league or
T for a tournament. Each has a setup screen (UP and DOWN choose a setting, LEFT and RIGHT change it, RETURN starts):
the robots a round, or a heat; for a league, the games each robot plays; the arenas, all in turn or one; the time a
round has; and whether to start again when it ends. Then the game plays the rounds by itself, one after another,
so that, left alone, it is a demo that runs as long as the machine does:

- the table, or the tournament's stage, headed with the season or the tournament's number and how far it has got
  (Round 3 of 12; Heat 5 of 8), and the next round's arena and robots, for 15 seconds, counting down;
- the round;
- its results, for 10 seconds, counting down;
- and at the end, the final table or the winner, and the titles each robot has won so far, for 30 seconds, before
  the next season or tournament.

The arenas come in turn, in their order on the choosing screen, from the one chosen there, carrying on from season
to season; or the setup can keep to one. SPACE skips a wait;
ESCAPE stops it, back to choosing (or to Panos, if it was started from the command line).

- **A league**: each round takes those that have played least, and of those, those that have met least, so that all
  play the same number of games, or one more, and meet as evenly as they can. A robot scores a league point for each
  robot it finishes a round above, on the round's points; the table ranks them by those, then wins, then the rounds'
  points in all. It also shows games played (P), wins (W) and kills (K).
- **A tournament**: a knockout. The robots are drawn into heats, two each by default, as even as the numbers allow;
  each heat's winner goes through and is drawn again for the next stage, to the semi-finals and the final. If the
  numbers leave one alone, it goes through without playing, a bye, given to one that hasn't had one. A heat with no
  one ahead on points goes to the robot first by the results: alive, then on health.

From the command line, with every robot named or in the directory:

    micropy classwar-mpy +L                               a league of every robot in robots, again and again
    micropy classwar-mpy +K +r 3 mine                     a tournament of every robot in mine, in heats of three
    micropy classwar-mpy +L +R 20 +a moon ...             a league of 20 rounds, all on the Lunar Plain

`+r` sets the robots a round (a league's default is six, or as many as there are; a tournament's, two) and `+R` a
league's rounds (by default, enough for each robot to play as many games as there are arenas). Every arena is used in turn, unless
`+a` names one. `+b` stops after one season or tournament. Without the screen, as in MicroPython on the host, one is
played and each round's result and the final table printed.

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
| `robots/` | five robots to fight: spinner, tracker, crawler, sniper, and hawk, which leads its shots and is the one to beat |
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
the screen, the survivor alone, though the score is settled. When the time is up, a buzzer sounds and every robot
stops where it is, its gun silent and the Ministry's alarm with it; the bullets already flying fly on, and may still
hit and score. Once the last has landed, the round winds down, to a falling chord, and ends. A robot that only hides
can't win.

Nor can it hide for long. The Ministry of Engagement watches for a robot that keeps to one place, landing no hits:
after about 300 ticks it sounds the alarm, pips coming faster and higher until it fires, names the robot in the panel, and hovers crosshairs over the
zone the robot kept to; 60 ticks later the crosshairs fire on it, four times, each shot flashing first. A robot that
drives out of the zone escapes; one that stays is hit, and the Ministry comes for it sooner next time. Robots are
told of the warning ([docs/robots.md](docs/robots.md)). `+n` leaves the Ministry out.
On Panos, turns are shared by time: the next goes to the robot that has so far spent least time thinking, so a robot
that thinks twice as long as the rest thinks half as often. A clever robot can afford sums that take a while; it
just has fewer turns to use them in.

The random seed (`+s`) decides where each robot starts and the order of turns, among robots that have thought for as
long as one another. On the host, which has no clock, every robot has a turn in that order, so the same robots, arena
and seed always give the same battle there; on Panos, where turns go by time, battles differ a little each time.
