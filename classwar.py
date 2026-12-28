# Class Warfare: robots written as Python classes fight in an arena. The game runs on the 32016, in MicroPython on
# Panos; the BBC Micro's 6502 draws it, through the sprites module, at 25 frames a second.
#
#     classwar                                             the splash screen, then the game, as below (classwar-cmd)
#     micropy classwar-mpy                                 choose robots from the directory robots beside the game
#     micropy classwar-mpy mine                            choose robots from the directory mine
#     micropy classwar-mpy robots.spinner-py tracker-py    these robots, one each time a file is named; one will do
#     micropy classwar-mpy +a citadel +s 7 ...             in the arena citadel (arenas.citadel-arn), the first round with
#                                                          the random seed 7; choosing, LEFT and RIGHT change it
#     micropy classwar-mpy +m 2:30 ...                     rounds of at most 2 minutes 30 seconds (or +m 2: 2 minutes)
#     micropy classwar-mpy +t 100 +T ...                   at most 100 ticks, timing the game's parts
#     micropy classwar-mpy +b ...                          one round, then back to Panos without waiting for a key
#     micropy classwar-mpy +n ...                          no Ministry of Engagement: robots may sit still unbombed
#
# Choosing, UP and DOWN move, SPACE takes a robot or leaves it out, LEFT and RIGHT change the arena, RETURN starts the
# round, and ESCAPE goes back to Panos, to edit a robot. Q turns the sound off and on, choosing or in a round. In a
# round ESCAPE stops it. The results stay in the arena until a key: then back to
# choosing, as chosen before; or, with robots named, SPACE fights again and ESCAPE goes back to Panos.
#
# Panos takes words starting with - as options of its own, so on Panos the game's options start with +; on
# other systems - does too. classwar-py is the game's source, and classwar-mpy the same compiled, which starts
# sooner.
#
# Without the sprites module (as in MicroPython on the host) one round runs without drawing, and only the result is
# printed: a directory gives its first six robots. See docs/robots.md for how to write a robot.

import gc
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

# The score: each hit landed, each robot destroyed (by its shells: the Ministry's bombs score for no one), and
# surviving, and being the last left. The highest wins.
POINTS_HIT = 10
POINTS_KILL = 50
POINTS_ALIVE = 25
POINTS_LAST = 50
LINGER = 300                    # centiseconds the round goes on, on the screen, once one robot is left

# The Ministry of Engagement, in cwengine: its notice in the panel's rows 27 to 29, where the arena's name is
MINISTRY_WARNING = 1
MINISTRY_BOMBING = 2

# Arenas are files, in the directory arenas beside the game: see Arena, and arenas/bloc.arn.
DEFAULT_ARENA = "bloc"

# The screen's colours: black, and three for the robots, the walls' rims in the third. Robot n has colour
# 1 + n % 3 and design n // 3 (the designs are in tools/tank-shapes.py); every tank's contrast, the ring round its
# turret and gun, is black. An arena can have its own, which the tanks take too.
PALETTE = (0, 1, 3, 6)          # black, red, yellow, cyan
WALL_COLOUR = 3
TEXT_COLOUR = 2                 # the words of choosing and of the results

# Keys, with the cursor keys as codes (OSBYTE 4, 1) and ESCAPE as a key (OSBYTE 229, 1)
KEY_ESCAPE, KEY_RETURN, KEY_SPACE, KEY_LEFT, KEY_RIGHT, KEY_DOWN, KEY_UP = 27, 13, 32, 136, 137, 138, 139
KEYS_SOUND = (ord("Q"), ord("q"))       # sound on or off, in a round or choosing


# Each design facing north, as four characters (top left, top right, bottom left, bottom right) for the scores:
# tools/tank-shapes.py's pictures at hull and turret angle 16, the ink pixels, centred up and down
ICONS = (
    (1, 1, 3, 7, 15, 15, 13, 9, 128, 128, 192, 224, 240, 240, 176, 144,
     11, 11, 9, 12, 15, 15, 15, 0, 208, 208, 144, 48, 240, 240, 240, 0),
    (0, 0, 1, 1, 61, 61, 57, 59, 0, 0, 128, 128, 188, 188, 156, 220,
     59, 59, 59, 56, 63, 0, 0, 0, 220, 220, 220, 28, 252, 0, 0, 0),
)
ICON_CODE = 224                 # the icons' characters, 4 a design, made once the walls' are on the screen
LOGO_CODE = 255                 # the logo's character, made afresh for each cell of it
CURSOR_OFF = [23, 1, 0, 0, 0, 0, 0, 0, 0, 0]           # VDU 23,1,0: no text cursor


def logo_inks(palette):
    """The logical colours of the logo's CLASS, its WARFARE and its shadow (None for none) in an arena's PALETTE:
    WARFARE red if the palette has it, else magenta, else colour 2; the shadow black, if black isn't the floor"""
    warfare = 2
    for actual in (5, 1):
        for logical in (1, 2):
            if palette[logical] == actual:
                warfare = logical
    shadow = None
    for logical in (1, 2, 3):
        if palette[logical] == 0:
            shadow = logical
    return 3, warfare, shadow


def colours(index):
    """Robot INDEX's design, ink and contrast"""
    return index // 3, 1 + index % 3, 0



class Robot:
    """What a robot is given. Subclass it, and give it a think(self) method; see docs/robots.md."""

    name = None
    warning = None

    def think(self):
        pass

    def fire(self):
        """Fire a bullet the way the turret faces, if the gun is ready (self.gun is 0)."""
        self._fire = True

    def threatened(self):
        """Whether the Ministry of Engagement's bombs may reach this robot where it is: see self.warning."""
        if self.warning is None:
            return False
        x, y, radius, ticks = self.warning
        return (self.x - x) * (self.x - x) + (self.y - y) * (self.y - y) <= radius * radius

    def escape(self):
        """Orders to drive on out of the Ministry's zone: straight ahead, turning at walls."""
        self.speed = 3
        self.turning = 8 if self.ahead < 20 or self.bumped else 0

    def wall(self, x, y):
        """Whether there is a wall at the pixel (x, y) of the arena."""
        c = x // CELL
        r = y // CELL
        return not (0 <= c < COLS and 0 <= r < ROWS) or self._game.walls[r * COLS + c] != 0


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


GRID = "#. 123456"               # the characters of an arena's rows


class Arena:
    """An arena, from its file, such as arenas.bloc-arn on Panos or arenas/bloc.arn elsewhere: lines of notes;
    'name' and words, for the scores' side; 'palette' and the four colours it uses (0 to 7, as VDU 19), the floor's
    first; and 32 rows of 32 cells, # a wall, . or a space open, 1 to 6 where robots start, their middles at the
    cell's middle. A round uses the first starts, as many as it has robots, one more if that is odd, and gives them
    out at random: in pairs a half turn apart (1 and 2, 3 and 4, 5 and 6) starting is fair; or an arena can be unfair,
    its first starts the best placed. The cells round the edge must be walls. Its picture, if it has one, is the file
    of the same name with type art: see tools/make-arena.py."""

    def __init__(self, filename):
        self.filename = filename
        self.name = robot_name(filename)
        self.palette = PALETTE
        try:
            text = open(filename).read()
        except OSError:
            raise ValueError("can't read %s" % filename)
        rows = []
        for line in text.split("\n"):
            line = line.rstrip()
            words = line.split()
            if len(line) == COLS and not line.strip(GRID):     # in C: a cell at a time takes seconds here
                rows.append(line)
            elif words and words[0] == "name":
                self.name = line[4:].strip()
            elif words and words[0] == "palette":
                try:
                    self.palette = tuple(int(word) for word in words[1:])
                except ValueError:
                    self.palette = ()
                if len(self.palette) != 4:
                    raise ValueError("%s: palette needs four colours" % filename)
        if len(rows) != ROWS:
            raise ValueError("%s: %d rows of %d cells, not %d" % (filename, len(rows), COLS, ROWS))
        grid = "".join(rows)
        if rows[0] != "#" * COLS or rows[-1] != "#" * COLS or \
                any(row[0] != "#" or row[-1] != "#" for row in rows):
            raise ValueError("%s: the edge isn't all walls" % filename)
        self.starts = []
        for digit in "123456":
            i = grid.find(digit)
            if i < 0:
                break
            self.starts.append(((i % COLS) * CELL + CELL // 2, (i // COLS) * CELL + CELL // 2))
            grid = grid.replace(digit, ".")
        self.walls = grid.replace(".", "\0").replace(" ", "\0").encode()    # not 0 for a wall
        self.picture_filename = filename[:-3] + "art"
        self.music_filename = filename[:-3] + "mus"

    def picture(self):
        """Its picture's file, as tools/make-arena.py makes it, open; or None"""
        try:
            return open(self.picture_filename, "rb")
        except OSError:
            return None

    def music(self):
        """Its music's file, as tools/make-music.py makes it, open; or None"""
        try:
            return open(self.music_filename, "rb")
        except OSError:
            return None


class Game:
    def __init__(self, classes, arena, seed, screen=None, ministry=True):
        self.random = Random(seed)
        self.seed = seed
        self.arena = arena
        self.arena_name = arena.name
        self.walls = arena.walls
        if len(classes) > len(arena.starts):
            raise ValueError("%s has starts for %d robots" % (arena.name, len(arena.starts)))
        cwengine.reset(self.walls, seed, ministry)
        size = COLS * CELL
        starts = arena.starts[:(len(classes) + 1) & ~1]   # the first pairs: as many as the robots, or one more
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
         robot.ahead, robot.seen, robot.warning) = cwengine.sense(body.index)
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
        # Each tick's centiseconds, to 255: in all, thinking and showing, three bytes a tick, in pieces of 256 ticks:
        # nothing left in the heap a tick to split it, and no one large piece of it wanted
        self.ticks = []
        self.timed = 0
        self.heap = [gc.mem_free(), 0] if timing else None      # free at the start and the end
        self.begun = centiseconds()
        state = cwengine.state
        ministry = cwengine.ministry
        notice = 0
        last = 1 if len(self.bodies) > 1 else 0     # one robot alone runs until the time is up, for trying it
        ranked = None
        while self.tick < ticks:
            if ranked is None and cwengine.alive() <= last:
                # Decided: the results as they stand, and on the screen a few seconds more of the survivor alone,
                # and the last explosion
                ranked = self.result()
                ended_tick, ended = self.tick, centiseconds()
                if not self.screen:
                    break
                linger_until = centiseconds() + LINGER
            if ranked is not None and centiseconds() >= linger_until:
                break
            if not self.round:
                self.round = [body for body in self.bodies if state(body.index)[0]]
                self.random.shuffle(self.round)
            body = self.round.pop() if self.round else None
            t0 = centiseconds() if timing else 0
            if body and not body.broken and state(body.index)[0]:
                self.think(body)
            t1 = centiseconds() if timing else 0
            cwengine.step()
            t2 = centiseconds() if timing else 0
            self.tick += 1
            if self.screen:
                if not cwengine.show():                 # the host shows the tick, and health as it changes
                    break                               # the time up
                if ministry() != notice:
                    notice = ministry()
                    self.screen.notice(notice, self)
                key = beeb.inkey(0)
                if key == KEY_ESCAPE:
                    self.stopped = ranked is None       # not if the round was already decided
                    break
                if key in KEYS_SOUND:
                    self.screen.toggle_sound()
            if timing:
                t3 = centiseconds()
                self.times[0] += t1 - t0
                self.times[1] += t2 - t1
                self.times[2] += t3 - t2
                if not self.timed & 255:
                    self.ticks.append(bytearray(3 * 256))
                piece, i = self.ticks[-1], 3 * (self.timed & 255)
                piece[i] = min(255, t3 - t0)
                piece[i + 1] = min(255, t1 - t0)
                piece[i + 2] = min(255, t3 - t2)
                self.timed += 1
        self.ended = centiseconds()
        if timing:
            self.heap[1] = gc.mem_free()
        if self.screen:
            self.screen.finish()
        if ranked is None:
            return self.result()
        self.tick, self.ended = ended_tick, ended
        return ranked

    def result(self):
        for body in self.bodies:
            body.alive, body.health, body.shots, body.hits, body.kills, body.bombed = cwengine.state(body.index)
        self.operations = cwengine.ministry() // 256
        alive = sum(1 for body in self.bodies if body.alive)
        for body in self.bodies:
            body.points = body.hits * POINTS_HIT + body.kills * POINTS_KILL
            if body.alive:
                body.points += POINTS_ALIVE + (POINTS_LAST if alive == 1 and len(self.bodies) > 1 else 0)
        return sorted(self.bodies, key=lambda body: (body.points, body.alive, body.health), reverse=True)


def winner(ranked):
    """The robot with the most points, or None if two share them"""
    if len(ranked) > 1 and ranked[0].points > ranked[1].points:
        return ranked[0]
    return None


def centred(words, width=8):
    return ("%" + "-%ds" % width) % (" " * ((width - len(words)) // 2) + words)


class Screen:
    """The game on the BBC Micro's screen, through the beeb and sprites modules, in MODE 1 with shadow memory: the
    arena on the left, 256 pixels square, text columns 0 to 31, where robots are chosen, rounds fought and results
    shown; and the scores on the right, in columns 32 to 39. Open from the first choice to the end of the game."""

    def __init__(self):
        self.mode = None
        self.status = None
        self.game = None
        self.sound = True
        self.music_loaded = None        # the arena's file whose music is in the host's sideways RAM
        self.music = False              # whether the round has music
        self.piece = bytearray(512)     # pictures and music read through it, a piece at a time: little garbage

    def open(self):
        # VDU 6 first: the splash screen (classwar-cmd) leaves the VDU drivers off, so that Panos's words don't
        # write over it while MicroPython starts
        beeb.vdu(6)
        self.mode = beeb.mode()
        beeb.osbyte(229, 1)             # ESCAPE as a key
        beeb.osbyte(4, 1)               # the cursor keys as codes
        beeb.osbyte(15, 1)              # and none typed before
        beeb.mode(129)
        beeb.vdu(*CURSOR_OFF)
        self.palette(PALETTE)
        sprites.open()
        sprites.sound(self.sound)
        try:
            with open("logo-dat" if os.sep == "." else "art/logo.dat", "rb") as logo:
                self.logo = logo.read()             # tools/make-logo.py's cells
        except OSError:
            self.logo = None

    def toggle_sound(self):
        self.sound = not self.sound
        sprites.sound(self.sound)
        if self.music:
            sprites.music_play(self.sound)

    def palette(self, colours):
        out = []
        for logical, actual in enumerate(colours):
            out += [19, logical, actual, 0, 0, 0]
        beeb.vdu(*out)

    def close(self):
        sprites.stop()                  # and with the tanks, their engines, if a round was cut short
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

    def draw_side(self, names, arena):
        """The title, and each robot's name, and its tank as it looks facing north, by where the host will draw its
        health (see the host's scores in host/sprites.asm): the host draws what changes; and the arena's name"""
        self.clear(32, 0, 39, 31)
        out = []
        for design, icon in enumerate(ICONS):
            for i in range(4):
                out += [23, ICON_CODE + design * 4 + i] + list(icon[i * 8:i * 8 + 8])
        out += self.logo_vdu(arena.palette)
        for index, name in enumerate(names):
            design, ink, contrast = colours(index)
            code = ICON_CODE + design * 4
            row = 4 + index * 4
            out += [17, ink, 31, 32, row] + [ord(ch) for ch in "%-7s" % name[:7]]   # the host puts an x in the 8th
            out += [31, 32, row + 1, code, code + 1, 31, 32, row + 2, code + 2, code + 3]
        out += [17, WALL_COLOUR]
        for row, words in enumerate(name_lines(arena.name, 8)[:2]):
            out += [31, 32 + (8 - len(words)) // 2, 27 + row] + [ord(ch) for ch in words]
        beeb.vdu(*out)

    def logo_vdu(self, palette):
        """The logo at the top of the panel, as VDU codes: tools/make-logo.py's cells, each as a character plotted
        at the graphics cursor in its role's colour, the floor showing through; or the words, without them"""
        if not self.logo:
            out = [17, WALL_COLOUR]
            for row, words in ((1, " CLASS"), (2, "WARFARE")):
                out += [31, 32, row] + [ord(ch) for ch in words]
            return out
        inks = logo_inks(palette)
        out, ink = [5], None
        logo = self.logo
        for i in range(0, len(logo) - 10, 11):
            colour = inks[logo[i]]
            if colour is None:
                continue
            if colour != ink:
                ink = colour
                out += [18, 0, ink]
            x, y = (32 + logo[i + 1]) * 32, 1023 - logo[i + 2] * 32
            out += [23, LOGO_CODE] + list(logo[i + 3:i + 11])
            out += [25, 4, x & 255, x >> 8, y & 255, y >> 8, LOGO_CODE]
        return out + [4] + CURSOR_OFF   # VDU 4 turns the text cursor back on

    def choose(self, names, chosen, arenas, arena, message=None):
        """Robots chosen from NAMES with the keys, as indexes in the order taken, CHOSEN to start with, and an arena
        from ARENAS (Arena or a message why it can't be read, each), index ARENA to start with: (chosen, arena);
        or None for ESCAPE. MESSAGE, if any, is shown at the top."""
        chosen = list(chosen)
        top_row, shown = 4, 18
        state = {"cursor": 0, "first": 0, "arena": arena}
        self.clear(0, 0, 31, 31)
        self.text(1, 1, WALL_COLOUR, "Choose the robots")
        self.text(1, 26, TEXT_COLOUR, "UP, DOWN   choose")
        self.text(1, 27, TEXT_COLOUR, "SPACE      take or leave out")
        self.text(1, 28, TEXT_COLOUR, "LEFT,RIGHT the arena")
        self.text(1, 29, TEXT_COLOUR, "RETURN     fight")
        self.text(1, 30, TEXT_COLOUR, "ESCAPE     back to Panos")

        def sound_line():
            self.text(1, 31, TEXT_COLOUR, "Q          sound %s" % ("on" if self.sound else "off"), 30)

        def current():
            return arenas[state["arena"]]

        def side():
            if isinstance(current(), Arena):
                self.draw_side([names[i] for i in chosen], current())

        def show_arena():
            here = current()
            if isinstance(here, Arena):
                self.palette(here.palette)
                self.text(1, 23, WALL_COLOUR, "Arena:  < %s >" % here.name[:18], 30)
                say("")
            else:
                self.text(1, 23, WALL_COLOUR, "Arena:  < ? >", 30)
                say(here)
            side()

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

        lines()
        show_arena()
        sound_line()
        say(message or "")
        while True:
            key = self.key()
            cursor = state["cursor"]
            if key == KEY_ESCAPE:
                return None
            if key == KEY_RETURN:
                if not isinstance(current(), Arena):
                    say("Choose an arena that works")
                elif len(chosen) > len(current().starts):
                    say("Room for %d robots here" % len(current().starts))
                elif chosen:
                    return chosen, state["arena"]
                else:
                    say("Take a robot first, with SPACE")
            elif key in KEYS_SOUND:
                self.toggle_sound()
                sound_line()
            elif key in (KEY_LEFT, KEY_RIGHT):
                state["arena"] = (state["arena"] + (1 if key == KEY_RIGHT else -1)) % len(arenas)
                show_arena()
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
                side()

    def start(self, game, seconds):
        self.game = game
        self.clear(0, 0, 31, 31)
        self.palette(game.arena.palette)
        self.draw_arena(game.arena)
        self.draw_side([body.name for body in game.bodies], game.arena)
        for body in game.bodies:
            sprites.tank(body.index, *colours(body.index))
        sprites.area(CELL, CELL, (COLS - 1) * CELL - 2, (ROWS - 1) * CELL - 2)
        self.music = self.load_music(game.arena)
        gc.collect()                    # now, while the arena is drawn, rather than in the round: it takes seconds
        sprites.start()
        if self.music and self.sound:
            sprites.music_play(True)
        cwengine.display(True, seconds)
        beeb.osbyte(15, 1)              # no key typed while it was made ready

    def notice(self, phase_robot, game):
        """The Ministry's notice in the panel, rows 27 to 29, for cwengine.ministry()'s PHASE_ROBOT; or, with none,
        the arena's name back"""
        phase, index = phase_robot // 16 % 16, phase_robot % 16
        if phase:
            body = game.bodies[index]
            sprites.text(32, 27, WALL_COLOUR, "MINISTRY")
            sprites.text(32, 28, colours(index)[1], centred(body.name[:8]))
            sprites.text(32, 29, TEXT_COLOUR, centred("ENGAGE!") if phase == MINISTRY_WARNING else "BOMBING!")
        else:
            lines = name_lines(game.arena.name, 8)[:2]
            for row in range(2):
                sprites.text(32, 27 + row, WALL_COLOUR, centred(lines[row] if row < len(lines) else ""))
            sprites.text(32, 29, TEXT_COLOUR, " " * 8)

    def finish(self):
        cwengine.display(False)
        self.status = sprites.status()
        sprites.stop()                  # and the music
        self.music = False

    def load_music(self, arena):
        """Whether the arena has music, and the host can play it: put in a sideways RAM bank, a piece at a time, as
        the picture is, unless it is there already"""
        if self.music_loaded == arena.filename:
            return True
        music = arena.music()
        if not music:
            return False
        self.music_loaded = None
        offset = 0
        try:
            while True:
                n = music.readinto(self.piece)
                if not n:
                    break
                if not sprites.music(self.piece if n == len(self.piece) else self.piece[:n], offset):
                    return False        # no sideways RAM bank free: no music
                offset += n
        finally:
            music.close()
        self.music_loaded = arena.filename
        return True

    def results(self, ranked, again):
        """The results in the arena, each robot in its colour, until SPACE, RETURN or ESCAPE, which is given; AGAIN
        is lines that say what they do"""
        game = self.game
        beeb.vdu(*CURSOR_OFF)
        self.clear(0, 0, 31, 31)
        self.text(1, 1, WALL_COLOUR, "Stopped" if game.stopped else "Round over")
        self.text(1, 2, TEXT_COLOUR, ("%s, %d ticks" % (game.arena_name, game.tick))[:31])
        # 31 columns, a cell clear of the panel, each heading over the right of its figures
        self.text(0, 4, TEXT_COLOUR, "%-8s%5s%5s%6s%7s" % ("", "score", "hits", "kills", "health"))
        row = 5
        for body in ranked:
            ink = colours(body.index)[1]
            self.text(0, row, ink, "%-8s%5d%5d%6d%7s" % (body.name[:8], body.points, body.hits, body.kills,
                                                         body.health if body.alive else "out"))
            row += 1
            if body.broken:
                self.text(3, row, ink, body.broken[:28])
                row += 1
        best = winner(ranked)
        if best:
            self.text(1, row + 1, colours(best.index)[1], "%s wins" % best.name)
        elif len(ranked) > 1:
            self.text(1, row + 1, TEXT_COLOUR, "A draw")
        raids = game.operations
        if raids:
            self.text(1, row + 3, WALL_COLOUR, "The Ministry of Engagement")
            self.text(1, row + 4, WALL_COLOUR, "bombed %d zone%s" % (raids, "" if raids == 1 else "s"))
        for i, words in enumerate(again):
            self.text(1, 29 + i, TEXT_COLOUR, words)
        beeb.osbyte(15, 1)              # no key typed in the round
        while True:
            key = self.key()
            if key in (KEY_SPACE, KEY_RETURN, KEY_ESCAPE):
                return key

    def draw_arena(self, arena):
        # Its picture, put straight into the screen by the host while the sprites are stopped; or, if it has none,
        # its walls, rimmed where open, as characters from 224 up (cwengine.arena_vdu: made in C, as in Python on
        # the 32016 working out each cell took seconds)
        picture = arena.picture()
        if picture:
            # A piece at a time: by now the heap may have no room for the whole
            more = False
            while True:
                n = picture.readinto(self.piece)
                if not n:
                    break
                sprites.picture(self.piece if n == len(self.piece) else self.piece[:n], more)
                more = True
            picture.close()
        else:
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
    """A file's name without its directory or type: tracker for robots.tracker-py"""
    name = filename[filename.rfind(os.sep) + 1:]
    i = name.rfind("-" if os.sep == "." else ".")
    return name[:i] if i > 0 else name


def name_lines(words, width):
    """WORDS in lines of at most WIDTH characters, a longer word broken with a hyphen"""
    lines = []
    for word in words.split():
        if lines and len(lines[-1]) + 1 + len(word) <= width:
            lines[-1] += " " + word
            continue
        while len(word) > width:
            lines.append(word[:width - 1] + "-")
            word = word[width - 1:]
        lines.append(word)
    return lines


def arena_files(dirname):
    """The arenas' files in a directory, as robot_files"""
    suffix = "-arn" if os.sep == "." else ".arn"
    try:
        names = os.listdir(dirname)
    except (AttributeError, OSError):
        return []
    return sorted(dirname + os.sep + name for name in names if name.endswith(suffix))


def is_directory(name):
    try:
        return os.stat(name)[0] & 0o170000 == 0o040000
    except (AttributeError, OSError):
        return False


def beside_game(game_filename, dirname):
    """The directory DIRNAME beside the game's own file"""
    i = game_filename.rfind(os.sep)
    return game_filename[:i + 1] + dirname if i >= 0 else dirname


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
    arena_name = DEFAULT_ARENA
    seed = 1
    ticks = TICKS
    seconds = SECONDS
    timing = False
    once = False
    ministry = True
    names = []
    i = 0
    while i < len(args):
        # Panos takes words starting with - for options of its own, so options start with + as well
        if args[i][:1] == "+":
            args[i] = "-" + args[i][1:]
        if args[i] == "-a":
            arena_name = args[i + 1]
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
        elif args[i] == "-n":
            ministry = False
            i += 1
        else:
            names.append(args[i])
            i += 1

    # Robots named, or a directory to choose from: the one named, else robots beside the game
    game_filename = argv[0] if argv else ""
    dirname = None
    if not names:
        dirname = beside_game(game_filename, "robots")
    elif len(names) == 1 and is_directory(names[0]):
        dirname = names[0]
    filenames = names
    if dirname is not None:
        filenames = robot_files(dirname)
        if not filenames:
            print("classwar: no robots in %s" % dirname)
            return
    choosing = dirname is not None and sprites is not None and not once

    # The arenas, each an Arena, or why it can't be read; the one named first
    arenas_dirname = beside_game(game_filename, "arenas")
    arenas = []
    for filename in arena_files(arenas_dirname):
        try:
            arenas.append(Arena(filename))
        except ValueError as e:
            arenas.append(str(e))
    names_of_arenas = [arena.name.lower() if isinstance(arena, Arena) else "" for arena in arenas]
    files_of_arenas = [robot_name(filename) for filename in arena_files(arenas_dirname)]
    if arena_name in files_of_arenas:
        arena = files_of_arenas.index(arena_name)
    elif arena_name.lower() in names_of_arenas:
        arena = names_of_arenas.index(arena_name.lower())
    else:
        print("classwar: no arena %s in %s" % (arena_name, arenas_dirname))
        return
    if not isinstance(arenas[arena], Arena):
        print("classwar: %s" % arenas[arena])
        return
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
            game = Game(classes, arenas[arena], seed, screen, ministry)
            ranked = game.play(ticks, timing, seconds)
        except ValueError as e:
            print("classwar: %s" % e)
            return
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
                    choice = screen.choose(names, chosen, arenas, arena, message)
                    if choice is None:
                        break
                    chosen, arena = choice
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
                game = Game(classes, arenas[arena], seed + rounds, screen, ministry)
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
        print("heap free: %d at the start, %d at the end" % tuple(game.heap))
        print("cs: battle %d: thinking %d, moving %d, showing %d" % (
            game.ended - game.begun, game.times[0], game.times[1], game.times[2]))
        if game.timed:
            counts = [0] * 256
            longest = []                # the 8 longest: (cs, tick, thinking, showing)
            for k in range(game.timed):
                piece, i = game.ticks[k >> 8], 3 * (k & 255)
                cs = piece[i]
                counts[cs] += 1
                if len(longest) < 8 or cs > longest[-1][0]:
                    longest.append((cs, k + 1, piece[i + 1], piece[i + 2]))
                    longest.sort(reverse=True)
                    del longest[8:]
            seen, median = 0, 0
            while seen + counts[median] <= game.timed // 2:
                seen += counts[median]
                median += 1
            print("tick cs: median %d, longest %d" % (median, longest[0][0]))
            print("longest (cs, tick, thinking, showing):", longest)
        if screen and screen.status:
            status = screen.status
            print("host: %d fields, %d late, %d redraws deferred, longest field %d units of 256 us" % (
                status[0], status[2], status[7], status[6]))
    elif beeb:
        print("%d ticks a second" % (game.tick * 100 // max(1, game.ended - game.begun)))
    for body in ranked:
        note = " (%s)" % body.broken if body.broken else ""
        bombed = ", bombed %d" % body.bombed if body.bombed else ""
        print("%-9s %3d points: health %3d, %d shots, %d hits, %d kills%s%s" % (
            body.name, body.points, body.health, body.shots, body.hits, body.kills, bombed, note))
    best = winner(ranked)
    if best:
        print("%s wins" % best.name)
    elif len(ranked) > 1:
        print("a draw")
    if game.operations:
        print("the Ministry of Engagement bombed %d zone%s" % (game.operations, "" if game.operations == 1 else "s"))


main(sys.argv)
