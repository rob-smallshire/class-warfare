# Robot reference

Everything a robot can know and do. For a gentler start, [tutorial.md](tutorial.md) builds a robot step by step.

## A robot

A robot is a Python class, a subclass of `Robot`, in a file of its own. It is a tank: a hull that drives and turns,
and on it a turret, carrying the gun and the radar, that turns by itself. The game gives it turns to think. In a turn
it looks at what it knows and leaves orders: how fast to drive, how fast to turn the hull, how fast to turn the
turret, and whether to fire. Between turns the game carries the orders out.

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

- `Robot` is there without an import, and so are `sin`, `cos`, `atan2` and `angle` ([Directions](#directions)), and
  `randrange` and `randint` ([Random numbers](#random-numbers)).
- The robot is called by its class's name, cut to 9 characters, unless the class sets `name = "..."`.
- `__init__(self)`, if the class has one, is called with no arguments: see [Starting](#starting).
- Other modules can be imported: `math`, for one (but see [Speed](#speed)).

### Starting

A robot that wants to keep things from turn to turn sets them up in `__init__`. It takes no arguments but `self`:
the game makes each robot with `Mine()`.

```python
class Mine(Robot):
    def __init__(self):
        self.last_tick = 0      # kept from turn to turn: the tick of its last turn
        self.home = None        # where it started, set at its first turn
        self.speed = 2          # an order: it stands from the first tick

    def think(self):
        if self.home is None:
            self.home = (self.x, self.y)
        ...
```

- **No `super().__init__()` is needed.** `Robot` has no `__init__` of its own; calling it does no harm.
- **It runs at the start of every round,** as each round makes its robots afresh. What a robot keeps on `self` lasts
  the round. What it keeps on its class (`Mine.seen_before = ...`) lasts from round to round, but every robot of the
  class shares it.
- **It knows nothing yet.** `x`, `y`, `heading`, `turret`, `targets`, `tick` and the rest are set before each turn,
  and not before the first: reading them in `__init__` raises an `AttributeError`. Anything that depends on where
  the robot is, or what it sees, waits for its first `think()`, as `home` does here.
- **Orders given in it stand from the first tick:** `speed`, `turn_rate` and `turret_turn_rate`, as in `think()`.
- **If it raises an exception,** the robot sits the round out where it started, as one whose `think()` raises does,
  and the results say why.

## Files and names

On Panos a robot's file is `robots.NAME-py` in the game's directory: Panos writes directories with dots, and the
`-py` ending is the file's type. NAME is at most 10 characters, lower case letters and digits, beginning with a
letter, as ADFS keeps names. Keep lines to 78 characters, the Panos editor's width. On another computer the same
robot is `robots/NAME.py`.

`python3 tools/new-robot.py NAME` writes `robots/NAME.py` from a template: a robot that already drives, sweeps, fires
and dodges the Ministry, with what it knows and its orders listed in its comments. `--bare` gives one whose `think`
does nothing. `tools/make-disc.py` puts every robot in `robots/` on the disc, and refuses one with longer lines.

## Life

- The file is run once, when the game first needs it; after that its class is kept, for every later round.
- Each round makes a new robot of the class for each place it has: `__init__`, then turns until the round ends.
- A file can fight more than once in a round, as more robots of its class.
- What a robot keeps on `self` stays there from turn to turn until the round ends: where it last saw a robot, say,
  and when.
- What it keeps on its class (`Hawk.seen_before = ...`) stays from round to round of a league or tournament, but
  every robot of the class shares it.

## Ticks and turns

The game moves in ticks. At each tick one robot thinks, and then everything moves: every robot by its standing
orders, and every bullet. A robot doesn't act while it thinks: it only leaves orders, and they stand, tick after
tick, until it changes them.

On Panos, turns are shared by time. The next turn goes to the robot that has so far spent least time thinking. If all
think as quickly as one another, they take turns, and with 6 robots each thinks every 6 ticks. A robot that takes
twice as long over its sums gets half as many turns, and its orders stand twice as long. Among robots that have
thought for as long as one another, the order is shuffled by the round's seed.

Elsewhere (MicroPython on a Mac, say), which has no clock to count thinking by, every robot takes its turn in an order
shuffled again each time round, so the same seed always gives the same battle.

Either way, a robot can't rely on how many ticks there are between its turns. `self.tick` says what tick it is:
keep the tick of each turn, and the difference is how long the last orders stood, and about how long the next will.

## Where things are

![The arena: x across from the left, y down from the top, 0 to 255](images/arena-xy.svg)

| | |
|---|---|
| The arena | 256 by 256 pixels; `x` from 0 at the left, `y` from 0 at the top, increasing downwards |
| Walls | whole cells of 8 by 8 pixels, a grid of 32 by 32; the cells round the edge are all wall |
| Barriers | cells of water or wire, in some arenas: a tank can't drive across one, but bullets fly over it and the radar sees over it |
| A robot | its middle at `(x, y)`; a tank reaches 8 pixels from its middle, and robots' middles keep at least 16 pixels apart across or down |

A robot isn't given the map. It finds the walls as it goes, with `ahead` and `bumped`.

## Directions

Angles are in 256ths of a turn, and positive is anticlockwise, to the left. Each direction a robot is told is
measured from the thing it belongs to: the hull's on the arena, the turret's on the hull, and the radar's from the
turret.

| Direction | Measured from | Range |
|---|---|---|
| `heading` | the arena: 0 east, 64 north, 128 west, 192 south | 0 to 255 |
| `turret` | the hull: 0 is the way the hull faces | -128 to 127 |
| a target's bearing, in `targets` | the turret: 0 is the way the gun points | -16 to 16 |
| `bumped`, `hit` | the hull: where the bump or the shot came from | -128 to 127, or `None` |

![heading: the way the hull faces on the arena, anticlockwise from east](images/headings.svg)

![turret: from the hull, so the gun on the arena is heading + turret](images/turret.svg)

![a target's bearing: from the turret, within 16 either side](images/bearing.svg)

![bumped and hit: where they came from, from the hull](images/bump-hit.svg)

Adding them up gives directions on the arena:

| On the arena | |
|---|---|
| the gun | `heading + turret` |
| a target | `heading + turret + bearing` |
| where a shot came from | `heading + hit` |

`bumped` and `hit` are `None` when nothing happened, and 0 when it happened dead ahead, which is false too: test
`if self.hit is not None:`, not `if self.hit:`.

### Trigonometry

Every robot's file is given four functions that work in the same 256ths of a turn, and in whole numbers:

| Function | |
|---|---|
| `sin(a)`, `cos(a)` | the sine and cosine of `a`, times 256: `cos(0)` is 256, `sin(64)` is 256 |
| `atan2(north, east)` | the direction of a step `north` up the arena and `east` across it, 0 to 255 |
| `angle(a)` | `a` brought into -128 to 127: how far one direction is from another, the short way round, is `angle(a - b)` |

The arena's `y` grows downwards, so north is minus `y`. To go `distance` pixels the way `a` points:

```python
x = self.x + distance * cos(a) // 256
y = self.y - distance * sin(a) // 256       # minus: y grows downwards
```

The way from here to `(x, y)`, and how far the turret has to turn to point there:

```python
way = atan2(self.y - y, x - self.x)
turn = angle(way - self.heading - self.turret)
```

They hide the `math` module's names only in the robot's own file: `import math` still gives `math.sin` and the rest,
in radians and fractions. `from math import sin` replaces the game's `sin` with `math`'s.

## What a robot knows

Before each turn the game sets these on the robot. Changing them changes nothing but the robot's own copy.

| Attribute | |
|---|---|
| `x`, `y` | where its middle is, in pixels |
| `heading` | the way its hull faces on the arena, 0 to 255 |
| `turret` | the way its turret, and so its gun and radar, faces, from the hull: -128 to 127 |
| `health` | 100 to begin with; at 0 the robot is out |
| `gun` | ticks until the gun can fire again: 0 when it can |
| `targets` | a list of the robots in its radar, nearest first, each a tuple `(distance, bearing)`; empty if it sees none: see [The radar](#the-radar) |
| `ahead` | how far, in pixels, its hull could drive straight ahead before a wall or a barrier, up to 160 |
| `bumped` | where it ran into a wall, a barrier or a robot since its last turn, from the hull, -128 to 127; or `None` |
| `hit` | where the last bullet to hit it since its last turn came from, from the hull; or `None`. A Ministry shell counts too: from the middle of where it landed |
| `tick` | the tick it is, from 0 |
| `warning` | the Ministry of Engagement's warning, or `None`: `(x, y, radius, ticks)`, its crosshairs to fire within `radius` pixels of `(x, y)` in `ticks` ticks (0 once they are firing) |
| `threatened` | whether the robot is within the Ministry's warning radius, where its shots may land |

### The radar

The radar is on the turret, and looks the way the gun points: 16 256ths of a turn either side (45 degrees in all), up
to 240 pixels, and not through walls, though over barriers. Before each turn the game sets `self.targets` to what it
sees: a list, with a tuple `(distance, bearing)` for each robot in it.

| | |
|---|---|
| `distance` | pixels from this robot's middle to the other's, a whole number, up to 240 |
| `bearing` | the way to the other's middle from the way the gun points, in 256ths of a turn: -16 to 16, positive to the left, 0 dead ahead of the gun |
| the order | nearest first; two as near as each other in order of bearing, right to left |
| who is in it | every robot that is alive, in range and in sight; never this one, and never a wreck |
| when it sees nothing | an empty list, `[]`, which is false |

![a target's bearing: from the turret, within 16 either side](images/bearing.svg)

With three robots in sight, say, `self.targets` might be `[(62, -3), (140, 11), (140, 14)]`: one 62 pixels away, a
little to the right of the gun, and two further off to the left.

It says where each robot is, not which: a robot can't tell one from another, except by keeping track of where each
was. It is a new list at each turn, so a robot can keep it.

The nearest, if there is one:

```python
if self.targets:
    distance, bearing = self.targets[0]
```

Every one:

```python
for distance, bearing in self.targets:
    ...
```

The one nearest the gun, the quickest to aim at:

```python
distance, bearing = min(self.targets, key=lambda target: abs(target[1]))
```

The turret onto it, firing when it is dead ahead:

```python
self.turret_turn_rate = bearing
if -2 <= bearing <= 2:
    self.fire()
```

Where it is on the arena, in pixels: its way on the arena is the hull's heading, the turret's turn from the hull and
the bearing from the turret, added up ([Directions](#directions)):

```python
way = self.heading + self.turret + bearing
x = self.x + distance * cos(way) // 256
y = self.y - distance * sin(way) // 256     # minus: y grows downwards
```

Kept, with the tick, that is where to look again once it has gone out of sight, and, from two sightings, which way it
is moving. [tutorial.md](tutorial.md#6-lead-the-target) leads a target that way.

## Random numbers

Every robot's file is given `randrange` and `randint`, which work as Python's `random` module's do. (MicroPython's
`random` isn't in the game's MicroPython.)

| Function | |
|---|---|
| `randrange(n)` | a whole number from 0 to `n - 1` |
| `randrange(start, stop[, step])` | one from `range(start, stop, step)` |
| `randint(a, b)` | one from `a` to `b`, both included |

```python
way = randrange(256)                    # a direction, anywhere round
self.turn_rate = randint(-8, 8)         # a turn, either way
if randrange(4) == 0:                   # one turn in 4
    ...
```

Each robot draws from its own generator, seeded from the round's seed and its place in the round. So a battle is the
same again with the same seed (`+s`), and the same robot draws differently in other rounds. What one robot draws
changes nothing for another, even another of the same class.

## Orders

| Order | |
|---|---|
| `self.speed = n` | pixels a tick: from -1 (backwards) to 3 |
| `self.turn_rate = n` | the hull's turn, in 256ths of a turn a tick: from -8 (clockwise) to 8 (anticlockwise) |
| `self.turret_turn_rate = n` | the turret's turn on the hull, from -16 to 16; the turret turns with the hull as well, so its turn on the arena is `turn_rate + turret_turn_rate` |
| `self.fire()` | a bullet, the way the turret faces, if `gun` is 0 |

Orders are whole numbers, brought into range as they are given: after `self.speed = 10`, `self.speed` is 3, and a
fraction is cut towards 0, so `2.9` is 2. A value that can't be a whole number, such as `float("nan")`, raises an
exception, which stops the robot (see [When a robot goes wrong](#when-a-robot-goes-wrong)). All three start at 0, and
orders given in `__init__` stand from the first tick.

They stand until changed: a robot that sets `turret_turn_rate = 8` and then has no turn for 30 ticks has turned its
turret 240 256ths of a turn, nearly all the way round.

`speed`, `turn_rate` and `turret_turn_rate` are properties of `Robot`, so a robot can't use those names for anything
else: a class attribute `speed = 2`, say, would hide the property, and the robot's orders would be lost.

## Guns and bullets

- A bullet leaves from the gun's muzzle, about 8 pixels out from the robot's middle the way the turret faces, and
  flies 4 pixels a tick until it hits a wall or a robot, over any barrier.
- It hits a robot when it comes within 7 pixels of its middle across and within 7 down (a square 14 pixels a side),
  and takes 10 health. A robot's own bullets don't hit it.
- After firing, the gun takes 8 ticks to load: `gun` counts them down.
- There are 24 bullets in all, among every robot: when all are flying, `fire()` fires nothing.

## Scores

A round's points: 10 for each hit landed, 50 for each robot destroyed by the robot's shells, 25 for surviving and 50
more for being the last one left. The most points win the round.

Surviving always beats being destroyed. If those 25 (or 75, for the last one left) wouldn't put the lowest-scoring
survivor above every robot destroyed, surviving scores just enough that round to put it one point above the best of
them, and every survivor gets the same. A robot destroyed after landing 12 hits has 120; the last one left, with 2
hits, has 20, so surviving scores 101 that round, not 75, and it finishes on 121. The results say when surviving
scored more than usual.

## The Ministry of Engagement

The Ministry deals with robots that hide.

- **Who it warns.** A robot that stays within 24 pixels of one place for 300 ticks without landing a hit is warned.
  Every robot sees `warning`.
- **The warning.** The Ministry's crosshairs hover over the zone, a circle of 24 pixels round where the robot kept to,
  for 60 ticks.
- **The shots.** Then the crosshairs fire 4 times, 6 ticks apart: first at the middle of the zone, then anywhere
  within 16 pixels of it. Each shot takes 20 health from every robot within 16 pixels of where it lands, and scores
  for no one.
- **Next time.** A robot hit by them is warned sooner the next time: after 200 ticks, then 120.
- **The count.** Landing a hit, or driving more than 24 pixels, starts the count again.
- **One at a time.** The Ministry deals with one robot at a time.

`+n` on the command line leaves the Ministry out.

## How a round ends

- **One robot left.** The round is decided, but on the screen it goes on for a few seconds more, the survivor alone.
- **The time up.** This comes after 3000 ticks (`+t`), or when the clock runs out (3 minutes by default; `+m`, or a
  league's or tournament's setting). A buzzer sounds, and robots think no more: each stops where it is, and can't
  fire. The bullets already flying fly on, and their hits count. The round ends once they have all landed.

## When a robot goes wrong

`check robots.mine-py` on Panos (`micropython classwar.py +c robots/mine.py` elsewhere) finds most of what can go
wrong before a round: it runs the file, makes the robot, and gives it turns in made-up situations, saying what goes
wrong and at which line.

If `think` raises an exception, the robot stops where it is and thinks no more; if `__init__` does, the robot sits
the round out where it started. The game goes on, and says why, and at which line, at the end. A robot that never finishes thinking
stops the game until ESCAPE.

A method that calls itself, or a chain of them that comes round again, without end, is an exception too: `RuntimeError:
maximum recursion depth exceeded`. So is one that goes only very deep: Python may use 32 KB of the stack.

## Speed

The 32016 is slow, and on Panos thinking time is turns. Some guidance:

- **Whole numbers are fast; fractions are slow.** Each sum with fractions makes a new object, and `math` works in
  them. The game's `sin`, `cos`, `atan2` and `angle` work in whole numbers, from tables in the engine.
  [robots/hawk.py](../robots/hawk.py) uses them, and works in whole numbers throughout, positions in 16ths of a pixel.
- **Make tables once.** Build tables of anything else you need when the file is run, at the top of the file, and use
  them as lists after that.
- **Calls cost.** A function called many times a turn costs more than the same code written out where it's used.
- **Watch it on Panos.** `+T` on the command line prints, at the end of a round, how many turns each robot had and how
  many centiseconds it spent thinking.
