# Writing a robot

A robot is a Python class, a subclass of `Robot`, in a file of its own. It is a tank: a hull that drives and turns,
and on it a turret, with the gun and the radar, that turns by itself. The game gives it a turn to think, and between
turns carries out the orders it left: how fast to drive, how fast to turn the hull, and how fast to turn the turret.
Write it in the Panos editor, then name its file to the game:

    micropy classwar-py tracker-py mine-py

Or start from a template, on a computer with Python: `python3 tools/new-robot.py mine` writes `robots/mine.py`, a
class `Mine` that already drives, sweeps, fires and dodges the Ministry, with what a robot knows and its orders
listed in its comments (`--bare` for one whose `think` does nothing). A name is at most 10 lower case letters and
digits, as Panos keeps it. Keep its lines to 78 characters, the Panos editor's width: the template's are, and
`tools/make-disc.py` won't put a wider robot on the disc.

A file can be named more than once, for more robots of its class. Up to 6 robots fight; the last left wins. They
are told apart by colour, red, yellow and cyan, and the fourth to sixth by a second design of tank.

```python
class Tracker(Robot):
    def think(self):
        if self.seen:
            distance, bearing = self.seen[0]
            self.turret_turning = bearing
            if -4 <= bearing <= 4:
                self.fire()
        else:
            self.turret_turning = 12
```

`Robot` is there without an import. The file is run once, when the game starts; `__init__(self)`, if the class has
one, is called with no arguments.

A robot remembers. It is made afresh for each round, and what it keeps on `self` stays there from one turn to the
next until the round ends: where it last saw a robot, say, and when, and so how fast that robot is going
(`robots/hawk.py` does this to lead its shots). What it keeps on its class, as `Hawk.seen_before`, stays from round to
round of a league or tournament, but every robot of the class shares it.

`math` can be imported, for trigonometry and square roots, but sparingly: on the 32016 every sum with fractions is
done in software, slowly, and while one robot thinks everyone waits. Whole numbers are fast. `robots/hawk.py` uses
`math` once, as it starts, to make tables of sines and angles, and then whole numbers only.

## Turns

The game moves in ticks. At each tick one robot thinks, and then everything moves: every robot by its orders, and
every bullet. Robots don't act while they think; they only leave orders, which stand until changed.

Turns are shared by time. The next turn goes to the robot that has so far spent least time thinking, so if all think
as quickly, they take turns, and with 6 robots each thinks every 6 ticks; but a robot that takes twice as long as the
others over its sums gets half as many turns, and its orders stand for twice as many ticks. Clever is good; quick is
good too. `self.tick` tells a robot how long it has been since its last turn. (On a computer other than the BBC,
which has no clock for it, every robot simply takes its turn in an order shuffled for each round.)

## What a robot knows

Before each turn the game sets these on the robot. Changing them changes nothing but the robot's own copy.

| Attribute | |
|---|---|
| `x`, `y` | where its middle is, in pixels: from 0 at the left and the top to 255 |
| `heading` | the way its hull faces, in 256ths of a turn: 0 east, 64 north, 128 west, 192 south |
| `turret` | the way its turret, and so its gun and radar, faces, the same way |
| `health` | 100 to begin with; a hit takes 10, and at 0 the robot is out |
| `gun` | ticks until the gun can fire again: 0 when it can |
| `seen` | the robots in its radar, nearest first, each `(distance, bearing)`: distance in pixels, bearing in 256ths of a turn from its turret, positive to the left |
| `ahead` | how far, in pixels, its hull could drive straight ahead before a wall, up to 160 |
| `bumped` | whether it ran into a wall or a robot since its last turn |
| `hurt` | whether a bullet hit it since its last turn |
| `tick` | the tick it is |
| `warning` | the Ministry of Engagement's warning, or `None`: `(x, y, radius, ticks)`, its crosshairs about to fire within `radius` pixels of `(x, y)`, in `ticks` ticks (0 once they are firing) |

The radar sees 16 256ths of a turn either side of the turret, 45 degrees in all, up to 240 pixels, and not through
walls. `self.wall(x, y)` says whether there is a wall at a pixel of the arena. Walls are whole cells of 8 pixels, a
32 by 32 grid, with the edge all wall.

## Orders

| | |
|---|---|
| `self.speed = n` | pixels a tick, from -1 (backwards) to 3 |
| `self.turning = n` | the hull's turn, in 256ths of a turn a tick, from -8 (clockwise) to 8 (anticlockwise) |
| `self.turret_turning = n` | the turret's turn on the hull, from -16 to 16; the turret turns with the hull as well |
| `self.fire()` | a bullet, now, the way the turret faces, if `gun` is 0; then the gun takes 8 ticks to load |

Orders out of range are brought into it. A bullet flies 4 pixels a tick until it hits a wall or a robot.

`self.threatened()` says whether the robot is within the warning's radius, where a shot may reach it, and
`self.escape()` gives orders to drive on out, straight ahead and turning at walls; a robot can do better, of course.

## Scores, and the Ministry of Engagement

A round is won on points: 10 for each hit landed, 50 for each robot destroyed by its shells, 25 for surviving and 50
more for being the last one left. A robot that stays within 24 pixels of one place for 300 ticks without landing a
hit is warned (every robot sees `warning`): the Ministry's crosshairs hover over the zone, a circle of 24 pixels
round where it has kept to, for 60 ticks; then they fire, 4 times, 6 ticks apart, first at the middle of the zone and
then anywhere within 16 pixels of it, each shot taking 20 health from every robot within 16 pixels of where it
lands. The shots score for no one. A robot hit by them is warned sooner the next time: after 200 ticks, then 120.
Landing a hit, or driving more than 24 pixels, starts the count again. The Ministry deals with one robot at a time.

## The time up

When the time is up, robots think no more: each stops where it is, and can't fire. The bullets already flying fly
on, and their hits count; the round ends once they have all landed.

## When a robot goes wrong

If `think` raises an exception, the robot stops where it is and thinks no more; the game goes on, and says why at
the end. A robot that never finishes thinking stops the game: for now, ESCAPE.
