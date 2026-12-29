# Tutorial: a robot in six steps

This builds one robot, Lookout, a step at a time. Each step is a whole robot that you can fight; the scores given
for each are from 20 rounds on the Mac (48 for the last two) against the four simple robots on the disc (Tracker,
Sniper, Spinner and Crawler), five robots a round. [robots.md](robots.md) is the reference for everything used here.

On Panos, make the robot's file by copying one, then edit it ([the README](../README.md#editing-a-robot) says how to use the editor):

    copy robots.spinner-py -to robots.lookout-py
    edit robots.lookout-py

Replace what is there with each step in turn, save it (F5, `robots.lookout-py`, RETURN), quit (SHIFT-F3, `y`,
RETURN), check it, which finds most mistakes and says at which line, without starting the game:

    check robots.lookout-py

and fight:

    micropy classwar-mpy robots.lookout-py robots.tracker-py robots.sniper-py

## 1. Look round, and fire at anything

```python
class Lookout(Robot):
    def think(self):
        self.turret_turn_rate = 8
        if self.targets:
            self.fire()
```

`think` is called at each of the robot's turns. Here it gives two orders. `self.turret_turn_rate = 8` turns the
turret, which carries the gun and the radar, 8 256ths of a turn a tick, about 11 degrees, and it goes on turning so,
tick after tick, until another order changes it. `self.targets` is a list of the robots the radar sees, empty when
it sees none, so `if self.targets:` asks whether it sees anything; if it does, the robot fires.

It fires at anything it can see anywhere in the radar's 45 degrees, so it misses a lot. It wins 3 rounds in 20.

## 2. Aim

```python
class Lookout(Robot):
    def think(self):
        if self.targets:
            distance, bearing = self.targets[0]
            self.turret_turn_rate = bearing
            if abs(bearing) <= 2:
                self.fire()
        else:
            self.turret_turn_rate = 8
```

Each robot in `self.targets` is a tuple of two numbers, `(distance, bearing)`, and the nearest comes first: so
`self.targets[0]` is the nearest, and `distance, bearing = self.targets[0]` takes it apart. `distance` is in pixels,
and `bearing` is the way to it in 256ths of a turn from where the gun points, -16 to 16, positive to the left: 0 is
dead ahead. With two robots in sight, `self.targets` might be `[(62, -3), (140, 11)]`.
([robots.md](robots.md#the-radar) says more, with other ways to use it.) Turning the turret by the bearing should
bring it round to the target, and the robot fires only when the target is within 2 of straight ahead.

![a target's bearing: from the turret, within 16 either side](images/bearing.svg)

It is worse: it wins 1 in 20. The trouble is that orders stand. With five robots, each has a turn about every five
ticks, so a turn of the bearing a tick is five times the bearing by the next turn: the turret swings far past the
target and back, and is hardly ever pointing at it when the robot thinks.

## 3. Pace the turret to the turns

```python
class Lookout(Robot):
    def __init__(self):
        self.last_tick = 0

    def think(self):
        ticks = max(1, self.tick - self.last_tick)
        self.last_tick = self.tick
        if self.targets:
            distance, bearing = self.targets[0]
            self.turret_turn_rate = bearing // ticks
            if abs(bearing) <= 2:
                self.fire()
        else:
            self.turret_turn_rate = 8
```

`self.tick` is the tick it is, so the ticks since the robot's last turn tell it how many ticks its orders will stand
for, near enough, until the next. It keeps the tick of each turn in `self.last_tick`: a robot is made afresh at the
start of each round, which calls its `__init__`, and what it keeps on `self` is there at its next turn. (`__init__`
takes no arguments but `self`, and can't look at `self.tick` or anything else the robot knows: they are set before
each turn. [robots.md](robots.md#starting) says more.) Turning by the bearing divided by the ticks brings the turret
round to the target in time for the next turn: `//` divides in whole numbers, which are quicker than fractions on
the 32016. (On Panos a robot that thinks for longer gets fewer turns, so the gap varies; dividing by it allows for
that too.)

It wins 9 in 20. It is still a sitting target, though.

## 4. Move

```python
class Lookout(Robot):
    def __init__(self):
        self.last_tick = 0

    def think(self):
        ticks = max(1, self.tick - self.last_tick)
        self.last_tick = self.tick
        # Drive, and turn away from walls and robots in the way
        self.speed = 2
        if self.ahead < 24 or self.bumped is not None:
            self.turn_rate = 8
        else:
            self.turn_rate = 0
        if self.targets:
            distance, bearing = self.targets[0]
            # the turret turns with the hull: take the hull's turn off
            self.turret_turn_rate = bearing // ticks - self.turn_rate
            if abs(bearing) <= 2:
                self.fire()
        else:
            self.turret_turn_rate = 8
```

`self.speed = 2` drives the hull forward 2 pixels a tick (up to 3; -1 goes back). `self.ahead` is how far the hull
could drive straight ahead before a wall, and `self.bumped` is where it ran into a wall or a robot since its last
turn, or `None` if it didn't: either way it turns, 8 256ths a tick, the fastest a hull turns, anticlockwise. (`bumped`
is 0 for a bump dead ahead, which is false: so the test is `is not None`.)

The turret sits on the hull and turns with it, so when the hull turns, the turret's own turn has the hull's taken off,
to keep it on the target. A moving robot is much harder to hit, and the Ministry of Engagement leaves robots that keep
moving alone. It wins 17 in 20.

## 5. Get out of the Ministry's way

```python
class Lookout(Robot):
    def __init__(self):
        self.last_tick = 0

    def think(self):
        ticks = max(1, self.tick - self.last_tick)
        self.last_tick = self.tick
        self.speed = 2
        if self.ahead < 24 or self.bumped is not None:
            self.turn_rate = 8
        elif self.threatened:
            # Out of the Ministry's way: the hull round to the way from
            # the crosshairs to here, at full speed
            x, y, radius, ticks_left = self.warning
            away = atan2(y - self.y, self.x - x)
            self.turn_rate = max(-8, min(8, angle(away - self.heading)))
            self.speed = 3
        else:
            self.turn_rate = 0
        if self.targets:
            distance, bearing = self.targets[0]
            self.turret_turn_rate = bearing // ticks - self.turn_rate
            if abs(bearing) <= 2:
                self.fire()
        else:
            self.turret_turn_rate = 8
```

The Ministry of Engagement bombs robots that keep to one place without landing hits, and warns them first: every
robot sees `self.warning`, `(x, y, radius, ticks)`, and `self.threatened` says whether this one is where the bombs
may land. Then it drives away from the crosshairs at full speed.

![heading: the way the hull faces on the arena, anticlockwise from east](images/headings.svg)

Which way is away takes two of the functions every robot is given, which work in the same 256ths of a turn as
`heading`. `atan2(north, east)` is the direction of a step `north` and `east`: the arena's `y` grows downwards, so the
step from the crosshairs to here is `y - self.y` north and `self.x - x` east. `angle(a)` brings `a` into -128 to 127,
so `angle(away - self.heading)` is how far the hull has to turn, the short way round, to face `away`.

![The arena: x across from the left, y down from the top, 0 to 255](images/arena-xy.svg)

This robot moves anyway, so it is seldom caught, but when it is, getting out comes first. It wins 18 in 20 (44 in
48).

## 6. Lead the target

```python
class Lookout(Robot):
    def __init__(self):
        self.last_tick = 0
        self.last_seen = None  # (x, y, tick) where the target was

    def think(self):
        ticks = max(1, self.tick - self.last_tick)
        self.last_tick = self.tick
        self.speed = 2
        if self.ahead < 24 or self.bumped is not None:
            self.turn_rate = 8
        elif self.threatened:
            x, y, radius, ticks_left = self.warning
            away = atan2(y - self.y, self.x - x)
            self.turn_rate = max(-8, min(8, angle(away - self.heading)))
            self.speed = 3
        else:
            self.turn_rate = 0
        if not self.targets:
            self.turret_turn_rate = 8
            self.last_seen = None
            return
        distance, bearing = self.targets[0]
        # Where the target is, in 256ths of a pixel: from here, the way
        # the radar saw it. The turret faces turret from the hull, and the
        # hull heading on the arena
        gun = self.heading + self.turret
        way = gun + bearing
        x = self.x * 256 + distance * cos(way)
        y = self.y * 256 - distance * sin(way)
        # How fast it is moving, in 256ths of a pixel a tick
        vx = vy = 0
        if self.last_seen:
            lx, ly, lt = self.last_seen
            vx = (x - lx) // (self.tick - lt)
            vy = (y - ly) // (self.tick - lt)
            if vx * vx + vy * vy > 768 * 768:
                vx = vy = 0    # faster than a robot goes: another robot
        self.last_seen = (x, y, self.tick)
        # Where it will be when a bullet, 4 pixels a tick, gets there
        flight = distance // 4
        ax = x + vx * flight - self.x * 256
        ay = y + vy * flight - self.y * 256
        off = angle(atan2(-ay, ax) - gun)
        self.turret_turn_rate = off // ticks - self.turn_rate
        # a bullet hits within 7 pixels of a robot's middle: fire if it
        # will pass within 6 (41 256ths of a turn is a radian)
        if abs(off) <= max(2, 6 * 41 // max(distance, 1)):
            self.fire()
```

A bullet flies 4 pixels a tick, so a robot 100 pixels away moves for 25 ticks before the bullet gets there: aimed
where it is, the bullet goes where it was. This step works out where the target is (the radar's bearing and distance,
from where this robot is), remembers that, and at its next turn works out from the two how fast the target is going.
Then it aims where the target will be when the bullet arrives.

Each direction is measured from what it belongs to: `heading` on the arena, `turret` from the hull, and the bearing
from the turret. So the gun points `heading + turret` on the arena, and the target is `heading + turret + bearing`.

![turret: from the hull, so the gun on the arena is heading + turret](images/turret.svg)

`cos` and `sin` are times 256, so `distance * cos(way)` is in 256ths of a pixel: keeping places in 256ths keeps the
sums in whole numbers, and exact enough. If the speed comes out faster than a robot can go, the robot seen is another
one, and the speed is thrown away. `angle(atan2(...) - gun)` is how far the gun is from the aim. It fires when the
bullet will pass within 6 pixels of the target's middle: a hit is within 7.

It wins 46 in 48, a little better than step 5's 44: the simple robots are mostly still, or slow, so there is little
to lead. Against robots that keep moving it does better.

## And then

- On Panos a robot that takes longer over its sums gets fewer turns. [robots/hawk.py](../robots/hawk.py) leads its
  shots more carefully, in whole numbers throughout.
- Keep away from the others: circling a target, across its line of fire, is harder to hit than driving at it.
- Watch `self.hit`: something is shooting at you, and `heading + hit` is the way it came from.
- Map the arena: a robot isn't given the walls, but `ahead` and `bumped` tell it where they are.
- Remember more: where every robot was last seen, and when.

![bumped and hit: where they came from, from the hull](images/bump-hit.svg)
