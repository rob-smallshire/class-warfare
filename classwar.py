# Class Warfare: robots written as Python classes fight in an arena. The game runs on the 32016, in MicroPython on
# Panos; the BBC Micro's 6502 draws it, through the sprites module, at 25 frames a second.
#
#     micropy classwar-py spinner-py tracker-py ...       a robot from each file, one each time it is named
#     micropy classwar-py +a maze +s 7 tracker-py ...      in the arena "maze", with the random seed 7
#     micropy classwar-py +m 2:30 ...                      shown for at most 2 minutes 30 seconds (or +m 2: 2 minutes)
#     micropy classwar-py +t 100 +T ...                    at most 100 ticks, timing the game's parts
#
# Panos takes words starting with - as options of its own, so on Panos the game's options start with +; on
# other systems - does too.
#
# Without the sprites module (as in MicroPython on the host) the battle runs without drawing, and only the result is
# printed. See docs/robots.md for how to write a robot.

import os
import sys

import cwengine

try:
    import beeb
except ImportError:
    beeb = None
try:
    import sprites              # cmodules/sprites: built for Panos only
except ImportError:
    sprites = None

CELL = 8                        # pixels a side of a wall cell
COLS = ROWS = 32                # the arena: 256 pixels square, at the screen's left, the scores to its right
TICKS = 3000                    # the longest battle
SECONDS = 180                   # and the longest shown, which the clock counts down
MAX_ROBOTS = 6                  # three colours, two designs

# Each arena: its starts, in pixels, in pairs a half turn apart, so that 2, 4 or 6 robots start fairly; and its
# walls, as rectangles of cells (left, top, right, bottom, inclusive), each repeated a half turn about the middle.
# The cells round the edge are walls too. Gaps are 3 cells or more, wide enough for a robot.
ARENAS = {
    "open": (
        [(28, 28), (228, 28), (28, 128)],
        [(11, 11, 12, 12), (19, 11, 20, 12)],
    ),
    "pillars": (
        [(28, 28), (228, 28), (28, 128)],
        [(15, 1, 16, 6), (7, 7, 8, 8), (23, 7, 24, 8), (7, 15, 10, 16), (14, 14, 15, 17)],
    ),
    "maze": (
        [(28, 28), (228, 28), (28, 128)],
        [(5, 5, 12, 5), (5, 6, 5, 10), (19, 5, 26, 5), (26, 6, 26, 10), (15, 1, 16, 4), (15, 9, 16, 13),
         (9, 15, 13, 16)],
    ),
}

# The screen's colours: black, and three for the robots, the walls' rims in the third. Robot n has colour
# 1 + n % 3 and design n // 3 (the designs are in tools/tank-shapes.py); every tank's contrast, the ring round its
# turret and gun, is black.
PALETTE = (0, 1, 3, 6)          # black, red, yellow, cyan
WALL_COLOUR = 3


# Each design facing north, as four characters (top left, top right, bottom left, bottom right) for the scores:
# tools/tank-shapes.py's pictures at hull and turret angle 16, the ink pixels, centred up and down
ICONS = (
    (1, 1, 3, 7, 15, 15, 13, 9, 128, 128, 192, 224, 240, 240, 176, 144,
     11, 11, 9, 12, 15, 15, 15, 0, 208, 208, 144, 48, 240, 240, 240, 0),
    (0, 0, 1, 1, 61, 61, 57, 59, 0, 0, 128, 128, 188, 188, 156, 220,
     59, 59, 59, 56, 63, 0, 0, 0, 220, 220, 220, 28, 252, 0, 0, 0),
)
ICON_CODE = 224                 # the icons' characters, 4 a design, made once the walls' are on the screen


def colours(index):
    """Robot INDEX's design, ink and contrast"""
    return index // 3, 1 + index % 3, 0



class Robot:
    """What a robot is given. Subclass it, and give it a think(self) method; see docs/robots.md."""

    name = None

    def think(self):
        pass

    def fire(self):
        """Fire a bullet the way the turret faces, if the gun is ready (self.gun is 0)."""
        self._fire = True

    def wall(self, x, y):
        """Whether there is a wall at the pixel (x, y) of the arena."""
        c = x // CELL
        r = y // CELL
        return not (0 <= c < COLS and 0 <= r < ROWS) or self._game.walls[r * COLS + c] == 1


class Random:
    """A linear congruential generator, so that a battle is the same on every machine given the same seed."""

    def __init__(self, seed):
        self.state = seed & 0x7FFFFFFF

    def below(self, n):
        self.state = (self.state * 1103515245 + 12345) & 0x7FFFFFFF
        return (self.state >> 8) % n

    def shuffle(self, items):
        for i in range(len(items) - 1, 0, -1):
            j = self.below(i + 1)
            items[i], items[j] = items[j], items[i]


class Body:
    """The game's own record of a robot; the engine keeps where it is."""

    def __init__(self, robot, index, name):
        self.robot = robot
        self.index = index
        self.name = name
        self.broken = None


def centiseconds():
    # The host's clock, for timing the game's parts; 0 without the beeb module
    if beeb is None:
        return 0
    block = bytearray(5)
    beeb.osword(1, block)
    return block[0] | block[1] << 8 | block[2] << 16


class Game:
    def __init__(self, classes, arena_name, seed):
        self.random = Random(seed)
        self.seed = seed
        self.arena_name = arena_name
        half_starts, rectangles = ARENAS[arena_name]
        self.walls = walls = bytearray(COLS * ROWS)
        last = COLS - 1
        for i in range(COLS):
            walls[i] = walls[last * COLS + i] = walls[i * COLS] = walls[i * COLS + last] = 1
        for left, top, right, bottom in rectangles:
            for r in range(top, bottom + 1):
                for c in range(left, right + 1):
                    walls[r * COLS + c] = walls[(last - r) * COLS + last - c] = 1
        cwengine.reset(walls)
        size = COLS * CELL
        starts = []
        for x, y in half_starts:
            starts += [(x, y), (size - x, size - y)]
        starts = starts[:(len(classes) + 1) & ~1]   # the first pairs: as many as the robots, or one more
        self.random.shuffle(starts)
        self.bodies = []
        for index, cls in enumerate(classes):
            x, y = starts[index]
            # Facing the middle of the arena, to the nearest eighth of a turn
            east = x < size // 2
            south = y < size // 2
            heading = (0 if x < size // 2 else 128) if y == size // 2 else \
                (224 if south else 32) if east else (160 if south else 96)
            cwengine.add(x, y, heading, colours(index)[1])
            robot = cls()
            robot._game = self
            robot.speed = 0
            robot.turning = 0
            robot.turret_turning = 0
            self.bodies.append(Body(robot, index, (cls.name or cls.__name__)[:9]))
        self.tick = 0
        self.round = []
        self.screen = Screen(self) if sprites else None

    def think(self, body):
        robot = body.robot
        (robot.x, robot.y, robot.heading, robot.turret, robot.health, robot.gun, robot.bumped, robot.hurt,
         robot.ahead, robot.seen) = cwengine.sense(body.index)
        robot.tick = self.tick
        robot._fire = False
        try:
            robot.think()
        except Exception as e:
            body.broken = "%s: %s" % (type(e).__name__, e)
            cwengine.orders(body.index, 0, 0, 0)
            return
        cwengine.orders(body.index, robot.speed, robot.turning, robot.turret_turning)
        if robot._fire:
            cwengine.fire(body.index)

    def play(self, ticks, timing, seconds=SECONDS):
        if self.screen:
            self.screen.start(seconds)
        self.times = [0, 0, 0]      # centiseconds thinking, moving, and showing, when timing
        self.ticks = []
        state = cwengine.state
        while self.tick < ticks and cwengine.alive() > 1:
            if not self.round:
                self.round = [body for body in self.bodies if state(body.index)[0]]
                self.random.shuffle(self.round)
            body = self.round.pop()
            t0 = centiseconds() if timing else 0
            if not body.broken and state(body.index)[0]:
                self.think(body)
            t1 = centiseconds() if timing else 0
            cwengine.step()
            t2 = centiseconds() if timing else 0
            self.tick += 1
            if self.screen and not cwengine.show():     # the host shows the tick, and health as it changes
                break                                   # the time up
            if timing:
                t3 = centiseconds()
                self.times[0] += t1 - t0
                self.times[1] += t2 - t1
                self.times[2] += t3 - t2
                self.ticks.append((t3 - t0, self.tick, t1 - t0, t3 - t2))     # each tick's length
        if self.screen:
            self.screen.finish()
        return self.result()

    def result(self):
        for body in self.bodies:
            body.alive, body.health, body.shots, body.hits = cwengine.state(body.index)
        return sorted(self.bodies, key=lambda body: (body.alive, body.health), reverse=True)


class Screen:
    """The battle on the BBC Micro's screen, through the sprites module: the arena on the left, 256 pixels square,
    and the scores on the right, in text columns 32 to 39."""

    def __init__(self, game):
        self.game = game
        self.mode = None
        self.status = None

    def start(self, seconds):
        self.mode = beeb.mode()
        beeb.mode(129)
        out = [23, 1, 0, 0, 0, 0, 0, 0, 0, 0]                 # no cursor
        for logical, actual in enumerate(PALETTE):
            out += [19, logical, actual, 0, 0, 0]
        beeb.vdu(*out)
        self.draw_arena()
        self.draw_title()
        sprites.open()
        for body in self.game.bodies:
            sprites.tank(body.index, *colours(body.index))
        sprites.area(CELL, CELL, (COLS - 1) * CELL - 2, (ROWS - 1) * CELL - 2)
        sprites.start()
        cwengine.display(True, seconds)

    def draw_arena(self):
        # As in Don't Dither!: each wall cell is a character, drawn with a rim along each side that has no wall
        # beside it, and a dot where two such sides meet round a corner, so that joined cells make one outlined
        # shape. The characters are made as they are needed, from 224 up.
        walls = self.game.walls
        last = COLS - 1

        def wall(c, r):
            return not (0 <= c <= last and 0 <= r <= last) or walls[r * COLS + c]

        codes = {}
        out = [17, WALL_COLOUR, 17, 128]
        for r in range(ROWS):
            out += [31, 0, r]
            for c in range(COLS):
                if not walls[r * COLS + c]:
                    out.append(32)
                    continue
                n, e, s, w = wall(c, r - 1), wall(c + 1, r), wall(c, r + 1), wall(c - 1, r)
                rows = [0] * 8
                for i in range(8):
                    rows[i] = (0x80 if not w else 0) | (0x01 if not e else 0)
                if not n:
                    rows[0] = 0xFF
                if not s:
                    rows[7] = 0xFF
                if n and w and not wall(c - 1, r - 1):
                    rows[0] |= 0x80
                if n and e and not wall(c + 1, r - 1):
                    rows[0] |= 0x01
                if s and w and not wall(c - 1, r + 1):
                    rows[7] |= 0x80
                if s and e and not wall(c + 1, r + 1):
                    rows[7] |= 0x01
                key = bytes(rows)
                code = codes.get(key)
                if code is None:
                    code = 224 + len(codes)
                    if code > 255:
                        raise ValueError("too many kinds of wall cell")
                    codes[key] = code
                    beeb.vdu(23, code, *rows)
                out.append(code)
        beeb.vdu(*out)
        # The scores' characters, over the walls' (a character on the screen stays as it was drawn)
        out = []
        for design, icon in enumerate(ICONS):
            for i in range(4):
                out += [23, ICON_CODE + design * 4 + i] + list(icon[i * 8:i * 8 + 8])
        beeb.vdu(*out)

    def draw_title(self):
        # The title, and each robot's name, and its tank as it looks facing north, by where the host will draw its
        # health (see the host's scores in host/sprites.asm), once: the host draws what changes
        out = [17, WALL_COLOUR]
        for row, text in ((1, " CLASS"), (2, "WARFARE")):
            out += [31, 32, row] + [ord(ch) for ch in text]
        for body in self.game.bodies:
            design, ink, contrast = colours(body.index)
            code = ICON_CODE + design * 4
            row = 4 + body.index * 4
            out += [17, ink, 31, 32, row] + [ord(ch) for ch in "%-7s" % body.name[:7]]   # the host puts an x in the 8th
            out += [31, 32, row + 1, code, code + 1, 31, 32, row + 2, code + 2, code + 3]
        beeb.vdu(*out)

    def finish(self):
        # The winner, if any, under the scores; then, after a few seconds, the screen as it was, for the results
        cwengine.display(False)
        self.status = sprites.status()
        sprites.stop()
        winners = [body for body in self.game.bodies if cwengine.state(body.index)[0]]
        if len(winners) == 1:
            out = [17, colours(winners[0].index)[1], 31, 32, 28] + [ord(ch) for ch in "%-8s" % winners[0].name[:8]]
            beeb.vdu(*out + [31, 32, 29] + [ord(ch) for ch in "    wins"])
        ended = centiseconds()
        while centiseconds() - ended < 500:
            pass
        beeb.mode(self.mode)


def robot_files(dirname):
    # The robots' files in a directory, such as robots.tracker-py on Panos (whose types follow a -) or robots/tracker.py
    # elsewhere; none if the directory can't be read, or this MicroPython's os has no listdir
    suffix = "-py" if os.sep == "." else ".py"
    try:
        names = os.listdir(dirname)
    except (AttributeError, OSError):
        return []
    return sorted(dirname + os.sep + name for name in names if name.endswith(suffix))


def load(filename):
    """The Robot subclasses that a file defines."""
    source = open(filename).read()
    namespace = {"Robot": Robot, "__name__": filename}
    exec(source, namespace)
    found = [value for value in namespace.values()
             if isinstance(value, type) and issubclass(value, Robot) and value is not Robot]
    if not found:
        raise ValueError("%s defines no Robot" % filename)
    return found


def main(args):
    started = centiseconds()
    arena = "pillars"
    seed = 1
    ticks = TICKS
    seconds = SECONDS
    timing = False
    classes = []
    i = 0
    while i < len(args):
        # Panos takes words starting with - for options of its own, so options start with + as well
        if args[i][:1] == "+":
            args[i] = "-" + args[i][1:]
        if args[i] == "-a":
            arena = args[i + 1]
            i += 2
        elif args[i] == "-s":
            seed = int(args[i + 1])
            i += 2
        elif args[i] == "-m":
            parts = args[i + 1].split(":")
            seconds = int(parts[0]) * 60 + (int(parts[1]) if len(parts) > 1 else 0)
            i += 2
        elif args[i] == "-t":
            ticks = int(args[i + 1])
            i += 2
        elif args[i] == "-T":
            timing = True
            i += 1
        else:
            classes += load(args[i])
            i += 1
    if not 2 <= len(classes) <= MAX_ROBOTS:
        print("classwar: name 2 to %d robots" % MAX_ROBOTS)
        found = robot_files("robots")
        if found:
            print("such as:", " ".join(found))
        return
    loaded = centiseconds()
    game = Game(classes, arena, seed)
    begun = centiseconds()
    ranked = game.play(ticks, timing, seconds)
    ended = centiseconds()
    print("%s, seed %d: %d ticks" % (arena, seed, game.tick))
    if timing:
        print("cs: robots loaded %d, game made %d, battle %d: thinking %d, moving %d, showing %d" % (
            loaded - started, begun - loaded, ended - begun, game.times[0], game.times[1], game.times[2]))
        lengths = sorted(t[0] for t in game.ticks)
        if lengths:
            print("tick cs: median %d, longest %d" % (lengths[len(lengths) // 2], lengths[-1]))
            print("longest (cs, tick, thinking, showing):", sorted(game.ticks, reverse=True)[:8])
        if game.screen and game.screen.status:
            status = game.screen.status
            print("host: %d fields, %d late, %d redraws deferred, longest field %d units of 256 us" % (
                status[0], status[2], status[7], status[6]))
    elif beeb:
        print("%d ticks a second" % (game.tick * 100 // max(1, ended - begun)))
    for body in ranked:
        note = " (%s)" % body.broken if body.broken else ""
        print("%-9s health %3d, %d shots, %d hits%s" % (body.name, body.health, body.shots, body.hits, note))
    if cwengine.alive() == 1:
        print("%s wins" % ranked[0].name)


main(sys.argv[1:])
