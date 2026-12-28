# Writing a robot

A robot is a Python class, a subclass of `Robot`, in a file of its own. The game gives it a turn to think, and
between turns carries out the orders it left: how fast to drive and how fast to turn. Write it in the Panos editor,
then name its file to the game:

    micropy classwar-py tracker-py mine-py

A file can be named more than once, for more robots of its class. Up to 8 robots fight; the last left wins.

```python
class Tracker(Robot):
    def think(self):
        if self.seen:
            distance, bearing = self.seen[0]
            self.turning = bearing
            self.speed = 2 if distance > 40 else 0
            if -4 <= bearing <= 4:
                self.fire()
        else:
            self.turning = 8
            self.speed = 1
```

`Robot` is there without an import. The file is run once, when the game starts; `__init__(self)`, if the class has
one, is called with no arguments.

## Turns

The game moves in ticks. At each tick one robot thinks, and then everything moves: every robot by its orders, and
every bullet. The robots think in turn, in an order shuffled again each round, so that with 8 robots each thinks every
8 ticks. Robots don't act while they think; they only leave orders, which stand until changed.

## What a robot knows

Before each turn the game sets these on the robot. Changing them changes nothing but the robot's own copy.

| Attribute | |
|---|---|
| `x`, `y` | where its middle is, in pixels: x from 0 at the left to 319, y from 0 at the top to 223 |
| `heading` | the way it faces, in 256ths of a turn: 0 east, 64 north, 128 west, 192 south |
| `health` | 100 to begin with; a hit takes 10, and at 0 the robot is out |
| `gun` | ticks until the gun can fire again: 0 when it can |
| `seen` | the robots in its radar, nearest first, each `(distance, bearing)`: distance in pixels, bearing in 256ths of a turn from its heading, positive to the left |
| `ahead` | how far, in pixels, it could drive straight ahead before a wall, up to 160 |
| `bumped` | whether it ran into a wall or a robot since its last turn |
| `hurt` | whether a bullet hit it since its last turn |
| `tick` | the tick it is |

The radar sees 16 256ths of a turn either side of the heading, 45 degrees in all, up to 240 pixels, and not through
walls. `self.wall(x, y)` says whether there is a wall at a pixel of the arena.

## Orders

| | |
|---|---|
| `self.speed = n` | pixels a tick, from -1 (backwards) to 3 |
| `self.turning = n` | 256ths of a turn a tick, from -8 (clockwise) to 8 (anticlockwise) |
| `self.fire()` | a bullet, now, the way it faces, if `gun` is 0; then the gun takes 8 ticks to load |

Orders out of range are brought into it. A bullet flies 4 pixels a tick until it hits a wall or a robot.

## When a robot goes wrong

If `think` raises an exception, the robot stops where it is and thinks no more; the game goes on, and says why at
the end. A robot that never finishes thinking stops the game: for now, ESCAPE.
