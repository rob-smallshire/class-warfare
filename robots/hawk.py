# Hawk: circles its quarry at a middling range, hard to hit and never still
# long enough for the Ministry, and leads its shots: it keeps where it saw
# the quarry last, works out how it is moving, and aims where it will be
# when the bullet gets there. It paces its turret to how often it thinks,
# since orders stand for every tick until its next turn. Bombs threatened,
# it drives straight away from the crosshairs.
#
# Its sums are in whole numbers, from tables made once: the 32016 has no
# floating point of its own, and a turn spent thinking slows everyone.

import math

# 256ths of a turn: the cosine of each, in 256ths
COS = [int(round(256 * math.cos(i * math.pi / 128))) for i in range(256)]
# the angle, in 256ths of a turn, whose tangent is i/64, for i to 64
ATAN = [int(round(math.atan(i / 64) * 128 / math.pi)) for i in range(65)]
TURN = 41                      # 256ths of a turn in a radian, nearly
BULLET = 4                     # pixels a tick


def angle(dx, dy):
    # the way to (dx, dy), in 256ths of a turn: 0 east, 64 north
    dy = -dy
    ax = abs(dx)
    ay = abs(dy)
    if ax >= ay:
        a = ATAN[ay * 64 // ax] if ax else 0
    else:
        a = 64 - ATAN[ax * 64 // ay]
    if dx < 0:
        a = 128 - a
    if dy < 0:
        a = -a
    return a & 255


def apart(a, b):
    # from b to a, the short way round: -128 to 127
    return ((a - b + 128) & 255) - 128


def share(n, d):
    # n / d, to the nearest whole number either side of 0
    return (n + d // 2) // d if n >= 0 else -((d // 2 - n) // d)


class Hawk(Robot):
    def __init__(self):
        self.last = None       # the tick of its last turn
        self.mark = None       # the quarry: (x, y, tick) where last seen,
                               # in 16ths of a pixel, as are its speed a
        self.vx = self.vy = 0  # tick and where it will be
        self.way = 1           # round the quarry: 1 anticlockwise, -1 not
        self.look = 1          # the way it sweeps, seeing nothing
        self.was = None        # where it was at its last turn
        self.stuck = 0         # turns it hasn't moved, trying to

    def think(self):
        gap = self.tick - self.last if self.last is not None else 4
        gap = max(1, min(gap, 32))
        self.last = self.tick
        moved = self.was != (self.x, self.y)
        self.was = (self.x, self.y)
        if moved or self.speed == 0:
            self.stuck = 0
        else:
            self.stuck += 1
        if self.stuck:
            # caught on a corner or a robot: back off and forward by turns,
            # turning one way all the while
            self.speed = -1 if self.stuck % 4 < 2 else 3
            self.turning = 8 * self.way
            if self.targets:
                self.aim_seen(gap)
            return
        if self.hurt or self.bumped:
            self.way = -self.way
        if self.warning is not None and self.danger():
            self.flee(gap)
        else:
            self.hunt(gap)

    def danger(self):
        # the Ministry's zone, and a margin, since it may not be the
        # quarry's: a little further out each tick the bombs come nearer
        if self.warning is None:
            return False
        x, y, radius, ticks = self.warning
        reach = radius + 24 + 3 * self.speed
        return (self.x - x) ** 2 + (self.y - y) ** 2 <= reach * reach

    def flee(self, gap):
        wx, wy = self.warning[0], self.warning[1]
        away = angle(self.x - wx, self.y - wy)
        if self.x == wx and self.y == wy:
            away = self.heading
        self.steer(away, 3, gap)
        self.turret_turning = 16

    def aim_seen(self, gap):
        # Where the quarry is, and so how it is moving; a shot, if the gun
        # is on where it will be when the bullet gets there; and the turret
        # turning to be on it by the next turn. All in 16ths of a pixel,
        # and all here, since calls are slow. The way to it, and how far.
        distance, bearing = self.targets[0]
        x = self.x * 16
        y = self.y * 16
        turret = self.turret
        a = (turret + bearing) & 255
        tx = x + (distance * COS[a] >> 4)
        ty = y - (distance * COS[(a - 64) & 255] >> 4)
        vx, vy = self.vx, self.vy
        if self.mark:
            mx, my, mt = self.mark
            dt = self.tick - mt
            if 0 < dt <= 48:
                ux = share(tx - mx, dt)
                uy = share(ty - my, dt)
                if ux * ux + uy * uy <= 4096:      # 4 pixels a tick
                    vx = (vx + ux) >> 1
                    vy = (vy + uy) >> 1
                else:
                    vx = vy = 0
                self.vx, self.vy = vx, vy
        self.mark = (tx, ty, self.tick)
        t = distance * 16 // BULLET         # the bullet's ticks, in 16ths
        if self.gun == 0:
            off = angle(tx + (vx * t >> 4) - x, ty + (vy * t >> 4) - y)
            # a bullet hits within 7 pixels: within 6 of where it will be
            if abs(((off - turret + 128) & 255) - 128) <= \
                    max(1, 6 * TURN // max(distance, 1)):
                self.fire()
        h = self.heading
        step = self.speed * gap
        t += gap * 16
        off = angle(tx + (vx * t >> 4) - x - (step * COS[h] >> 4),
                    ty + (vy * t >> 4) - y
                    + (step * COS[(h - 64) & 255] >> 4))
        self.turret_turning = share(((off - turret + 128) & 255) - 128,
                                    gap) - self.turning
        return a, distance

    def hunt(self, gap):
        if self.targets:
            to, distance = self.aim_seen(gap)
            # across the line to it, closing in when far, away when near
            lean = 52 if distance > 130 else 88 if distance < 45 else 64
            self.steer(to + lean * self.way, 3 if distance > 60 else 2,
                       gap)
            return
        # Nothing seen: back to where the quarry should be by now, fast,
        # then sweep a radar's width a turn either side of it; with no
        # idea, round and round. Driving on meanwhile.
        sweep = max(1, 28 // gap)
        if self.mark:
            mx, my, mt = self.mark
            t = self.tick - mt
            off = apart(angle(mx + self.vx * t - self.x * 16,
                              my + self.vy * t - self.y * 16),
                        self.turret)
            if abs(off) > 40:
                self.look = 1 if off > 0 else -1
            if abs(off) > 24:
                sweep = 16 + abs(self.turning)
            if t > 80:
                self.mark = None
        self.turret_turning = self.look * sweep - self.turning
        self.steer(self.heading + 32 * self.way if self.ahead < 40
                   else self.heading, 2, gap)

    def steer(self, want, speed, gap):
        # the hull round to WANT, at walls the other way
        want &= 255
        if self.ahead < 12 + speed * gap:
            left = self.clear(self.heading + 33)
            right = self.clear(self.heading - 33)
            self.turning = 8 if left >= right else -8
            self.speed = 0 if self.ahead < 8 else 1
            return
        off = ((want - self.heading + 128) & 255) - 128
        turning = (off + (gap >> 1)) // gap if off >= 0 else \
            -(((gap >> 1) - off) // gap)
        self.turning = 8 if turning > 8 else -8 if turning < -8 else turning
        self.speed = speed if abs(off) < 48 else 1

    def clear(self, a):
        # how far is open that way, up to 48 pixels
        a &= 255
        c = COS[a]
        s = -COS[(a - 64) & 255]
        for d in range(8, 56, 8):
            if self.wall(self.x + (c * d >> 8), self.y + (s * d >> 8)):
                return d
        return 48
