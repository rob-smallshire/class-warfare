# Class Warfare: robots written as Python classes fight in an arena. The game runs on the 32016, in MicroPython on
# Panos; the BBC Micro's 6502 draws it, through the sprites module, at 25 frames a second.
#
#     classwar                                             the splash screen, then the game, as below (classwar-cmd)
#     micropy classwar-mpy                                 choose robots from the directory robots beside the game
#     micropy classwar-mpy mine                            choose robots from the directory mine
#     micropy classwar-mpy robots.spinner-py tracker-py    these robots, one each time a file is named; one will do
#     micropy classwar-mpy +a maze +s 7 ...                in the arena "maze", the first round with the random seed 7
#     micropy classwar-mpy +m 2:30 ...                     rounds of at most 2 minutes 30 seconds (or +m 2: 2 minutes)
#     micropy classwar-mpy +t 100 +T ...                   at most 100 ticks, timing the game's parts
#     micropy classwar-mpy +b ...                          one round, then back to Panos without waiting for a key
#
# Choosing, UP and DOWN move, SPACE takes a robot or leaves it out, RETURN starts the round, and ESCAPE goes back to
# Panos, to edit a robot. In a round ESCAPE stops it. The results stay in the arena until a key: then back to
# choosing, as chosen before; or, with robots named, SPACE fights again and ESCAPE goes back to Panos.
#
# Panos takes words starting with - as options of its own, so on Panos the game's options start with +; on
# other systems - does too. classwar-py is the game's source, and classwar-mpy the same compiled, which starts
# sooner.
#
# Without the sprites module (as in MicroPython on the host) one round runs without drawing, and only the result is
# printed: a directory gives its first six robots. See docs/robots.md for how to write a robot.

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
TEXT_COLOUR = 2                 # the words of choosing and of the results

# Keys, with the cursor keys as codes (OSBYTE 4, 1) and ESCAPE as a key (OSBYTE 229, 1)
KEY_ESCAPE, KEY_RETURN, KEY_SPACE, KEY_DOWN, KEY_UP = 27, 13, 32, 138, 139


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
    def __init__(self, classes, arena_name, seed, screen=None):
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
        self.screen = screen
        self.stopped = False        # by ESCAPE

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
            self.screen.start(self, seconds)
        self.times = [0, 0, 0]      # centiseconds thinking, moving, and showing, when timing
        self.ticks = []
        self.begun = centiseconds()
        state = cwengine.state
        last = 1 if len(self.bodies) > 1 else 0     # one robot alone runs until the time is up, for trying it
        while self.tick < ticks and cwengine.alive() > last:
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
                if not cwengine.show():                 # the host shows the tick, and health as it changes
                    break                               # the time up
                if beeb.inkey(0) == KEY_ESCAPE:
                    self.stopped = True
                    break
            if timing:
                t3 = centiseconds()
                self.times[0] += t1 - t0
                self.times[1] += t2 - t1
                self.times[2] += t3 - t2
                self.ticks.append((t3 - t0, self.tick, t1 - t0, t3 - t2))     # each tick's length
        self.ended = centiseconds()
        if self.screen:
            self.screen.finish()
        return self.result()

    def result(self):
        for body in self.bodies:
            body.alive, body.health, body.shots, body.hits = cwengine.state(body.index)
        return sorted(self.bodies, key=lambda body: (body.alive, body.health), reverse=True)


class Screen:
    """The game on the BBC Micro's screen, through the beeb and sprites modules, in MODE 1 with shadow memory: the
    arena on the left, 256 pixels square, text columns 0 to 31, where robots are chosen, rounds fought and results
    shown; and the scores on the right, in columns 32 to 39. Open from the first choice to the end of the game."""

    def __init__(self):
        self.mode = None
        self.status = None
        self.game = None

    def open(self):
        # VDU 6 first: the splash screen (classwar-cmd) leaves the VDU drivers off, so that Panos's words don't
        # write over it while MicroPython starts
        beeb.vdu(6)
        self.mode = beeb.mode()
        beeb.osbyte(229, 1)             # ESCAPE as a key
        beeb.osbyte(4, 1)               # the cursor keys as codes
        beeb.osbyte(15, 1)              # and none typed before
        beeb.mode(129)
        out = [23, 1, 0, 0, 0, 0, 0, 0, 0, 0]                 # no cursor
        for logical, actual in enumerate(PALETTE):
            out += [19, logical, actual, 0, 0, 0]
        beeb.vdu(*out)
        sprites.open()

    def close(self):
        beeb.osbyte(4, 0)
        beeb.osbyte(229, 0)
        beeb.osbyte(15, 1)
        beeb.mode(self.mode)

    def key(self):
        """The next key typed"""
        while True:
            key = beeb.inkey(30000)
            if key >= 0:
                return key

    def text(self, column, row, colour, words, width=0):
        """WORDS at COLUMN, ROW in COLOUR, padded with spaces to WIDTH"""
        beeb.vdu(17, colour, 31, column, row, words + " " * (width - len(words)))

    def clear(self, left, top, right, bottom):
        # A text window over the cells, cleared to black; then the whole screen again
        beeb.vdu(28, left, bottom, right, top, 17, 128, 12, 26)

    def draw_side(self, names):
        """The title, and each robot's name, and its tank as it looks facing north, by where the host will draw its
        health (see the host's scores in host/sprites.asm): the host draws what changes"""
        self.clear(32, 0, 39, 31)
        out = []
        for design, icon in enumerate(ICONS):
            for i in range(4):
                out += [23, ICON_CODE + design * 4 + i] + list(icon[i * 8:i * 8 + 8])
        out += [17, WALL_COLOUR]
        for row, words in ((1, " CLASS"), (2, "WARFARE")):
            out += [31, 32, row] + [ord(ch) for ch in words]
        for index, name in enumerate(names):
            design, ink, contrast = colours(index)
            code = ICON_CODE + design * 4
            row = 4 + index * 4
            out += [17, ink, 31, 32, row] + [ord(ch) for ch in "%-7s" % name[:7]]   # the host puts an x in the 8th
            out += [31, 32, row + 1, code, code + 1, 31, 32, row + 2, code + 2, code + 3]
        beeb.vdu(*out)

    def choose(self, names, chosen, message=None):
        """Robots chosen from NAMES with the keys, as indexes in the order taken, CHOSEN to start with; or None for
        ESCAPE. MESSAGE, if any, is shown at the top."""
        chosen = list(chosen)
        top_row, shown = 4, 22
        state = {"cursor": 0, "first": 0}
        self.clear(0, 0, 31, 31)
        self.text(1, 1, WALL_COLOUR, "Choose the robots")
        self.text(1, 27, TEXT_COLOUR, "UP, DOWN   choose")
        self.text(1, 28, TEXT_COLOUR, "SPACE      take or leave out")
        self.text(1, 29, TEXT_COLOUR, "RETURN     fight")
        self.text(1, 30, TEXT_COLOUR, "ESCAPE     back to Panos")

        def say(words):
            self.text(1, 2, 1, words[:30], 30)

        def line(i):
            first = state["first"]
            if not first <= i < first + shown:
                return
            taken = i in chosen
            ink = colours(chosen.index(i))[1] if taken else WALL_COLOUR
            if i == state["cursor"]:
                beeb.vdu(17, 128 + ink)
                ink = 0
            self.text(1, top_row + i - first, ink, ("* " if taken else "  ") + names[i][:28], 30)
            beeb.vdu(17, 128)

        def lines():
            for row in range(shown):
                i = state["first"] + row
                if i < len(names):
                    line(i)
                else:
                    self.text(1, top_row + row, 0, "", 30)

        say(message or "")
        lines()
        self.draw_side([names[i] for i in chosen])
        while True:
            key = self.key()
            cursor = state["cursor"]
            if key == KEY_ESCAPE:
                return None
            if key == KEY_RETURN:
                if chosen:
                    return chosen
                say("Take a robot first, with SPACE")
            elif key in (KEY_UP, KEY_DOWN) and names:
                state["cursor"] = new = max(0, min(len(names) - 1, cursor + (1 if key == KEY_DOWN else -1)))
                if new < state["first"]:
                    state["first"] = new
                    lines()
                elif new >= state["first"] + shown:
                    state["first"] = new - shown + 1
                    lines()
                else:
                    line(cursor)
                    line(new)
            elif key == KEY_SPACE and names:
                if cursor in chosen:
                    chosen.remove(cursor)
                    lines()             # those taken after it change colour
                elif len(chosen) < MAX_ROBOTS:
                    chosen.append(cursor)
                    line(cursor)
                else:
                    say("At most %d robots" % MAX_ROBOTS)
                    continue
                say("")
                self.draw_side([names[i] for i in chosen])

    def start(self, game, seconds):
        self.game = game
        self.clear(0, 0, 31, 31)
        self.draw_arena()
        self.draw_side([body.name for body in game.bodies])
        for body in game.bodies:
            sprites.tank(body.index, *colours(body.index))
        sprites.area(CELL, CELL, (COLS - 1) * CELL - 2, (ROWS - 1) * CELL - 2)
        sprites.start()
        cwengine.display(True, seconds)
        beeb.osbyte(15, 1)              # no key typed while it was made ready

    def finish(self):
        cwengine.display(False)
        self.status = sprites.status()
        sprites.stop()

    def results(self, ranked, again):
        """The results in the arena, each robot in its colour, until SPACE, RETURN or ESCAPE, which is given; AGAIN
        is lines that say what they do"""
        game = self.game
        self.clear(0, 0, 31, 31)
        self.text(1, 1, WALL_COLOUR, "Stopped" if game.stopped else "Round over")
        self.text(1, 2, TEXT_COLOUR, "%s, %d ticks" % (game.arena_name, game.tick))
        self.text(1, 4, TEXT_COLOUR, "          health shots hits")
        row = 5
        for body in ranked:
            ink = colours(body.index)[1]
            self.text(1, row, ink, "%-9s %6d %5d %4d" % (body.name[:9], body.health, body.shots, body.hits))
            row += 1
            if body.broken:
                self.text(3, row, ink, body.broken[:28])
                row += 1
        alive = [body for body in ranked if body.alive]
        if len(alive) == 1 and len(ranked) > 1:
            self.text(1, row + 1, colours(alive[0].index)[1], "%s wins" % alive[0].name)
        for i, words in enumerate(again):
            self.text(1, 29 + i, TEXT_COLOUR, words)
        beeb.osbyte(15, 1)              # no key typed in the round
        while True:
            key = self.key()
            if key in (KEY_SPACE, KEY_RETURN, KEY_ESCAPE):
                return key

    def draw_arena(self):
        # The walls, rimmed where open, as characters from 224 up (cwengine.arena_vdu): made in C, as in Python on
        # the 32016 working out each cell took seconds
        beeb.vdu(cwengine.arena_vdu(224, WALL_COLOUR))


def robot_files(dirname):
    """The robots' files in a directory, such as robots.tracker-py on Panos (whose types follow a -) or
    robots/tracker.py elsewhere; none if the directory can't be read, or this MicroPython's os has no listdir"""
    suffix = "-py" if os.sep == "." else ".py"
    try:
        names = os.listdir(dirname)
    except (AttributeError, OSError):
        return []
    return sorted(dirname + os.sep + name for name in names if name.endswith(suffix))


def robot_name(filename):
    """A robot file's name without its directory or type: tracker for robots.tracker-py"""
    name = filename[filename.rfind(os.sep) + 1:]
    return name[:-3] if name[-3:] in ("-py", ".py") else name


def is_directory(name):
    try:
        return os.stat(name)[0] & 0o170000 == 0o040000
    except (AttributeError, OSError):
        return False


def robots_dirname(game_filename):
    """The directory robots beside the game's own file"""
    i = game_filename.rfind(os.sep)
    return game_filename[:i + 1] + "robots" if i >= 0 else "robots"


def load(filename):
    """The Robot subclasses that a file defines."""
    try:
        source = open(filename).read()
    except OSError:
        raise ValueError("can't read %s" % filename)
    namespace = {"Robot": Robot, "__name__": filename}
    exec(source, namespace)
    found = [value for value in namespace.values()
             if isinstance(value, type) and issubclass(value, Robot) and value is not Robot]
    if not found:
        raise ValueError("%s defines no Robot" % filename)
    return found


def main(argv):
    args = argv[1:]
    arena = "pillars"
    seed = 1
    ticks = TICKS
    seconds = SECONDS
    timing = False
    once = False
    names = []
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
        elif args[i] == "-b":
            once = True
            i += 1
        else:
            names.append(args[i])
            i += 1

    # Robots named, or a directory to choose from: the one named, else robots beside the game
    dirname = None
    if not names:
        dirname = robots_dirname(argv[0] if argv else "")
    elif len(names) == 1 and is_directory(names[0]):
        dirname = names[0]
    filenames = names
    if dirname is not None:
        filenames = robot_files(dirname)
        if not filenames:
            print("classwar: no robots in %s" % dirname)
            return
    choosing = dirname is not None and sprites is not None and not once
    if not choosing:
        filenames = filenames[:MAX_ROBOTS] if dirname is not None else filenames
    loaded = {}

    def classes_of(files):
        classes = []
        for filename in files:
            if filename not in loaded:
                loaded[filename] = load(filename)
            classes += loaded[filename]
        if len(classes) > MAX_ROBOTS:
            raise ValueError("at most %d robots" % MAX_ROBOTS)
        return classes

    screen = None
    game = ranked = None
    if sprites is None or once:
        try:
            classes = classes_of(filenames)
        except ValueError as e:
            print("classwar: %s" % e)
            return
        if not classes:
            print("classwar: name the robots' files, or a directory of them")
            return
        if sprites is not None:
            screen = Screen()
            screen.open()
        try:
            game = Game(classes, arena, seed, screen)
            ranked = game.play(ticks, timing, seconds)
        finally:
            if screen:
                screen.close()
    else:
        screen = Screen()
        screen.open()
        try:
            chosen = list(range(min(len(filenames), MAX_ROBOTS))) if choosing else None
            names = [robot_name(filename) for filename in filenames]
            message = None
            rounds = 0
            while True:
                files = filenames
                if choosing:
                    chosen = screen.choose(names, chosen, message)
                    if chosen is None:
                        break
                    files = [filenames[i] for i in chosen]
                    message = None
                if any(filename not in loaded for filename in files):
                    screen.text(1, 2, TEXT_COLOUR, "Reading the robots...", 30)   # MicroPython compiles each
                try:
                    classes = classes_of(files)
                except Exception as e:
                    if not choosing:
                        raise
                    message = "%s: %s" % (type(e).__name__, e)
                    continue
                game = Game(classes, arena, seed + rounds, screen)
                ranked = game.play(ticks, timing, seconds)
                rounds += 1
                again = ["SPACE      choose again"] if choosing else \
                    ["SPACE      fight again", "ESCAPE     back to Panos"]
                key = screen.results(ranked, again)
                if key == KEY_ESCAPE and not choosing:
                    break
        finally:
            screen.close()
    if game is None:
        return

    # The last round's results, for the record
    print("%s, seed %d: %d ticks%s" % (game.arena_name, game.seed, game.tick, ", stopped" if game.stopped else ""))
    if timing:
        print("cs: battle %d: thinking %d, moving %d, showing %d" % (
            game.ended - game.begun, game.times[0], game.times[1], game.times[2]))
        lengths = sorted(t[0] for t in game.ticks)
        if lengths:
            print("tick cs: median %d, longest %d" % (lengths[len(lengths) // 2], lengths[-1]))
            print("longest (cs, tick, thinking, showing):", sorted(game.ticks, reverse=True)[:8])
        if screen and screen.status:
            status = screen.status
            print("host: %d fields, %d late, %d redraws deferred, longest field %d units of 256 us" % (
                status[0], status[2], status[7], status[6]))
    elif beeb:
        print("%d ticks a second" % (game.tick * 100 // max(1, game.ended - game.begun)))
    for body in ranked:
        note = " (%s)" % body.broken if body.broken else ""
        print("%-9s health %3d, %d shots, %d hits%s" % (body.name, body.health, body.shots, body.hits, note))
    alive = [body for body in ranked if body.alive]
    if len(alive) == 1 and len(ranked) > 1:
        print("%s wins" % alive[0].name)


main(sys.argv)
