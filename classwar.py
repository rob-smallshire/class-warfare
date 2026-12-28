# Class Warfare: robots written as Python classes fight in an arena. The game runs on the 32016, in MicroPython on
# Panos; the BBC Micro's 6502 draws it, through the sprites module, at 25 frames a second.
#
#     micropy classwar-py spinner-py tracker-py ...       a robot from each file, one each time it is named
#     micropy classwar-py +a maze +s 7 tracker-py ...      in the arena "maze", with the random seed 7
#     micropy classwar-py +t 100 +T ...                    at most 100 ticks, timing the game's parts
#
# Panos takes words starting with - as options of its own, so on Panos the game's options start with +; on
# other systems - does too.
#
# Without the sprites module (as in MicroPython on the host) the battle runs without drawing, and only the result is
# printed. See docs/robots.md for how to write a robot.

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

CELL = 16                       # pixels a side of an arena cell
COLS = 20
ROWS = 14                       # 320 by 224 pixels, above a text window of 4 rows
TICKS = 3000                    # the longest battle

ARENAS = {
    "open": [
        "####################",
        "#1................2#",
        "#..................#",
        "#.....5......6.....#",
        "#..................#",
        "#..................#",
        "#..................#",
        "#..................#",
        "#..................#",
        "#..................#",
        "#.....7......8.....#",
        "#..................#",
        "#3................4#",
        "####################",
    ],
    "pillars": [
        "####################",
        "#1.......##.......2#",
        "#..................#",
        "#...##.5......##...#",
        "#...##........##...#",
        "#.........##.......#",
        "#.6.......##.....7.#",
        "#..................#",
        "#...##........##...#",
        "#...##......8.##...#",
        "#..................#",
        "#..................#",
        "#3.......##.......4#",
        "####################",
    ],
    "maze": [
        "####################",
        "#1......#..#......2#",
        "#.####..#..#..####.#",
        "#.#.............5#.#",
        "#.#..####..####..#.#",
        "#......#....#......#",
        "#..6...#....#...7..#",
        "#......#....#......#",
        "#.#..####..####..#.#",
        "#.#8.............#.#",
        "#.####..#..#..####.#",
        "#.......#..#.......#",
        "#3......#..#......4#",
        "####################",
    ],
}

# The robot, facing east and north-east: 'p' its ink, 'o' its contrast. The other six ways are these turned.
EAST = [
    "............",
    "pppppppppp..",
    "p.p.p.p.pp..",
    "pppppppppp..",
    ".oooooooo...",
    ".oopppoppppp",
    ".oopppoppppp",
    ".oooooooo...",
    "pppppppppp..",
    "p.p.p.p.pp..",
    "pppppppppp..",
    "............",
]
NORTH_EAST = [
    "............",
    ".....p...pp.",
    "....pp..ppp.",
    "...ppooppp..",
    "..ppooppp...",
    ".ppoopppo...",
    "ppoooppoopp.",
    "..oooooopp..",
    "...oooopp...",
    "....oopp....",
    ".....pp.....",
    ".....p......",
]

# Each robot's ink and contrast, in MODE 1's colours: 0 black, 1 red, 2 yellow, 3 white
COLOURS = [(3, 1), (2, 1), (1, 2), (3, 2), (1, 3), (2, 3), (2, 0), (3, 0)]



class Robot:
    """What a robot is given. Subclass it, and give it a think(self) method; see docs/robots.md."""

    name = None

    def think(self):
        pass

    def fire(self):
        """Fire a bullet the way the robot faces, if the gun is ready (self.gun is 0)."""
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
        rows = ARENAS[arena_name]
        self.walls = bytearray(COLS * ROWS)
        starts = {}
        for r in range(ROWS):
            for c in range(COLS):
                ch = rows[r][c]
                if ch == "#":
                    self.walls[r * COLS + c] = 1
                elif "1" <= ch <= "8":
                    starts[int(ch)] = (c * CELL + CELL // 2, r * CELL + CELL // 2)
        cwengine.reset(self.walls)
        order = list(range(len(classes)))
        self.random.shuffle(order)
        self.bodies = []
        for index, cls in enumerate(classes):
            x, y = starts[order[index] + 1]
            # Facing the middle of the arena, to the nearest eighth of a turn
            east = x < COLS * CELL // 2
            south = y < ROWS * CELL // 2
            heading = (224 if south else 32) if east else (160 if south else 96)
            cwengine.add(x, y, heading, COLOURS[index][0])
            robot = cls()
            robot._game = self
            robot.speed = 0
            robot.turning = 0
            self.bodies.append(Body(robot, index, (cls.name or cls.__name__)[:9]))
        self.tick = 0
        self.round = []
        self.screen = Screen(self) if sprites else None

    def think(self, body):
        robot = body.robot
        (robot.x, robot.y, robot.heading, robot.health, robot.gun, robot.bumped, robot.hurt, robot.ahead,
         robot.seen) = cwengine.sense(body.index)
        robot.tick = self.tick
        robot._fire = False
        try:
            robot.think()
        except Exception as e:
            body.broken = "%s: %s" % (type(e).__name__, e)
            cwengine.orders(body.index, 0, 0)
            return
        cwengine.orders(body.index, robot.speed, robot.turning)
        if robot._fire:
            cwengine.fire(body.index)

    def play(self, ticks, timing):
        if self.screen:
            self.screen.start()
        self.times = [0, 0, 0]      # centiseconds thinking, moving, and showing, when timing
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
            if self.screen:
                cwengine.show()
                if self.tick % 16 == 0:
                    self.screen.draw_scores()
            if timing:
                t3 = centiseconds()
                self.times[0] += t1 - t0
                self.times[1] += t2 - t1
                self.times[2] += t3 - t2
        if self.screen:
            self.screen.finish()
        return self.result()

    def result(self):
        for body in self.bodies:
            body.alive, body.health, body.shots, body.hits = cwengine.state(body.index)
        return sorted(self.bodies, key=lambda body: (body.alive, body.health), reverse=True)


class Screen:
    """The battle on the BBC Micro's screen, through the sprites module."""

    def __init__(self, game):
        self.game = game
        self.scores = None

    def start(self):
        beeb.mode(129)
        self.draw_arena()
        sprites.open()
        east, north_east = EAST, NORTH_EAST
        for facing in range(0, 8, 2):
            sprites.picture(facing, east)
            sprites.picture(facing + 1, north_east)
            east = sprites.turn(east)
            north_east = sprites.turn(north_east)
        for body in self.game.bodies:
            ink, contrast = COLOURS[body.index]
            sprites.colours(body.index, ink, contrast)
        sprites.area(CELL, CELL, (COLS - 1) * CELL - 2, (ROWS - 1) * CELL - 2)
        sprites.start()
        cwengine.display(True)
        self.draw_scores()

    def draw_arena(self):
        # Each cell is 2 by 2 characters of 8 by 8 pixels: bricks for a wall (red, with black mortar), and a red dot
        # at the corner of a floor cell
        bricks = []
        for y in range(16):
            row = 0
            for x in range(16):
                mortar = y % 4 == 3 or x % 8 == (7 if y % 8 < 4 else 3)
                row = row << 1 | mortar
            bricks.append(row)
        vdu = [23, 1, 0, 0, 0, 0, 0, 0, 0, 0]                  # no cursor
        for code, (top, left) in ((224, (0, 0)), (225, (0, 8)), (226, (8, 0)), (227, (8, 8))):
            vdu += [23, code] + [(bricks[top + i] >> (8 - left)) & 0xFF for i in range(8)]
        vdu += [23, 228, 0x80, 0, 0, 0, 0, 0, 0, 0]
        beeb.vdu(*vdu)
        for r in range(ROWS):
            for half in (0, 1):
                line = [31, 0, r * 2 + half]
                colour = None
                for c in range(COLS):
                    wall = self.game.walls[r * COLS + c]
                    if wall != colour:
                        line += [17, 0, 17, 129] if wall else [17, 1, 17, 128]
                        colour = wall
                    if wall:
                        line += [224 + half * 2, 225 + half * 2]
                    else:
                        line += [228 if half == 0 else 32, 32]
                beeb.vdu(*line)
        beeb.vdu(17, 128, 28, 0, 31, 39, 28, 12)              # the text window below, cleared

    def draw_scores(self):
        scores = [cwengine.state(body.index)[:2] for body in self.game.bodies]
        if scores == self.scores:
            return
        self.scores = scores
        out = [30]
        for body in self.game.bodies:
            ink, contrast = COLOURS[body.index]
            alive, health = scores[body.index]
            out += [31, (body.index // 4) * 20, body.index % 4, 17, ink]
            text = "%-9s %3d %s" % (body.name, health, "  " if alive else "x ")
            out += [ord(ch) for ch in text]
        beeb.vdu(*out)

    def finish(self):
        self.draw_scores()
        cwengine.display(False)
        sprites.stop()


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
        elif args[i] == "-t":
            ticks = int(args[i + 1])
            i += 2
        elif args[i] == "-T":
            timing = True
            i += 1
        else:
            classes += load(args[i])
            i += 1
    if not 2 <= len(classes) <= 8:
        print("classwar: name 2 to 8 robots")
        return
    loaded = centiseconds()
    game = Game(classes, arena, seed)
    begun = centiseconds()
    ranked = game.play(ticks, timing)
    ended = centiseconds()
    print("%s, seed %d: %d ticks" % (arena, seed, game.tick))
    if timing:
        print("cs: robots loaded %d, game made %d, battle %d: thinking %d, moving %d, showing %d" % (
            loaded - started, begun - loaded, ended - begun, game.times[0], game.times[1], game.times[2]))
    elif beeb:
        print("%d ticks a second" % (game.tick * 100 // max(1, ended - begun)))
    for body in ranked:
        note = " (%s)" % body.broken if body.broken else ""
        print("%-9s health %3d, %d shots, %d hits%s" % (body.name, body.health, body.shots, body.hits, note))
    if cwengine.alive() == 1:
        print("%s wins" % ranked[0].name)


main(sys.argv[1:])
