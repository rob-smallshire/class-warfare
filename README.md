# Class Warfare

Robots written as Python classes fight it out in an arena, on a BBC Micro with a 32016 second processor running
Acorn Panos. You write the robots; the game pits them against each other, one round at a time or in leagues and
tournaments that run unattended for as long as the machine does.

![Six robots fighting in the Eastern Bloc](docs/images/round.png)

A robot is a class with a `think` method. This one turns its turret to the nearest robot it can see, and fires when
it's on target:

```python
class Tracker(Robot):
    def think(self):
        if self.targets:
            distance, bearing = self.targets[0]
            self.turret_turn_rate = bearing
            if -4 <= bearing <= 4:
                self.fire()
        else:
            self.turret_turn_rate = 12
```

## Installation

You need:

- a BBC Micro with shadow screen memory: a B+, a Master 128, or a Model B with the Integra-B board;
- a 32016 second processor, running Panos 1.4, and a SCSI hard disc or an Econet file server; or
- an emulator, such as [Beebium](https://github.com/rob-smallshire/beebium), set up as one of those machines.

On the Master and the Integra-B the game needs a sideways RAM bank free for its drawing; both have four. With a
Music 5000 and another sideways RAM bank free (a B+ 128K has them), each arena has its own music. Without them the
game is the same, with its sound effects. The game first ran on real hardware on 1 January 2027: a Master 128 with a
10 MHz 32016 and 1 MB, from an Econet file server. The other machines have been tried only in emulation.

The [releases](https://github.com/rob-smallshire/class-warfare/releases) have the game on floppies, to install on a
hard disc, and as a zip for an Econet file server. Each file's name has the version, such as `2026_1`:

| File | For |
|---|---|
| `classwar-VERSION-1.ssd`, `-2.ssd`, `-3.ssd` | the game, on DFS floppies, for a 32016 at 6 MHz |
| `classwar-VERSION-music.ssd` | the arenas' music, for a Music 5000: optional |
| `classwar-VERSION-extras.ssd` | six extra arenas, with their music ([the gallery](docs/gallery.md)): optional |
| `classwar-VERSION-source.ssd` | the game's source, in the directory `source`: optional |
| `classwar-VERSION.adl` | the game and its music, on an ADFS floppy, for a 32016 at 8 or 10 MHz |
| `classwar-VERSION-extras.adl` | the extra arenas, the same way |
| `classwar-VERSION-source.adl` | the source, the same way |
| `classwar-VERSION.zip` | everything, the extras too, in a directory `ClassWar`, to unpack on a file server with SparkFS or SparkPlug: nothing to install |
| `classwar-VERSION.beebium-preset` | a whole machine for Beebium, a B+, with the game installed: nothing to install |
| `classwar-VERSION-master.beebium-preset` | the same, as a Master 128 |
| `classwar-VERSION-integra-b.beebium-preset` | the same, as a Model B with the Integra-B |

From the DFS floppies, put disc 1 in drive 0 and, at the Panos prompt:

    dfs::0.install

which makes `adfs::0.$.ClassWar` (or another directory, with `-dir NAME`) and copies the disc's part there. Then put
in each next disc and type the line the one before it gives; then the music's, the extras' and the source's, if you want them, with
`dfs::0.install` again. From the ADFS floppy, which Panos calls `adfs::4`:

    adfs::4.$.ClassWar.install

Each disc's `readme-txt` says the same: `copy dfs::0.readme-txt` shows it. The game gives its version on the choosing
screen, and for `micropy classwar-mpy +V`.

The Beebium preset is a 128K B+ with the Large 32016 Second Processor (10 MHz, 4 MB) and a Music 5000, and a hard
disc with Panos and the game. The Panos is Daniel's [Panos 1.4f1](https://github.com/drdpj/panos-modula2-fixed),
Acorn's with 86 of its faults fixed. It starts Panos by itself, in the game's directory, so all there is to type is
`classwar`. Import it into Beebium with its File > Import Presets... menu.

The Master 128's and the Integra-B's presets are the same machine and disc otherwise. The Master keeps its start-up
settings in its CMOS memory, which a preset can't set: type `*CONFIGURE HARD` and press SHIFT+BREAK to start Panos.
A machine saved in Beebium keeps the setting, and then SHIFT+BREAK is enough. On the Integra-B, press SHIFT+BREAK to
start Panos.

To make a hard disc image of your own, with Panos and the game as you build it, see `tools/make-disc.py`
([docs/development.md](docs/development.md)).

## Finding your way

Panos writes directories with dots and a file's type after a hyphen, so `robots.tracker-py` is the file `tracker` of
type `py` in the directory `robots`. In the game's directory:

| | |
|---|---|
| `classwar-cmd` | the command file that starts the game: `classwar` runs it |
| `classwar-mpy` | the game, compiled; the rest of it is compiled into `micropy-rif` |
| `micropy-rif` | MicroPython, with the game's engine, sprites and most of its Python built in |
| `robots.NAME-py` | the robots, one class to a file: spinner, tracker, crawler, sniper and hawk |
| `arenas.NAME-arn` | the arenas, as text: walls, starts, colours; with `-art`, its picture, and `-mus`, its music |

## Editing a robot

The Panos editor edits a robot:

    edit robots.tracker-py

| Key | |
|---|---|
| cursor keys | move; with SHIFT, a screen at a time; with CTRL, to the start or end of a line or of the file |
| DELETE, COPY | delete to the left, to the right |
| F5 | save: type the file's name, `robots.tracker-py`, and RETURN |
| SHIFT-F3 | quit: then `y` and RETURN |
| F3 | a Panos command, without leaving |
| SHIFT-ESCAPE | help, and the function keys' actions under its Keys heading |

The first time you save, type the name: COPY fills in the last name loaded or saved, but has none for a file named
on the command line. Saving writes over a file of that name without asking, and quitting doesn't save. Keep lines to 78 characters: the editor's
width.

### Robots on a floppy

On DFS, Panos keeps a file's type as a one-letter directory, from a table that `!Panos` sets up, and `-py` isn't
in it: without a letter, Panos refuses to save `robot-py` to a floppy ("Bad name"). The game gives `-py` the letter
`k`, one that Acorn leaves to users. The preset's `!Panos` sets it at start-up, and `classwar` sets it too, for
your own Panos disc. On a Panos started some other way, set it yourself first:

    set var file$dfs:-py "k.-"

Then a robot saves and copies to and from drive 0 by its Panos name: F5 and `dfs::0.mine-py` in the editor, or

    copy robots.mine-py -to dfs::0.mine-py
    copy dfs::0.mine-py -to robots.mine-py

On the floppy it is `k.mine`. A floppy name is at most 7 characters, so name the robot to fit.

## Making a new robot

Copy a robot to a new name, edit it, and change its class's name, which is the name the game shows:

    copy robots.spinner-py -to robots.mine-py
    edit robots.mine-py

A robot's name in the file's name is at most 10 lower case letters and digits, beginning with a letter. The game
finds every robot in `robots`, so it's there to choose the next time the game starts.

On another computer, `python3 tools/new-robot.py mine` writes `robots/mine.py` from a template that already drives,
fires and gets out of the Ministry's way, and `tools/make-disc.py` puts it on the disc.

## Checking a robot

Before fighting with it, check it:

    check robots.mine-py

This runs the file, makes its robot, and gives it turns in made-up situations, as in a round: nothing in sight, a
robot ahead, being hit, the Ministry's warning. It says what goes wrong and at which line, or that the robot is ready
and how long it thinks a turn. It doesn't load the arenas, so it is far quicker than starting the game. `check` alone
checks every robot in `robots`, and `check` can be given several. It also warns of lines wider than the editor's 78 characters.

A robot that goes wrong in a round stops where it is, and the results say why, with the line.

## Starting the game

    set dir adfs::0.$.ClassWar
    classwar

The cover shows while MicroPython starts. The robots to choose from come up about 40 seconds later.

## Playing a round

On the choosing screen:

| Key | |
|---|---|
| UP, DOWN | move between the robots |
| SPACE | take a robot, or leave it out |
| LEFT, RIGHT | choose the arena |
| RETURN | fight a round with the robots taken (up to six) |
| L, T | set up a league or a tournament |
| Q | sound, and music, off and on |
| ESCAPE | back to Panos |

In the round, the panel shows each robot's name and health, the arena's name and the time left. The round ends when
one robot is left, or when the time is up. Then a buzzer sounds, every robot stops where it is and can't fire, and
once the bullets already flying have landed the round winds down.

Points:

- 10 for each hit landed;
- 50 for each robot destroyed;
- 25 for surviving;
- 50 more for being the last one left.

Surviving always beats being destroyed: when those aren't enough to put every survivor above every robot destroyed,
surviving scores just enough more that round, and the results say so.

Watch out for the Ministry of Engagement. A robot that keeps to one place, landing no hits, hears the alarm, and then
the Ministry's crosshairs fire on it. ESCAPE stops a round. The results stay up until a key, which goes back to
choosing.

## A tournament

Take any number of robots on the choosing screen, more than six if you have them, and press T. On the setup screen
UP and DOWN choose a setting, LEFT and RIGHT change it, and RETURN starts:

- **Robots/heat**: how many robots fight in each heat (2 by default);
- **Arenas**: all in turn, or just one;
- **Time a round**: from 1 to 3 minutes;
- **Then**: start a new tournament when this one ends, or stop.

The robots are drawn into heats, as even as the numbers allow. Each heat's winner goes through to the next stage,
drawn again, to the semi-finals and the final. When the numbers leave a robot over, it goes through without playing
(a bye: "through unopposed" on the screen), and byes go to robots that haven't had one. A heat with no one ahead on
points goes to the robot first in the results: alive, then on health.

## A league

Take the robots and press L. The settings are as a tournament's, with **Robots/round** (six by default, or as many
as there are) and **Games each**, the rounds each robot plays.

Each round takes the robots that have played least, and of those, the ones that have met least, so that all play
the same number of games, or one more, and meet as evenly as they can. A robot scores a league point for each robot
it finishes a round above, on the round's points. The table ranks robots by league points, then wins, then the
rounds' points in all, and shows games played (P), wins (W) and kills (K).

Leagues and tournaments run by themselves, so left alone the game is a demo. Between rounds it shows the table or the
tournament's stage, how far it has got (Round 3 of 12; Heat 5 of 8), and the next round's arena and robots, counting
down 15 seconds. Each round's results show for 10 seconds. At the end come the final table or the winner, and the
titles each robot has won so far, for 30 seconds. The arenas come in turn, from the one chosen, carrying on from season to season, unless the setup keeps to one.
SPACE skips a wait, and ESCAPE stops, back to choosing (or to Panos, if the game started from the command line).

## The command line

The game can also start from the command line, skipping the choosing screen:

    micropy classwar-mpy [options] [robots, or a directory of them]

Panos takes words beginning with `-` as options of its own, so the game's options begin with `+`.

| Option | |
|---|---|
| `+a NAME` | the arena, by its file's name: `bloc`, `garden`, `works`, `moon`, `gauntlet`, `citadel`, `panopticon`, `members`, or an extra's ([the gallery](docs/gallery.md) has them all). For a league or tournament, only that arena |
| `+m M:SS` | the time a round has, 3:00 by default; `+m 2` is 2 minutes |
| `+t N` | the most ticks a round has, 3000 by default |
| `+s N` | the random seed: where the robots start, and the order of turns |
| `+n` | no Ministry of Engagement |
| `+L` | a league, of every robot named, or every robot in the directory |
| `+K` | a tournament, the same way |
| `+r N` | robots a round, for a league, or a heat, for a tournament |
| `+R N` | a league's rounds, by default enough for each robot to play as many games as there are arenas |
| `+b` | once: one round, or one league or tournament, and then back to Panos |
| `+T` | timings, at the end of a round: where the time went, and each robot's turns and thinking time |
| `+V` | the version, and nothing else |
| `+c` | check the robots, without playing: what `check` does ([Checking a robot](#checking-a-robot)) |

Some examples:

    micropy classwar-mpy mine                         choose from the robots in the directory mine
    micropy classwar-mpy robots.hawk-py robots.mine-py
                                                      these two, no choosing; one will do, to try it
    micropy classwar-mpy +a bloc +m 2:30 robots.hawk-py robots.mine-py
                                                      in Eastern Bloc, for 2 minutes 30 seconds
    micropy classwar-mpy +L                           a league of every robot, again and again
    micropy classwar-mpy +K +r 3 mine                 a tournament of the robots in mine, three to a heat
    micropy classwar-mpy +L +R 20 +a moon             a league of 20 rounds, all on the Lunar Plain

A robot named more than once fights as more than one robot. With the source installed, `source.classwar-py`
instead of `classwar-mpy` runs the game from its source, which takes some minutes longer to start.

## Writing robots

At each of its turns the game sets what a robot knows on it and calls `think`. The robot gives orders, which stand,
tick after tick, until it changes them.

| It knows | |
|---|---|
| `self.x`, `self.y` | where it is, in pixels: 0 to 255 from the left and from the top |
| `self.heading` | the way its hull faces on the arena, in 256ths of a turn: 0 east, 64 north |
| `self.turret` | the way its turret faces, from the hull: -128 to 127, positive to the left |
| `self.targets` | the robots in its radar, nearest first, each `(distance, bearing)`, bearing from the turret, positive to the left |
| `self.health`, `self.gun` | its health, from 100, and ticks until its gun can fire again |
| `self.ahead` | how far it can drive before a wall or a barrier |
| `self.bumped`, `self.hit` | where it ran into something, or was hit from, since its last turn, from the hull; or `None` |
| `self.tick`, `self.warning`, `self.threatened` | the tick it is; the Ministry's warning, or `None`; whether its bombs may land here |

| Its orders | |
|---|---|
| `self.speed = n` | pixels a tick, -1 to 3 |
| `self.turn_rate = n` | the hull's turn a tick, -8 to 8, positive to the left |
| `self.turret_turn_rate = n` | the turret's turn on the hull, -16 to 16 |
| `self.fire()` | a bullet the way the turret faces, when the gun is loaded |

Every robot's file is given `sin`, `cos`, `atan2` and `angle`, which work in whole numbers and 256ths of a turn,
and `randrange` and `randint`, as Python's `random` module has them.
[docs/robots.md](docs/robots.md#directions) has diagrams of the arena and of which way each direction is measured from.

A robot can remember: it keeps whatever it puts on `self` from turn to turn. On Panos, turns are shared by thinking
time, so a robot that thinks twice as long gets half as many turns.

- [docs/tutorial.md](docs/tutorial.md) builds a robot in six steps, from a turret that spins to one that leads its
  shots.
- [docs/robots.md](docs/robots.md) is the full reference: units and geometry, the radar, bullets, scoring, the
  Ministry, how turns are shared, and how to keep a robot quick.
- [robots/hawk.py](robots/hawk.py) is the strongest robot here: it leads its shots, circles its target and keeps out
  of the Ministry's way.

## More

- [docs/gallery.md](docs/gallery.md): a gallery of the arenas, the standard eight and the six extras.
- [docs/arenas.md](docs/arenas.md): the arenas, how to make one, and their music.
- [docs/development.md](docs/development.md): how the game is built, tested and put on a disc.
- [docs/sprites.md](docs/sprites.md): how the BBC Micro draws the tanks.

## Credits

ZX Eurostile Wider font by DamienG, https://damieng.com/zx-origins
