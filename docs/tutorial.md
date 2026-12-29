# Tutorial: a robot in six steps

This builds one robot, Lookout, a step at a time. Each step is a whole robot that you can fight; the scores given
for each are from 20 rounds on the Mac (48 for the last two) against the four simple robots on the disc (Tracker,
Sniper, Spinner and Crawler), five robots a round. [robots.md](robots.md) is the reference for everything used here.

On Panos, make the robot's file by copying one, then edit it ([the README](../README.md#editing-a-robot) says how to use the editor):

    copy robots.spinner-py -to robots.lookout-py
    edit robots.lookout-py

Replace what is there with each step in turn, save it (F5, `robots.lookout-py`, RETURN), quit (SHIFT-F3, `y`,
RETURN), and fight:

    micropy classwar-mpy robots.lookout-py robots.tracker-py robots.sniper-py

## 1. Look round, and fire at anything

```python
class Lookout(Robot):
    def think(self):
        self.turret_turning = 8
        if self.targets:
            self.fire()
```

`think` is called at each of the robot's turns. Here it gives two orders. `self.turret_turning = 8` turns the turret,
which carries the gun and the radar, 8 256ths of a turn a tick, about 11 degrees, and it goes on turning so, tick
after tick, until another order changes it. `self.targets` is the list of robots in the radar; if there is one, the
robot fires.

It fires at anything it can see anywhere in the radar's 45 degrees, so it misses a lot. It wins 3 rounds in 20.

## 2. Aim

```python
class Lookout(Robot):
    def think(self):
        if self.targets:
            distance, bearing = self.targets[0]
            self.turret_turning = bearing
            if abs(bearing) <= 2:
                self.fire()
        else:
            self.turret_turning = 8
```

`self.targets[0]` is the nearest robot seen, as `(distance, bearing)`: the bearing is in 256ths of a turn from where
the turret points, positive to the left. Turning the turret by the bearing should bring it round to the target, and
the robot fires only when the target is within 2 of straight ahead.

It is worse: it wins none in 20. The trouble is that orders stand. With five robots, each has a turn about every five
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
            self.turret_turning = int(bearing / ticks)
            if abs(bearing) <= 2:
                self.fire()
        else:
            self.turret_turning = 8
```

`self.tick` is the tick it is, so the ticks since the robot's last turn tell it how many ticks its orders will stand
for, near enough, until the next. It keeps the tick of each turn in `self.last_tick`: a robot is made afresh at the
start of each round, and what it keeps on `self` is there at its next turn. Turning by the bearing divided by the
ticks brings the turret round to the target in time for the next turn. (On Panos a robot that thinks for longer gets
fewer turns, so the gap varies; dividing by it allows for that too.)

It wins 5 in 20. It is still a sitting target, though.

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
        if self.ahead < 24 or self.bumped:
            self.turning = 8
        else:
            self.turning = 0
        if self.targets:
            distance, bearing = self.targets[0]
            # the turret turns with the hull: take the hull's turn off
            self.turret_turning = int(bearing / ticks) - self.turning
            if abs(bearing) <= 2:
                self.fire()
        else:
            self.turret_turning = 8
```

`self.speed = 2` drives the hull forward 2 pixels a tick (up to 3; -1 goes back). `self.ahead` is how far the hull
could drive straight ahead before a wall, and `self.bumped` says whether it ran into a wall or a robot since its last
turn: either way it turns, 8 256ths a tick, the fastest a hull turns, anticlockwise.

The turret sits on the hull and turns with it, so when the hull turns, the turret's own turn has the hull's taken off,
to keep it on the target. A moving robot is much harder to hit, and the Ministry of Engagement leaves robots that keep
moving alone. It wins 16 in 20.

## 5. Get out of the Ministry's way

```python
class Lookout(Robot):
    def __init__(self):
        self.last_tick = 0

    def think(self):
        ticks = max(1, self.tick - self.last_tick)
        self.last_tick = self.tick
        if self.threatened():
            self.escape()          # out of the Ministry's way first
        else:
            self.speed = 2
            if self.ahead < 24 or self.bumped:
                self.turning = 8
            else:
                self.turning = 0
        if self.targets:
            distance, bearing = self.targets[0]
            self.turret_turning = int(bearing / ticks) - self.turning
            if abs(bearing) <= 2:
                self.fire()
        else:
            self.turret_turning = 8
```

The Ministry of Engagement bombs robots that keep to one place without landing hits, and warns them first: every
robot sees `self.warning`. `self.threatened()` says whether this one is where the bombs may land, and `self.escape()`
gives orders to drive out of there, straight ahead, turning at walls. This robot moves anyway, so it is seldom caught,
but when it is, getting out comes first. It wins 17 in 20 (38 in 48).

## 6. Lead the target

```python
import math

TURN = 128 / math.pi           # 256ths of a turn in a radian


class Lookout(Robot):
    def __init__(self):
        self.last_tick = 0
        self.last_seen = None  # (x, y, tick) where the target was

    def think(self):
        ticks = max(1, self.tick - self.last_tick)
        self.last_tick = self.tick
        if self.threatened():
            self.escape()
        else:
            self.speed = 2
            if self.ahead < 24 or self.bumped:
                self.turning = 8
            else:
                self.turning = 0
        if not self.targets:
            self.turret_turning = 8
            self.last_seen = None
            return
        distance, bearing = self.targets[0]
        # Where the target is: from here, the way the radar saw it
        way = (self.turret + bearing) / TURN
        x = self.x + distance * math.cos(way)
        y = self.y - distance * math.sin(way)
        # How fast it is moving, in pixels a tick, from where it was
        vx = vy = 0
        if self.last_seen:
            lx, ly, lt = self.last_seen
            vx = (x - lx) / (self.tick - lt)
            vy = (y - ly) / (self.tick - lt)
            if vx * vx + vy * vy > 9:
                vx = vy = 0    # faster than a robot goes: another robot
        self.last_seen = (x, y, self.tick)
        # Where it will be when a bullet, 4 pixels a tick, gets there
        flight = distance / 4
        ax = x + vx * flight - self.x
        ay = y + vy * flight - self.y
        aim = int(math.atan2(-ay, ax) * TURN) & 255
        off = ((aim - self.turret + 128) & 255) - 128
        self.turret_turning = int(off / ticks) - self.turning
        # a bullet hits within 7 pixels of a robot's middle: fire if it
        # will pass within 6
        if abs(off) <= max(2, 6 * TURN / distance):
            self.fire()
```

A bullet flies 4 pixels a tick, so a robot 100 pixels away moves for 25 ticks before the bullet gets there: aimed
where it is, the bullet goes where it was. This step works out where the target is, in pixels (the radar's bearing
and distance, from where this robot is), remembers that, and at its next turn works out from the two how fast the
target is going. Then it aims where the target will be when the bullet arrives.

Angles are in 256ths of a turn and `math` works in radians: `TURN` changes one into the other, and `& 255` keeps an
angle within a turn. `((aim - self.turret + 128) & 255) - 128` is how far the turret has to turn to get to `aim`, the
short way round, from -128 to 127. If the speed comes out faster than a robot can go, the robot seen is another one,
and the speed is thrown away. It fires when the bullet will pass within 6 pixels of the target's middle: a hit is
within 7.

It wins 40 in 48, a little better than step 5's 38: the simple robots are mostly still, or slow, so there is little
to lead. Against robots that keep moving it does better.

## And then

- `math` is slow on the 32016, which has no floating point of its own, and on Panos a robot that takes longer over its
  sums gets fewer turns. [robots/hawk.py](../robots/hawk.py) leads its shots with whole numbers only, from tables of
  sines and angles it makes once, as it starts.
- Keep away from the others: circling a target, across its line of fire, is harder to hit than driving at it.
- Watch `self.hurt`: something is shooting at you.
- `self.wall(x, y)` says whether a pixel is wall: look before you turn.
- Remember more: where every robot was last seen, and when.
