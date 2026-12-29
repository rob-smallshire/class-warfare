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
#     micropy classwar-mpy +L ...                          a league of every robot named or in the directory, any
#                                                          number, season after season (+b: one); +R 20: 20 rounds
#     micropy classwar-mpy +K +r 3 ...                     a knockout tournament, in heats of 3 (+r: robots a round)
#
# Choosing, UP and DOWN move, SPACE takes a robot or leaves it out, LEFT and RIGHT change the arena, RETURN starts the
# round, L or T sets up a league or a tournament of those taken (any number), and ESCAPE goes back to Panos, to edit a
# robot. Q turns the sound off and on, choosing or in a round. In a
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

VERSION = "2026.1"              # bump-my-version keeps it: see .bumpversion.toml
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
# When the time is up, the robots stop, and may not fire; the bullets flying fly on, and may still hit. Once the last is
# gone, and at least TIME_UP_PAUSE centiseconds after the buzzer, the round winds down, for WIND_DOWN, and ends.
TIME_UP_PAUSE = 250
WIND_DOWN = 280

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
RULE_COLOUR = 1                 # the frames round the parts of a screen, and what it says to the player
# The game's font, characters 32 to 126 as VDU 23 codes that define them: ZX Eurostile Wider, by DamienG
# (https://damieng.com/zx-origins), of his ZX Origins collection, free for use in games; not under the game's licence
# (see LICENSE). Screen.open defines them, and Screen.close puts back the MOS's own
FONT = (
    b"\x17\x20\x00\x00\x00\x00\x00\x00\x00\x00\x17\x21\x18\x18\x18\x18\x00\x18\x18\x00\x17\x22\x6c\x6c\x48"
    b"\x00\x00\x00\x00\x00\x17\x23\x36\x36\x7f\x36\xfe\x6c\x6c\x00\x17\x24\x7c\xd6\xd0\x7c\x16\xd6\x7c\x00"
    b"\x17\x25\x70\xda\xdc\x78\x1e\x3b\x5b\x0e\x17\x26\x78\xcc\xc0\x76\xdc\xcc\x76\x00\x17\x27\x30\x30\x20"
    b"\x00\x00\x00\x00\x00\x17\x28\x18\x30\x30\x30\x30\x30\x18\x00\x17\x29\x30\x18\x18\x18\x18\x18\x30\x00"
    b"\x17\x2a\x00\x24\x18\x66\x18\x24\x00\x00\x17\x2b\x00\x18\x18\x7e\x18\x18\x00\x00\x17\x2c\x00\x00\x00"
    b"\x00\x00\x18\x18\x10\x17\x2d\x00\x00\x00\xfe\x00\x00\x00\x00\x17\x2e\x00\x00\x00\x00\x00\x18\x18\x00"
    b"\x17\x2f\x02\x06\x0c\x18\x30\x60\x40\x00\x17\x30\x7c\xc6\xc6\xc6\xc6\xc6\x7c\x00\x17\x31\x1c\x3c\x6c"
    b"\x0c\x0c\x0c\x0c\x00\x17\x32\x7c\xc6\x06\x1c\x70\xc0\xfe\x00\x17\x33\x7c\xc6\x06\x1c\x06\xc6\x7c\x00"
    b"\x17\x34\x0c\x1c\x3c\x6c\xcc\xfe\x0c\x00\x17\x35\xfe\xc0\xfc\xc6\x06\xc6\x7c\x00\x17\x36\x7c\xc6\xc0"
    b"\xfc\xc6\xc6\x7c\x00\x17\x37\xfe\x06\x0c\x18\x30\x60\xc0\x00\x17\x38\x7c\xc6\xc6\x7c\xc6\xc6\x7c\x00"
    b"\x17\x39\x7c\xc6\xc6\x7e\x06\xc6\x7c\x00\x17\x3a\x00\x18\x18\x00\x00\x18\x18\x00\x17\x3b\x00\x18\x18"
    b"\x00\x00\x18\x18\x10\x17\x3c\x00\x0e\x38\xe0\x38\x0e\x00\x00\x17\x3d\x00\x00\x7e\x00\x7e\x00\x00\x00"
    b"\x17\x3e\x00\xe0\x38\x0e\x38\xe0\x00\x00\x17\x3f\x7c\xc6\x06\x1c\x00\x18\x18\x00\x17\x40\x3c\x42\x9d"
    b"\xb5\xb5\x9a\x40\x3e\x17\x41\x38\x38\x6c\x6c\x7c\xc6\xc6\x00\x17\x42\xfc\xc6\xc6\xfc\xc6\xc6\xfc\x00"
    b"\x17\x43\x7c\xc6\xc0\xc0\xc0\xc6\x7c\x00\x17\x44\xfc\xc6\xc6\xc6\xc6\xc6\xfc\x00\x17\x45\x7e\x60\x60"
    b"\x7e\x60\x60\x7e\x00\x17\x46\x7e\x60\x60\x7e\x60\x60\x60\x00\x17\x47\x7c\xc6\xc0\xde\xc6\xc6\x7c\x00"
    b"\x17\x48\xc6\xc6\xc6\xfe\xc6\xc6\xc6\x00\x17\x49\x18\x18\x18\x18\x18\x18\x18\x00\x17\x4a\x06\x06\x06"
    b"\x06\x66\x66\x3c\x00\x17\x4b\xc6\xcc\xd8\xf0\xd8\xcc\xc6\x00\x17\x4c\x60\x60\x60\x60\x60\x60\x7e\x00"
    b"\x17\x4d\xc6\xee\xfe\xd6\xd6\xc6\xc6\x00\x17\x4e\xc6\xe6\xf6\xde\xce\xc6\xc6\x00\x17\x4f\x7c\xc6\xc6"
    b"\xc6\xc6\xc6\x7c\x00\x17\x50\xfc\xc6\xc6\xc6\xfc\xc0\xc0\x00\x17\x51\x7c\xc6\xc6\xc6\xdc\xcc\x76\x00"
    b"\x17\x52\xfc\xc6\xc6\xfc\xc6\xc6\xc6\x00\x17\x53\x7c\xc6\xc0\x7c\x06\xc6\x7c\x00\x17\x54\x7e\x18\x18"
    b"\x18\x18\x18\x18\x00\x17\x55\xc6\xc6\xc6\xc6\xc6\xc6\x7c\x00\x17\x56\xc6\xc6\x6c\x6c\x6c\x38\x38\x00"
    b"\x17\x57\xc6\xc6\xd6\xd6\xfe\xee\xc6\x00\x17\x58\xc6\xc6\x6c\x38\x6c\xc6\xc6\x00\x17\x59\x66\x66\x66"
    b"\x3c\x18\x18\x18\x00\x17\x5a\x7e\x06\x0c\x18\x30\x60\x7e\x00\x17\x5b\x38\x30\x30\x30\x30\x30\x38\x00"
    b"\x17\x5c\x40\x60\x30\x18\x0c\x06\x02\x00\x17\x5d\x1c\x0c\x0c\x0c\x0c\x0c\x1c\x00\x17\x5e\x10\x38\x6c"
    b"\xc6\x00\x00\x00\x00\x17\x5f\x00\x00\x00\x00\x00\x00\x00\xff\x17\x60\x00\x00\x00\x00\x00\x00\x00\x00"
    b"\x17\x61\x00\x00\x7c\x06\x7e\xc6\x7e\x00\x17\x62\xc0\xc0\xdc\xe6\xc6\xe6\xdc\x00\x17\x63\x00\x00\x7c"
    b"\xc6\xc0\xc6\x7c\x00\x17\x64\x06\x06\x76\xce\xc6\xce\x76\x00\x17\x65\x00\x00\x7c\xc6\xfe\xc0\x7e\x00"
    b"\x17\x66\x1e\x30\x7e\x30\x30\x30\x30\x00\x17\x67\x00\x00\x76\xce\xc6\x7e\x06\x7c\x17\x68\xc0\xc0\xdc"
    b"\xe6\xc6\xc6\xc6\x00\x17\x69\x18\x00\x18\x18\x18\x18\x18\x00\x17\x6a\x18\x00\x18\x18\x18\x18\x18\x30"
    b"\x17\x6b\xc0\xc0\xc6\xcc\xf8\xcc\xc6\x00\x17\x6c\x18\x18\x18\x18\x18\x18\x18\x00\x17\x6d\x00\x00\xec"
    b"\xfe\xd6\xd6\xd6\x00\x17\x6e\x00\x00\xdc\xe6\xc6\xc6\xc6\x00\x17\x6f\x00\x00\x7c\xc6\xc6\xc6\x7c\x00"
    b"\x17\x70\x00\x00\xdc\xe6\xc6\xe6\xdc\xc0\x17\x71\x00\x00\x76\xce\xc6\xce\x76\x06\x17\x72\x00\x00\xdc"
    b"\xe6\xc0\xc0\xc0\x00\x17\x73\x00\x00\x7e\xc0\x7c\x06\xfc\x00\x17\x74\x60\x60\xfc\x60\x60\x66\x3c\x00"
    b"\x17\x75\x00\x00\xc6\xc6\xc6\xce\x76\x00\x17\x76\x00\x00\xc6\xc6\x6c\x6c\x38\x00\x17\x77\x00\x00\xd6"
    b"\xd6\xfe\x6c\x6c\x00\x17\x78\x00\x00\xc6\x6c\x38\x6c\xc6\x00\x17\x79\x00\x00\xc6\xc6\x6c\x38\x30\x60"
    b"\x17\x7a\x00\x00\x7e\x0c\x18\x30\x7e\x00\x17\x7b\x0c\x18\x18\x30\x18\x18\x0c\x00\x17\x7c\x18\x18\x18"
    b"\x18\x18\x18\x18\x18\x17\x7d\x30\x18\x18\x0c\x18\x18\x30\x00\x17\x7e\x32\x7e\x4c\x00\x00\x00\x00\x00"
)

# Characters defined for the screens (Screen.glyphs): a second processor explodes the BBC Micro's font, so 128 up
# can be had. Lines and rounded corners for frames; arrows for the cursor keys
# made with chr as the game runs, not written "\x80": mpy-cross keeps such a string as UTF-8, two bytes on Panos,
# whose MicroPython has no Unicode
H, V, TOP_LEFT, TOP_RIGHT, BOTTOM_LEFT, BOTTOM_RIGHT = (chr(code) for code in range(128, 134))
UP, DOWN, LEFT, RIGHT = (chr(code) for code in range(136, 140))
GLYPHS = (
    (0, 0, 0, 255, 0, 0, 0, 0), (16, 16, 16, 16, 16, 16, 16, 16),               # a line across, a line down
    (0, 0, 0, 7, 8, 16, 16, 16), (0, 0, 0, 224, 16, 16, 16, 16),                 # the top corners
    (16, 16, 8, 7, 0, 0, 0, 0), (16, 16, 16, 224, 0, 0, 0, 0),                   # the bottom corners
    None, None,
    (24, 60, 126, 255, 24, 24, 24, 0), (24, 24, 24, 255, 126, 60, 24, 0),        # up, down
    (16, 48, 127, 255, 127, 48, 16, 0), (8, 12, 254, 255, 254, 12, 8, 0),        # left, right
)

# Keys, with the cursor keys as codes (OSBYTE 4, 1) and ESCAPE as a key (OSBYTE 229, 1)
KEY_ESCAPE, KEY_RETURN, KEY_SPACE, KEY_LEFT, KEY_RIGHT, KEY_DOWN, KEY_UP = 27, 13, 32, 136, 137, 138, 139
KEYS_SOUND = (ord("Q"), ord("q"))       # sound on or off, in a round or choosing
KEYS_LEAGUE = (ord("L"), ord("l"))      # choosing: a league of those taken
KEYS_TOURNAMENT = (ord("T"), ord("t"))  # or a tournament

# Leagues and tournaments: how long the table, the results and the end show, unless a key, in centiseconds
WAIT_TABLE = 1500
WAIT_RESULTS = 1000
WAIT_FINAL = 3000
ROBOT_WIDEST = 78                       # the Panos editor's lines, as tools/make-disc.py has it
ROUND_TIMES = (60, 90, 120, 150, 180)   # the seconds a round may be given, setting one up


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


def logo_pieces(logo):
    """tools/make-logo.py's cells, LOGO, as VDU codes: for each role, in the order the file has them, (role, a
    bytearray: GCOL 0 with the ink at [2] to be set, then each of its cells' character made and plotted at the
    graphics cursor). Made once, as bytes: a list of the codes, made each round, may find no room in the heap."""
    pieces = {}
    order = []
    for i in range(0, len(logo) - 10, 11):
        role = logo[i]
        if role not in pieces:
            pieces[role] = bytearray([18, 0, 0])
            order.append(role)
        x, y = (32 + logo[i + 1]) * 32, 1023 - logo[i + 2] * 32
        pieces[role] += bytes([23, LOGO_CODE]) + logo[i + 3:i + 11] + \
            bytes([25, 4, x & 255, x >> 8, y & 255, y >> 8, LOGO_CODE])
    return [(role, pieces[role]) for role in order]


def colours(index):
    """Robot INDEX's design, ink and contrast"""
    return index // 3, 1 + index % 3, 0



class Robot:
    """What a robot is given. Subclass it, and give it a think(self) method; see docs/robots.md."""

    name = None
    warning = None
    # The orders, kept whole and in range by their properties, so that a robot reads back what it will get
    _speed = 0
    _turn_rate = 0
    _turret_turn_rate = 0

    def think(self):
        pass

    @property
    def speed(self):
        """Pixels a tick, -1 to 3"""
        return self._speed

    @speed.setter
    def speed(self, value):
        # int() first: a float is cut to a whole number, or raises if it can't be one (inf, nan)
        value = int(value)
        self._speed = -1 if value < -1 else 3 if value > 3 else value

    @property
    def turn_rate(self):
        """The hull's turn, in 256ths of a turn a tick, -8 to 8"""
        return self._turn_rate

    @turn_rate.setter
    def turn_rate(self, value):
        value = int(value)
        self._turn_rate = -8 if value < -8 else 8 if value > 8 else value

    @property
    def turret_turn_rate(self):
        """The turret's turn on the hull, in 256ths of a turn a tick, -16 to 16"""
        return self._turret_turn_rate

    @turret_turn_rate.setter
    def turret_turn_rate(self, value):
        value = int(value)
        self._turret_turn_rate = -16 if value < -16 else 16 if value > 16 else value

    def fire(self):
        """Fire a bullet the way the turret faces, if the gun is ready (self.gun is 0)."""
        self._fire = True


def give_senses(robot, senses, tick):
    """What ROBOT knows before a turn, from SENSES as cwengine.sense gives them, at TICK"""
    (robot.x, robot.y, robot.heading, robot.turret, robot.health, robot.gun, robot.bumped, robot.hit, robot.ahead,
     robot.targets, robot.warning) = senses
    robot.threatened = threatened(robot)
    robot.tick = tick
    robot._fire = False


def threatened(robot):
    """Whether the Ministry of Engagement's bombs may reach ROBOT where it is: see its warning."""
    if robot.warning is None:
        return False
    x, y, radius, ticks = robot.warning
    return (robot.x - x) * (robot.x - x) + (robot.y - y) * (robot.y - y) <= radius * radius


# What each robot's file is given besides Robot: trigonometry in 256ths of a turn, anticlockwise from east, as the
# robots' headings and bearings are. sin and cos are times 256; atan2(north, east) is the heading of a vector, north
# positive; angle(a) is a brought into -128 to 127. They hide math's names in a robot's file, not math's own
ROBOT_NAMES = {"sin": cwengine.sin, "cos": cwengine.cos, "atan2": cwengine.atan2, "angle": cwengine.angle}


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


class Chance:
    """The random numbers robots are given, randrange and randint, as Python's random module has them. Each robot has
    its own generator, seeded from the round's seed and its place in the round, so that a battle is the same again
    with the same seed, and what one robot draws changes nothing for another: the game makes it the current one
    before the robot's __init__ and each of its turns. Outside a round, as a file is first run, there is one for that."""
    current = Random(1)

    @staticmethod
    def seeded(seed, index):
        mixed = Random((seed * 69069 + index * 362437 + 1) & 0x7FFFFFFF)
        mixed.below(2)          # past the first, which follows the seed closely
        return mixed


def randrange(start, stop=None, step=1):
    """A whole number from range(start, stop, step), at random; randrange(n), from 0 to n - 1"""
    if stop is None:
        start, stop = 0, start
    if step == 0:
        raise ValueError("step of 0")
    n = (stop - start + step - (1 if step > 0 else -1)) // step
    if n <= 0:
        raise ValueError("empty range for randrange")
    below = Chance.current.below
    if n <= 1 << 23:            # the generator's 23 bits a draw
        k = below(n)
    else:
        k, span = 0, 1          # for more, bits enough and 23 over, so that the remainder is near even
        while span < n << 23:
            k = (k << 23) | below(1 << 23)
            span <<= 23
        k %= n
    return start + k * step


def randint(a, b):
    """A whole number from a to b, both included, at random"""
    return randrange(a, b + 1)


ROBOT_NAMES["randrange"] = randrange
ROBOT_NAMES["randint"] = randint


class Body:
    """The game's own record of a robot; the engine keeps where it is."""

    def __init__(self, robot, index, name):
        self.robot = robot
        self.index = index
        self.name = name
        self.broken = None
        self.used = 0               # centiseconds spent thinking, on Panos, where they are counted
        self.turns = 0


def collect_garbage():
    """The game collects its garbage after each arena or robot it loads, so that what it keeps lies together low in
    the heap, not spread through it, splitting its free space until a robot's source has no room; and at the end of
    each round, when the tanks are still and a pause is expected. A collection takes longer the more the game keeps
    and the more of the heap it has used: its MicroPython keeps the heap to 512 KB on Panos (cmodules/sprites), as
    with more a collection can take many seconds."""
    gc.collect()


class Cover:
    """The cover that classwar.cmd shows while the game loads, with the VDU drivers off (VDU 21), so that Panos's words
    don't write over it: up, if so, as the game starts. The game says what it is doing on its bottom row as it loads,
    and the cover stays until the first screen is ready to be drawn (Screen.reveal)."""
    up = False

    @staticmethod
    def find():
        Cover.up = sprites is not None and bool(beeb.osbyte(117)[0] & 128)     # the VDU status: VDU 21 in force

    @staticmethod
    def say(words):
        """WORDS on the bottom row, on black, the VDU drivers on for them only"""
        if Cover.up:
            beeb.vdu(6, 17, 3, 31, 1, 31, words[:37] + " " * (37 - len(words)), 21)


def centiseconds():
    # The host's clock, for timing the game's parts; 0 without the beeb module
    if beeb is None:
        return 0
    block = bytearray(5)
    beeb.osword(1, block)
    return block[0] | block[1] << 8 | block[2] << 16


def since(start):
    """Centiseconds since START, a time from centiseconds(), whose 24 bits wrap every 46 hours: a demo may run
    longer"""
    return (centiseconds() - start) & 0xFFFFFF


GRID = "#~. 123456"              # the characters of an arena's rows


class Arena:
    """An arena, from its file, such as arenas.bloc-arn on Panos or arenas/bloc.arn elsewhere: lines of notes;
    'name' and words, for the scores' side; 'palette' and the four colours it uses (0 to 7, as VDU 19), the floor's
    first; and 32 rows of 32 cells, # a wall, ~ a barrier (water, wire: a tank can't cross it, but shells and the
    radar pass over it), . or a space open, 1 to 6 where robots start, their middles at the cell's middle. A round
    uses the first starts, as many as it has robots, one more if that is odd, and gives them out at random: in pairs
    a half turn apart (1 and 2, 3 and 4, 5 and 6) starting is fair; or an arena can be unfair, its first starts the
    best placed. The cells round the edge must be walls. Its picture, if it has one, is the file of the same name
    with type art: see tools/make-arena.py."""

    def __init__(self, filename):
        self.filename = filename
        self.name = robot_name(filename)
        self.palette = PALETTE
        try:
            with open(filename) as file:
                text = file.read()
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
        # 1 for a wall, 2 for a barrier, 0 open, as cwengine.reset takes them
        self.walls = grid.replace(".", "\0").replace(" ", "\0").replace("#", "\1").replace("~", "\2").encode()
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
            # A robot whose __init__ raises sits the round out, still, as one whose think() raises does; a bare Robot
            # stands in for it
            broken = None
            chance = Chance.seeded(seed, index)
            Chance.current = chance
            try:
                robot = cls()
            except Exception as e:
                robot = Robot()
                broken = fault(e, getattr(cls, "_filename", ""))
            body = Body(robot, index, (cls.name or cls.__name__)[:9])
            body.broken = broken
            body.chance = chance
            self.bodies.append(body)
        self.tick = 0
        self.round = []
        # On Panos, where the clock is real, turns are shared by time: the next is the robot that has spent least
        # thinking, so that one that thinks twice as long thinks half as often. Ties, as everywhere without the clock,
        # go round in an order shuffled by the seed.
        self.fair = beeb is not None
        self.order = list(self.bodies)
        if self.fair:
            self.random.shuffle(self.order)
        self.screen = screen
        self.stopped = False        # by ESCAPE

    def think(self, body):
        robot = body.robot
        Chance.current = body.chance
        give_senses(robot, cwengine.sense(body.index), self.tick)
        body.turns += 1
        try:
            if self.fair:
                begun = centiseconds()
                robot.think()
                body.used += since(begun)
            else:
                robot.think()
        except Exception as e:
            body.broken = fault(e, getattr(type(robot), "_filename", ""))
            cwengine.orders(body.index, 0, 0, 0)
            return
        cwengine.orders(body.index, robot._speed, robot._turn_rate, robot._turret_turn_rate)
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
        halted = None           # once the time is up: (the tick, when)
        winding = None          # when the round began winding down
        time_up = False
        while True:
            if halted is not None:
                # The time up: no robot thinks; the bullets fly on. When none is left, and the buzzer has had its
                # moment, the round winds down, and then ends.
                if winding is None and not cwengine.flying() and \
                        (not self.screen or since(halted[1]) >= TIME_UP_PAUSE):
                    if not self.screen:
                        break
                    cwengine.wind_down()
                    winding = centiseconds()
                if winding is not None and since(winding) >= WIND_DOWN:
                    break
            elif ranked is None and (self.tick >= ticks or time_up):
                halted = (self.tick, centiseconds())
                cwengine.halt()
                continue
            if ranked is None and halted is None and cwengine.alive() <= last:
                # Decided: the results as they stand, and on the screen a few seconds more of the survivor alone,
                # and the last explosion
                ranked = self.result()
                ended_tick, ended = self.tick, centiseconds()
                if not self.screen:
                    break
                lingering = centiseconds()
            if ranked is not None and since(lingering) >= LINGER:
                break
            if self.fair:
                body = None
                for b in self.order:
                    if not b.broken and state(b.index)[0] and \
                            (body is None or (b.used, b.turns) < (body.used, body.turns)):
                        body = b
            else:
                if not self.round:
                    self.round = [body for body in self.bodies if state(body.index)[0]]
                    self.random.shuffle(self.round)
                body = self.round.pop() if self.round else None
            t0 = centiseconds() if timing else 0
            if body and not body.broken and halted is None and state(body.index)[0]:
                self.think(body)
            t1 = centiseconds() if timing else 0
            cwengine.step()
            t2 = centiseconds() if timing else 0
            self.tick += 1
            if self.screen:
                if not cwengine.show():                 # the host shows the tick, and health as it changes
                    time_up = True
                if ministry() != notice:
                    notice = ministry()
                    self.screen.notice(notice, self)
                key = beeb.inkey(0)
                if key == KEY_ESCAPE:
                    self.stopped = ranked is None and halted is None    # not if the round was already over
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
            if halted is not None:
                self.tick = halted[0]                   # the round's ticks: to the time up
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


# Leagues and tournaments: rounds one after another, chosen and scored by the game, for as many robots as are
# taken, more than a round holds if need be; and, for a demo, a new season or tournament when one ends.

class Entrant:
    """A robot in a league or a tournament, and its record there"""

    def __init__(self, cls, number):
        self.cls = cls
        self.number = number
        self.name = (cls.name or cls.__name__)[:9]
        self.played = self.wins = self.kills = self.beaten = self.score = 0

    def record(self, body, ranked):
        self.played += 1
        self.kills += body.kills
        self.score += body.points
        self.beaten += sum(1 for other in ranked if other.points < body.points)
        if winner(ranked) is body:
            self.wins += 1


class League:
    """ROUNDS rounds of SIZE robots: in each, those that have played least, and of those, those that have met
    least, chosen at random from those equal. A robot's league points are the robots it has finished above, on a
    round's points, in all its rounds; then wins, then its rounds' points, rank the table."""

    title = "League"

    def __init__(self, entrants, size, rounds, random):
        self.entrants = entrants
        self.size = size
        self.rounds = rounds
        self.random = random
        self.played = 0
        self.met = [[0] * len(entrants) for _ in entrants]

    def done(self):
        return self.played >= self.rounds

    def stage(self):
        if self.done():
            return "the final table"
        return "round %d of %d" % (self.played + 1, self.rounds)

    def progress(self):
        """The next round, and how many there are"""
        return "Round %d of %d" % (self.played + 1, self.rounds)

    def fixture(self):
        pool = list(self.entrants)
        self.random.shuffle(pool)       # min takes the first of those equal
        chosen = []
        met = self.met
        while len(chosen) < self.size:
            best = min(pool, key=lambda e: (e.played, sum(met[e.number][c.number] for c in chosen)))
            pool.remove(best)
            chosen.append(best)
        return chosen

    def record(self, fixture, game, ranked):
        """The round's results kept: the words for the results screen"""
        for body in game.bodies:
            fixture[body.index].record(body, ranked)
        for a in fixture:
            for b in fixture:
                if a is not b:
                    self.met[a.number][b.number] += 1
        self.played += 1
        return ""

    def table(self):
        return sorted(self.entrants, key=lambda e: (e.beaten, e.wins, e.score), reverse=True)

    def champion(self):
        """The robot at the top of the table, or None if it shares the top"""
        table = self.table()
        top = [(e.beaten, e.wins, e.score) for e in table[:2]]
        return table[0] if len(top) < 2 or top[0] != top[1] else None


class Tournament:
    """A knockout: the robots drawn at random into heats of SIZE at most, as even as they can be, each heat's winner
    going through to the next stage, drawn again, until one is left. One alone in a heat, if the numbers make one,
    goes through without playing: a bye, to a robot that hasn't had one if there is one. A heat with no one ahead on
    points goes to the robot ranked first, alive and then on health."""

    title = "Tournament"

    def __init__(self, entrants, size, random):
        self.entrants = entrants
        self.size = size
        self.random = random
        self.alive = list(entrants)
        self.byes = set()
        self.stage_number = 0
        self.winner = None
        self.heats = []                 # each [its robots, the one through or None]
        self.heats_played = 0
        self.heats_total = tournament_heats(len(entrants), size)
        self.next_stage()

    def next_stage(self):
        # The draw; a bye is the last heat, so those that have had one first
        self.random.shuffle(self.alive)
        self.alive = [e for e in self.alive if e.number in self.byes] + \
            [e for e in self.alive if e.number not in self.byes]
        n = len(self.alive)
        count = (n + self.size - 1) // self.size
        self.heats = []
        i = 0
        for k in range(count):
            m = n // count + (1 if k < n % count else 0)
            heat = self.alive[i:i + m]
            i += m
            self.heats.append([heat, heat[0] if m == 1 else None])
            if m == 1:
                self.byes.add(heat[0].number)
        self.stage_number += 1
        self.advance()

    def advance(self):
        if any(through is None for heat, through in self.heats):
            return
        self.alive = [through for heat, through in self.heats]
        if len(self.alive) == 1:
            self.winner = self.alive[0]
        else:
            self.next_stage()

    def done(self):
        return self.winner is not None

    def stage_name(self):
        count = len(self.heats)
        return "the final" if count == 1 else "the semi-finals" if count == 2 else "round %d" % self.stage_number

    def stage(self):
        return "over" if self.done() else self.stage_name()

    def progress(self):
        """The next heat, and how many there are, byes left out"""
        return "Heat %d of %d" % (self.heats_played + 1, self.heats_total)

    def fixture(self):
        for heat, through in self.heats:
            if through is None:
                return heat

    def record(self, fixture, game, ranked):
        for body in game.bodies:
            fixture[body.index].record(body, ranked)
        through = fixture[ranked[0].index]
        self.heats_played += 1
        final = len(self.heats) == 1
        for entry in self.heats:
            if entry[0] is fixture:
                entry[1] = through
        self.advance()
        return "%s wins the tournament" % through.name if final else "%s goes through" % through.name

    def champion(self):
        return self.winner


def league_rounds(robots, size, games):
    """The rounds for each of ROBOTS robots to play GAMES, SIZE a round: some may play one more"""
    return max(1, (robots * games + size - 1) // size)


def tournament_heats(robots, size):
    """The heats played in a tournament of ROBOTS, SIZE a heat at most: those of one, byes, left out"""
    heats = 0
    while robots > 1:
        count = (robots + size - 1) // size
        byes = count - robots % count if robots // count == 1 else 0
        heats += count - byes
        robots = count
    return heats


def tournament_stages(robots, size):
    stages = 0
    while robots > 1:
        robots = (robots + size - 1) // size
        stages += 1
    return stages


class Batch:
    """Screen.batch()'s: VDU codes kept, then sent at once"""
    def __init__(self, screen):
        self.screen = screen

    def __enter__(self):
        screen = self.screen
        if not screen.batching:
            screen.out = bytearray()
        screen.batching += 1
        return screen

    def __exit__(self, *exception):
        screen = self.screen
        screen.batching -= 1
        if not screen.batching:
            out, screen.out = screen.out, None
            screen.reveal()
            if out:
                sprites.vdu(out)
        return False


class Screen:
    """The game on the BBC Micro's screen, through the beeb and sprites modules, in MODE 1 with shadow memory: the
    arena on the left, 256 pixels square, text columns 0 to 31, where robots are chosen, rounds fought and results
    shown; and the scores on the right, in columns 32 to 39. Open from the first choice to the end of the game."""

    def __init__(self):
        self.out = None                 # VDU codes kept to go to the host at once, in a batch
        self.pending = None             # what open() keeps to send first: see reveal
        self.places = {}                # each key's words in the keys frame: (column, row, width)
        self.sound_at = None            # Q's, if the screen shows them, kept up to date
        self.glyph_codes = None
        self.batching = 0
        self.mode = None
        self.status = None
        self.game = None
        self.sound = True
        self.music_loaded = None        # the arena's file whose music is in the host's sideways RAM
        self.music = False              # whether the round has music
        self.piece = bytearray(512)     # pictures and music read through it, a piece at a time: little garbage

    def open(self):
        # The cover (classwar-cmd) stays until the first screen is ready to be drawn: the mode is changed, with the
        # VDU drivers turned on again (the cover leaves them off, so that Panos's words don't write over it), the
        # palette set and the font defined, as the first VDU codes sent after this (reveal)
        self.out, self.batching = None, 0
        self.mode = beeb.mode()
        beeb.osbyte(229, 1)             # ESCAPE as a key
        beeb.osbyte(4, 1)               # the cursor keys as codes
        beeb.osbyte(15, 1)              # and none typed before
        # The font's explosion (OSBYTE &B6), so that OSBYTE 20 can put the MOS's own font back as it was
        self.explosion = beeb.osbyte(182, 0, 255)[0]
        Cover.say("Drawing the screen")
        self.pending = bytes([6, 22, 129] + CURSOR_OFF + self.palette_codes(PALETTE))
        try:
            with open("logo-dat" if os.sep == "." else "art/logo.dat", "rb") as logo:
                self.logo = logo_pieces(logo.read())    # now, while the heap has room in one piece
        except OSError:
            self.logo = None

    def toggle_sound(self):
        self.sound = not self.sound
        sprites.sound(self.sound)
        if self.music:
            sprites.music_play(self.sound)
        if self.sound_at:
            column, row, width = self.sound_at
            self.text(column, row, TEXT_COLOUR, self.sound_words(), width)

    def sound_words(self):
        return "sound on" if self.sound else "sound off"

    def palette(self, colours):
        self.vdu(bytes(self.palette_codes(colours)))

    @staticmethod
    def palette_codes(colours):
        out = []
        for logical, actual in enumerate(colours):
            out += [19, logical, actual, 0, 0, 0]
        return out

    def reveal(self):
        """The codes open() kept, if not sent yet: the cover gives way to the game's screen. Before anything else is
        drawn"""
        if self.pending is not None:
            Cover.up = False
            codes, self.pending = self.pending, None
            beeb.vdu(codes)
            # The sprites' code to the host after the mode change, not before: it puts the tanks' shapes at &3000,
            # in main memory, which MODE 129 doesn't show, but the cover's MODE 1 does
            sprites.open()
            sprites.sound(self.sound)
            sprites.vdu(FONT)

    def close(self):
        sprites.stop()                  # and with the tanks, any sound still playing, if a round was cut short
        beeb.vdu(6)                     # the VDU drivers on, if the cover was never replaced
        beeb.osbyte(4, 0)
        beeb.osbyte(229, 0)
        beeb.osbyte(15, 1)
        beeb.osbyte(20, self.explosion)
        beeb.mode(self.mode)

    def vdu(self, *codes):
        """VDU CODES, each a number, a string or bytes: now, or in a batch, with the rest of it"""
        out = self.out
        if out is None:
            self.reveal()
            beeb.vdu(*codes)
        elif len(codes) == 1 and not isinstance(codes[0], int):
            out.extend(codes[0].encode() if isinstance(codes[0], str) else codes[0])
        else:
            out.extend(bytes(codes))        # numbers: in C, not one at a time in Python

    def batch(self):
        """with screen.batch(): the VDU codes sent meanwhile go to the host at the end, through the host's own
        OSWRCH (sprites.vdu). A call of beeb.vdu costs some 30 ms on a 6 MHz 32016, whatever it carries, and a byte
        about 1 ms more; sprites.vdu's bytes cross the Tube several times faster. Batches may be nested; only VDU
        codes may be sent within one"""
        return Batch(self)

    def key(self):
        """The next key typed"""
        while True:
            key = beeb.inkey(30000)
            if key >= 0:
                return key

    def text(self, column, row, colour, words, width=0):
        """WORDS at COLUMN, ROW in COLOUR, padded with spaces to WIDTH; characters from 128 (GLYPHS) as themselves"""
        words += " " * (width - len(words))
        data = words.encode()
        if len(data) != len(words):
            data = bytes(ord(ch) for ch in words)       # not as UTF-8, where strings are Unicode
        if self.out is None:
            self.reveal()
            beeb.vdu(17, colour, 31, column, row, data)
        else:
            self.out.extend(bytes((17, colour, 31, column, row)))
            self.out.extend(data)

    def frame(self, left, top, right, bottom, heading="", footing=""):
        """A frame round the text cells inside LEFT, TOP, RIGHT, BOTTOM, which it is drawn on: rounded, in
        RULE_COLOUR, HEADING set in its top and FOOTING in its bottom"""
        inside = right - left - 1
        self.text(left, top, RULE_COLOUR, TOP_LEFT + H * inside + TOP_RIGHT)
        self.text(left, bottom, RULE_COLOUR, BOTTOM_LEFT + H * inside + BOTTOM_RIGHT)
        # The sides, as lines down the corners' pixel column 3 (a MODE 1 pixel is 4 units across, a text cell 32)
        y0, y1 = 1023 - (top + 1) * 32, 1024 - bottom * 32
        for column in (left, right):
            x = column * 32 + 12
            self.vdu(18, 0, RULE_COLOUR, 25, 4, x & 255, x >> 8, y0 & 255, y0 >> 8, 25, 5, x & 255, x >> 8,
                     y1 & 255, y1 >> 8)
        if heading:
            self.text(left + 2, top, WALL_COLOUR, " %s " % heading)
        if footing:
            self.footing(left, bottom, right, footing)

    def page(self, title, right=""):
        """A screen's start: its text area cleared, the frames' characters, TITLE on row 1 and RIGHT at its end. In a
        batch, as the rest of the screen should be"""
        self.clear(0, 0, 31, 31)
        self.glyphs()
        self.places, self.sound_at = {}, None
        self.text(1, 1, WALL_COLOUR, title[:30 - len(right)])
        if right:
            self.text(31 - len(right), 1, TEXT_COLOUR, right)

    def keys(self, pairs):
        """The keys frame, rows 25 to 30: PAIRS, each (key, what it does), one a line, or two a line if more than
        four; Q's words say whether the sound is on, and are kept so (toggle_sound)"""
        self.frame(0, 25, 31, 30, "Keys")
        two = len(pairs) > 4
        for i, (key, words) in enumerate(pairs):
            if two:
                column, row = (2 if i % 2 == 0 else 16), 26 + i // 2
                at = column + len(key) + 1
                width = (15 if i % 2 == 0 else 31) - at
            else:
                column, row, at = 2, 26 + i, 10
                width = 31 - at
            if key == "Q":
                words = self.sound_words()
                self.sound_at = (at, row, width)
            self.text(column, row, WALL_COLOUR, key)
            self.text(at, row, TEXT_COLOUR, words[:width])
            self.places[key] = (at, row, width)

    def message(self, words, colour=TEXT_COLOUR):
        """WORDS centred on row 23, between the main frame and the keys"""
        words = words[:32]
        self.text(0, 23, colour, " " * ((32 - len(words)) // 2) + words, 32)

    def footing(self, left, bottom, right, words):
        """WORDS set in the bottom of a frame, the rest of it line"""
        self.text(left + 1, bottom, RULE_COLOUR, H * (right - left - 1))
        self.text(left + 2, bottom, TEXT_COLOUR, " %s " % words)

    def clear(self, left, top, right, bottom):
        # A text window over the cells, cleared to black; then the whole screen again
        self.vdu(28, left, bottom, right, top, 17, 128, 12, 26)

    def block(self, colour, x, y, width, height):
        """A rectangle filled in COLOUR, its bottom left at graphics (X, Y), as two triangles: the MOS has no
        rectangle fill"""
        x1, y1 = x + width - 1, y + height - 1
        self.vdu(18, 0, colour, 25, 4, x & 255, x >> 8, y & 255, y >> 8, 25, 4, x1 & 255, x1 >> 8, y & 255, y >> 8,
                 25, 85, x & 255, x >> 8, y1 & 255, y1 >> 8, 25, 85, x1 & 255, x1 >> 8, y1 & 255, y1 >> 8)

    def glyphs(self):
        """GLYPHS, defined as characters from 128: their codes made the first time, and kept"""
        if self.glyph_codes is None:
            self.glyph_codes = b"".join(bytes((23, code) + rows) for code, rows in enumerate(GLYPHS, 128) if rows)
        self.vdu(self.glyph_codes)

    def draw_side(self, names, arena, named=True):
        """The side: the logo, the robots (draw_names), and the arena's name, if NAMED"""
        with self.batch():
            self.clear(32, 0, 39, 31)
            for design, icon in enumerate(ICONS):
                out = []
                for i in range(4):
                    out += [23, ICON_CODE + design * 4 + i] + list(icon[i * 8:i * 8 + 8])
                self.vdu(bytes(out))
            self.draw_logo(arena.palette)
            self.draw_names(names)
            out = [17, WALL_COLOUR]
            for row, words in enumerate(name_lines(arena.name, 8)[:2] if named else []):
                out += [31, 32 + (8 - len(words)) // 2, 27 + row] + [ord(ch) for ch in words]
            self.vdu(bytes(out))

    def draw_names(self, names):
        """Each robot's name, and its tank as it looks facing north, by where the host will draw its health (see the
        host's scores in host/sprites.asm): the host draws what changes. In place of those there, with the tanks'
        characters that draw_side defined"""
        self.clear(32, 4, 39, 26)
        out = []
        for index, name in enumerate(names):
            design, ink, contrast = colours(index)
            code = ICON_CODE + design * 4
            row = 4 + index * 4
            out += [17, ink, 31, 32, row] + [ord(ch) for ch in "%-7s" % name[:7]]   # the host puts an x in the 8th
            out += [31, 32, row + 1, code, code + 1, 31, 32, row + 2, code + 2, code + 3]
        self.vdu(bytes(out))

    def draw_logo(self, palette):
        """The logo at the top of the panel: logo_pieces(), each in its role's colour, the floor showing through; or
        the words, without them"""
        if not self.logo:
            out = [17, WALL_COLOUR]
            for row, words in ((1, " CLASS"), (2, "WARFARE")):
                out += [31, 32, row] + [ord(ch) for ch in words]
            self.vdu(bytes(out))
            return
        inks = logo_inks(palette)
        self.vdu(5)
        for role, piece in self.logo:
            if inks[role] is not None:
                piece[2] = inks[role]
                self.vdu(piece)
        self.vdu(4, *CURSOR_OFF)        # VDU 4 turns the text cursor back on

    def choose(self, names, chosen, arenas, arena, message=None):
        """Robots chosen from NAMES with the keys, as indexes in the order taken, CHOSEN to start with, and an arena
        from ARENAS (Arena or a message why it can't be read, each), index ARENA to start with, and what to do
        with them: (chosen, arena, None for a round, "league" or "tournament"); or None for ESCAPE. MESSAGE, if any,
        is shown at the top. A round takes MAX_ROBOTS at most; a league or a tournament, any number."""
        chosen = list(chosen)
        # Under the title, two frames, the robots' and the arena's; a message; and a frame of the keys. The side shows
        # the robots taken, as in the round
        top_row, shown = 4, 18
        state = {"cursor": 0, "first": 0, "arena": arena}
        drawing = self.batch()
        drawing.__enter__()
        self.page("Choose the robots", VERSION)
        self.frame(0, 3, 12, 22, "Robots")
        self.frame(13, 3, 31, 22, "Arena")
        self.keys([(UP + DOWN, "a robot"), ("SPACE", "take it"), (LEFT + RIGHT, "the arena"), ("RETURN", "fight"),
                   ("L", "a league"), ("T", "tournament"), ("Q", "sound"), ("ESCAPE", "to Panos")])

        def current():
            return arenas[state["arena"]]

        def side():
            """The side, all of it the first time; after, the logo again only if its inks are new in this palette"""
            here = current()
            if not isinstance(here, Arena):
                return
            inks = logo_inks(here.palette)
            if state.get("inks") is None:
                self.draw_side([names[i] for i in chosen[:MAX_ROBOTS]], here, named=False)
            elif inks != state["inks"]:
                self.clear(32, 0, 39, 3)
                self.draw_logo(here.palette)
            state["inks"] = inks

        def robots_side():
            if state.get("inks") is None:
                side()
            else:
                self.draw_names([names[i] for i in chosen[:MAX_ROBOTS]])

        def taken_line():
            self.footing(0, 22, 12, "%d taken" % len(chosen) if chosen else "none taken")

        def show_arena():
            here = current()
            self.block(0, 464, 352, 512, 512)                           # the map's place, cleared
            self.text(14, 4, RULE_COLOUR, LEFT)
            self.text(30, 4, RULE_COLOUR, RIGHT)
            if isinstance(here, Arena):
                self.palette(here.palette)
                name = here.name[:15]
                self.text(15, 4, WALL_COLOUR, " " * ((15 - len(name)) // 2) + name, 15)
                self.vdu(cwengine.thumbnail_vdu(here.walls, 464, 864, 16, WALL_COLOUR, RULE_COLOUR))
                for x, y in here.starts:                                 # each start, a dot
                    self.block(TEXT_COLOUR, 464 + x * 2 - 4, 864 - y * 2 - 4, 8, 8)
                self.footing(13, 22, 31, "%d starts" % len(here.starts))
                say("")
            else:
                self.text(15, 4, WALL_COLOUR, "       ?", 15)
                self.footing(13, 22, 31, "")
                say(here)
            side()

        def say(words):
            words = words[:32]
            self.text(0, 23, TEXT_COLOUR, " " * ((32 - len(words)) // 2) + words, 32)

        def line(i):
            first = state["first"]
            if not first <= i < first + shown:
                return
            taken = i in chosen
            order = chosen.index(i) if taken else None
            ink = colours(order)[1] if taken else WALL_COLOUR
            mark = (str(order + 1) if order < 9 else "+") if taken else " "
            if i == state["cursor"]:
                self.vdu(17, 128 + ink)
                ink = 0
            self.text(1, top_row + i - first, ink, mark + " " + names[i][:9], 11)
            self.vdu(17, 128)

        def lines():
            for row in range(shown):
                i = state["first"] + row
                if i < len(names):
                    line(i)
                else:
                    self.text(1, top_row + row, 0, "", 11)
            taken_line()

        lines()
        show_arena()
        say(message or "")
        drawing.__exit__()
        while True:
            key = self.key()
            with self.batch():
                cursor = state["cursor"]
                if key == KEY_ESCAPE:
                    return None
                if key == KEY_RETURN:
                    if not isinstance(current(), Arena):
                        say("Choose an arena that works")
                    elif len(chosen) > len(current().starts):
                        say("Room for %d here: L or T for more" % len(current().starts))
                    elif chosen:
                        return chosen, state["arena"], None
                    else:
                        say("Take a robot first, with SPACE")
                elif key in KEYS_LEAGUE + KEYS_TOURNAMENT:
                    if len(chosen) < 2:
                        say("Take two robots or more")
                    else:
                        return chosen, state["arena"], "league" if key in KEYS_LEAGUE else "tournament"
                elif key in KEYS_SOUND:
                    self.toggle_sound()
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
                    else:
                        chosen.append(cursor)
                        line(cursor)
                        taken_line()
                        if len(chosen) > MAX_ROBOTS:
                            say("More than %d: L or T to play" % MAX_ROBOTS)
                            continue
                    say("")
                    robots_side()

    def start(self, game, seconds):
        self.game = game
        self.places, self.sound_at = {}, None       # the round's screen has no keys frame
        self.clear(0, 0, 31, 31)
        self.palette(game.arena.palette)
        self.draw_arena(game.arena)
        self.draw_side([body.name for body in game.bodies], game.arena)
        for body in game.bodies:
            sprites.tank(body.index, *colours(body.index))
        sprites.area(CELL, CELL, (COLS - 1) * CELL - 2, (ROWS - 1) * CELL - 2)
        self.music = self.load_music(game.arena)
        sprites.start()
        # The screen under the tanks is new: the host is to save it afresh, and put back none of what it saved in an
        # earlier round. The engine then hides that round's tanks this round hasn't, and jumps the rest to their starts
        sprites.forget()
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
        collect_garbage()               # the round's, now that it is over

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

    def results(self, ranked, keys, wait=None, countdown=None, heading=None, note=None):
        """The results in the arena, each robot in its colour, until SPACE, RETURN or ESCAPE, which is given, or
        for WAIT centiseconds at most, then SPACE. KEYS are the keys frame's (key, what it does); COUNTDOWN, if
        any, SPACE's words before the seconds left; HEADING, if any, the title; NOTE, if any, a line under the
        results"""
        game = self.game
        with self.batch():
            self.vdu(*CURSOR_OFF)
            self.page("Stopped" if game.stopped else heading or "Round over")
            self.frame(0, 3, 31, 22, "Results", "%s, %d ticks" % (game.arena_name[:16], game.tick))
            # 30 columns inside the frame, each heading over the right of its figures
            self.text(1, 4, TEXT_COLOUR, "%-7s%5s%5s%6s%7s" % ("", "score", "hits", "kills", "health"))
            row = 5
            for body in ranked:
                ink = colours(body.index)[1]
                self.text(1, row, ink, "%-7s%5d%5d%6d%7s" % (body.name[:7], body.points, body.hits, body.kills,
                                                             body.health if body.alive else "out"))
                row += 1
                if body.broken:
                    self.text(3, row, ink, body.broken[:28])
                    row += 1
            best = winner(ranked)
            if best:
                self.text(2, row + 1, colours(best.index)[1], "%s wins" % best.name)
            elif len(ranked) > 1:
                self.text(2, row + 1, TEXT_COLOUR, "A draw")
            raids = game.operations
            if raids:
                self.text(2, row + 3, WALL_COLOUR, "The Ministry of Engagement")
                self.text(2, row + 4, WALL_COLOUR, "bombed %d zone%s" % (raids, "" if raids == 1 else "s"))
            if note:
                self.message(note)
            self.keys(keys)
        beeb.osbyte(15, 1)              # no key typed in the round
        return self.wait(wait, countdown) or KEY_SPACE

    def wait(self, cs=None, countdown=None):
        """SPACE, RETURN or ESCAPE when typed, Q turning the sound off or on meanwhile; or None after CS
        centiseconds, if CS. COUNTDOWN, if any, is SPACE's words in the keys frame, followed by the seconds left,
        kept up to date."""
        start = centiseconds()
        shown = None
        while True:
            left = 30000
            if cs:
                left = cs - since(start)
                if left <= 0:
                    return None
                if countdown and "SPACE" in self.places:
                    seconds = (left + 99) // 100
                    if seconds != shown:
                        shown = seconds
                        column, row, width = self.places["SPACE"]
                        self.text(column, row, TEXT_COLOUR, ("%s %d" % (countdown, seconds))[:width], width)
                    left -= (seconds - 1) * 100         # until the next second
            key = beeb.inkey(min(left, 30000))
            if key in KEYS_SOUND:
                self.toggle_sound()
            elif key in (KEY_SPACE, KEY_RETURN, KEY_ESCAPE):
                return key

    def setup(self, title, options, describe):
        """A league's or a tournament's settings: OPTIONS, each [label, the values' words, the index of the one
        chosen], changed with the keys; DESCRIBE gives lines that say what they make. True for RETURN, which
        starts it; False for ESCAPE."""
        state = {"cursor": 0}
        top_row = 5
        summary_row = top_row + 2 * len(options) + 1

        def line(i):
            label, words, chosen = options[i]
            ink = WALL_COLOUR
            if i == state["cursor"]:
                self.vdu(17, 128 + ink)
                ink = 0
            self.text(1, top_row + 2 * i, ink, "%-13s%s %-12s %s" % (label[:13], LEFT, words[chosen][:12], RIGHT), 30)
            self.vdu(17, 128)

        def summary():
            lines = describe()
            for row in range(21 - summary_row):
                self.text(2, summary_row + row, TEXT_COLOUR, lines[row][:28] if row < len(lines) else "", 28)

        with self.batch():
            self.page(title)
            self.frame(0, 3, 31, 22, "Settings")
            for i in range(len(options)):
                line(i)
            summary()
            self.keys([(UP + DOWN, "choose"), ("RETURN", "start"), (LEFT + RIGHT, "change"), ("ESCAPE", "back"),
                       ("Q", "sound")])
        while True:
            key = self.key()
            cursor = state["cursor"]
            if key == KEY_ESCAPE:
                return False
            if key == KEY_RETURN:
                return True
            with self.batch():
                if key in KEYS_SOUND:
                    self.toggle_sound()
                elif key in (KEY_UP, KEY_DOWN):
                    state["cursor"] = new = max(0, min(len(options) - 1, cursor + (1 if key == KEY_DOWN else -1)))
                    line(cursor)
                    line(new)
                elif key in (KEY_LEFT, KEY_RIGHT):
                    option = options[cursor]
                    option[2] = (option[2] + (1 if key == KEY_RIGHT else -1)) % len(option[1])
                    line(cursor)
                    summary()

    def draw_competition(self, competition, row, last):
        """A league's table, or a tournament's stage, inside the main frame, from ROW down to row LAST at most"""
        if isinstance(competition, League):
            self.text(1, row, TEXT_COLOUR, "%-8s%4s%4s%4s%4s%6s" % ("", "P", "W", "K", "pts", "score"))
            for i, e in enumerate(competition.table()[:last - row]):
                self.text(1, row + 1 + i, WALL_COLOUR if i == 0 and e.played else TEXT_COLOUR,
                          "%-8s%4d%4d%4d%4d%6d" % (e.name[:8], e.played, e.wins, e.kills, e.beaten, e.score))
            return
        playing = competition.fixture()
        for i, (heat, through) in enumerate(competition.heats[:last + 1 - row]):
            if through is not None and len(heat) == 1:
                words, ink = "%s, through unopposed" % through.name, TEXT_COLOUR
            elif through is not None:
                words = "%s beat %s" % (through.name, ", ".join(e.name for e in heat if e is not through))
                ink = TEXT_COLOUR
            else:
                words, ink = " v ".join(e.name for e in heat), WALL_COLOUR
            self.text(1, row + i, ink, (RIGHT if heat is playing else " ") + words[:29])

    def standings(self, competition, arena, fixture, wait):
        """The table or the stage, and the next round, for WAIT centiseconds or until a key: as wait(). The panel
        shows the next round too: its arena's colours and name, and its robots, not the last round's."""
        with self.batch():
            self.palette(arena.palette)
            self.page(self.title_of(competition))
            self.frame(0, 3, 31, 20, "Table" if isinstance(competition, League) else "Draw",
                       competition.progress()[:26])
            self.draw_competition(competition, 4, 19)
            self.text(1, 21, WALL_COLOUR, ("Next, in %s:" % arena.name)[:30])
            for i, words in enumerate(name_lines(", ".join(e.name for e in fixture), 30)[:2]):
                self.text(1, 22 + i, TEXT_COLOUR, words)
            self.keys([("SPACE", "next round"), ("ESCAPE", "stop"), ("Q", "sound")])
            self.draw_side([e.name for e in fixture], arena)
        beeb.osbyte(15, 1)
        return self.wait(wait, "next round in")

    @staticmethod
    def title_of(competition):
        """League, season 2; or Tournament 2: the final"""
        if isinstance(competition, League):
            return "League, season %d" % competition.season
        return "Tournament %d: %s" % (competition.season, competition.stage())

    def final(self, competition, champion, titles, again, wait, arena):
        """The end of a league or a tournament, its champion, and the titles each robot has won in this game. The
        panel shows the logo and the champion alone, in the colours of the ARENA it last played in, not the last
        round's robots."""
        league = isinstance(competition, League)
        with self.batch():
            self.page(self.title_of(competition))
            self.frame(0, 3, 31, 20, "The final table" if league else "The final")
            if league:
                self.draw_competition(competition, 4, 19)
            else:
                self.text(2, 5, WALL_COLOUR, "Winner")
                self.text(4, 6, TEXT_COLOUR, champion.name)
                self.text(2, 8, WALL_COLOUR, "The final")
                heat, through = competition.heats[0]
                self.text(4, 9, TEXT_COLOUR, ("%s beat %s" % (through.name, ", ".join(
                    e.name for e in heat if e is not through)))[:27])
            what = competition.title.lower()
            self.text(1, 21, WALL_COLOUR, ("%s wins the %s" % (champion.name, what) if champion else
                                           "The %s is shared" % what)[:30])
            if titles:
                names = sorted(titles, key=lambda name: (-titles[name], name))
                words = "Titles: " + ", ".join("%s %d" % (name, titles[name]) for name in names)
                for i, line in enumerate(name_lines(words, 30)[:2]):
                    self.text(1, 22 + i, TEXT_COLOUR, line)
            self.keys([("SPACE", "next season" if league else "next tournament") if again else ("SPACE", "back"),
                       ("ESCAPE", "stop"), ("Q", "sound")])
            self.draw_side([champion.name] if champion else [], arena, named=False)
        beeb.osbyte(15, 1)
        if not again:
            return self.wait()
        return self.wait(wait, "next season in" if league else "next tournament in")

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
            self.vdu(cwengine.arena_vdu(224, WALL_COLOUR))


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


def fault(e, filename):
    """What went wrong in a robot's file: the exception's type and words, and the line of FILENAME it came from, if
    the traceback has one"""
    words = "%s: %s" % (type(e).__name__, e) if str(e) else type(e).__name__
    line = cwengine.fault_line(e, filename)
    return "line %d: %s" % (line, words) if line else words


def load(filename):
    """The Robot subclasses that a file defines, each with the file's name, as _filename, for what goes wrong in it.
    ValueError if it can't be read, or run, or defines no robot, saying why and, if it can, at which line."""
    try:
        with open(filename) as file:
            source = file.read()
    except OSError:
        raise ValueError("can't read %s" % filename)
    namespace = dict(ROBOT_NAMES)
    namespace["Robot"] = Robot
    namespace["__name__"] = filename
    try:
        exec(compile(source, filename, "exec"), namespace)
    except Exception as e:
        raise ValueError("%s, %s" % (filename, fault(e, filename)))
    found = [value for value in namespace.values()
             if isinstance(value, type) and issubclass(value, Robot) and value is not Robot]
    if not found:
        raise ValueError("%s defines no Robot" % filename)
    for cls in found:
        cls._filename = filename
    return found


# The checker's made-up turns (+c): a name, then the senses as cwengine.sense gives them: x, y, heading, turret,
# health, gun, bumped, hit, ahead, targets, warning
CHECKS = (
    ("nothing in sight", (128, 128, 0, 0, 100, 0, None, None, 160, [], None)),
    ("a robot ahead of the gun", (128, 128, 64, 0, 100, 0, None, None, 160, [(80, 2)], None)),
    ("robots either side", (100, 160, 32, -20, 90, 3, None, None, 96, [(40, -12), (120, 9), (120, 14)], None)),
    ("against a wall, hit from behind", (12, 128, 128, 40, 30, 6, 0, -120, 0, [], None)),
    ("in a corner, bumped on the side", (12, 12, 96, 127, 100, 0, 64, None, 0, [], None)),
    ("the Ministry's warning on it", (130, 120, 200, -128, 60, 0, None, 30, 40, [(200, -16)], (120, 128, 40, 25))),
    ("the Ministry bombing", (122, 126, 10, 5, 20, 0, -64, 0, 8, [], (120, 128, 40, 0))),
)
CHECK_TURNS = 3             # turns of each, five ticks apart


def check(filenames):
    """+c: each robot's file run, and each robot it defines made and given turns in CHECKS's made-up situations, as
    in a round; what goes wrong said, with its line, and on Panos how long it thinks. Without the arenas or the
    screen, so quick. True if all is well."""
    well = True
    for filename in filenames:
        wide = 0
        try:
            with open(filename) as file:
                for number, line in enumerate(file.read().split("\n"), 1):
                    if len(line.rstrip()) > ROBOT_WIDEST:
                        wide += 1
                        if wide == 1:
                            print("%s, line %d: wider than %d characters, the editor's lines" %
                                  (filename, number, ROBOT_WIDEST))
            classes = load(filename)
        except ValueError as e:
            print(e)
            well = False
            continue
        if wide > 1:
            print("%s: %d lines wider than %d" % (filename, wide, ROBOT_WIDEST))
        for index, cls in enumerate(classes):
            name = (cls.name or cls.__name__)[:9]
            Chance.current = Chance.seeded(1, index)
            try:
                robot = cls()
            except Exception as e:
                print("%s: %s's __init__, %s" % (filename, name, fault(e, filename)))
                well = False
                continue
            tick, turns, used, fired = 0, 0, 0, 0
            for words, senses in CHECKS:
                for _ in range(CHECK_TURNS):
                    give_senses(robot, senses, tick)
                    begun = centiseconds()
                    try:
                        robot.think()
                    except Exception as e:
                        print("%s: %s, %s: %s" % (filename, name, words, fault(e, filename)))
                        well = False
                        break
                    used += since(begun)
                    turns += 1
                    fired += robot._fire
                    tick += 5
                else:
                    continue
                break
            else:
                timed = ", about %d centiseconds a turn" % ((used + turns // 2) // turns) if beeb else ""
                print("%s: %s is ready: %d turns, %d shots%s" % (filename, name, turns, fired, timed))
    return well


def competition_maker(kind, classes, size, rounds):
    """What makes a new league (of ROUNDS rounds) or tournament of CLASSES, SIZE a round, given its Random"""
    def make(random):
        entrants = [Entrant(cls, i) for i, cls in enumerate(classes)]
        if kind == "league":
            return League(entrants, size, rounds, random)
        return Tournament(entrants, size, random)
    return make


def set_up(screen, kind, robots, working, first, seconds):
    """A league's or a tournament's settings, chosen on its setup screen, for ROBOTS robots in the WORKING arenas,
    FIRST the one chosen: (size, rounds, arenas in turn, seconds a round, again); or None for ESCAPE"""
    league = kind == "league"
    sizes = list(range(2, min(MAX_ROBOTS, robots, min(len(a.starts) for a in working)) + 1))
    size_option = ["Robots/round" if league else "Robots/heat", [str(n) for n in sizes],
                   len(sizes) - 1 if league else 0]
    games_option = ["Games each", [str(n) for n in range(1, 31)], min(30, len(working)) - 1]
    arena_option = ["Arenas", ["all, in turn"] + [a.name for a in working], 0]
    time_index = ROUND_TIMES.index(seconds) if seconds in ROUND_TIMES else len(ROUND_TIMES) - 1
    time_option = ["Time a round", ["%d:%02d" % (t // 60, t % 60) for t in ROUND_TIMES], time_index]
    then_option = ["Then", ["start again", "stop"], 0]
    options = [size_option] + ([games_option] if league else []) + [arena_option, time_option, then_option]

    def describe():
        size = sizes[size_option[2]]
        if league:
            rounds = league_rounds(robots, size, games_option[2] + 1)
            total = rounds * size
            fewest = total // robots
            most = fewest + (1 if total % robots else 0)
            return ["%d robots, %d rounds:" % (robots, rounds),
                    "each plays %s" % (fewest if fewest == most else "%d or %d" % (fewest, most))]
        stages = tournament_stages(robots, size)
        return ["%d robots, %d stage%s" % (robots, stages, "" if stages == 1 else "s"),
                "each heat's winner goes on"]

    if not screen.setup("Set up a %s" % kind, options, describe):
        return None
    size = sizes[size_option[2]]
    if arena_option[2]:
        used = [working[arena_option[2] - 1]]
    else:
        i = working.index(first) if first in working else 0
        used = working[i:] + working[:i]
    rounds = league_rounds(robots, size, games_option[2] + 1)
    return size, rounds, used, ROUND_TIMES[time_option[2]], then_option[2] == 0


def compete(make, arenas, seed, ticks, timing, seconds, ministry, screen, again):
    """Leagues or tournaments, MAKE(random) giving each, their rounds in ARENAS in turn: on the SCREEN, a new one
    when one ends if AGAIN, until ESCAPE; without, one, the rounds and the end printed"""
    titles = {}
    rounds = season = 0
    while True:
        competition = make(Random(seed * 7 + season))
        season += 1
        competition.season = season
        while not competition.done():
            fixture = competition.fixture()
            arena = arenas[rounds % len(arenas)]
            stage = competition.stage()
            progress = competition.progress()
            if screen and screen.standings(competition, arena, fixture, WAIT_TABLE) == KEY_ESCAPE:
                return
            game = Game([e.cls for e in fixture], arena, seed + rounds, screen, ministry)
            ranked = game.play(ticks, timing, seconds)
            rounds += 1
            if game.stopped:
                screen.results(ranked, [("SPACE", "back")], note="Stopped: the %s ends" % competition.title.lower())
                return
            words = competition.record(fixture, game, ranked)
            if screen:
                league = isinstance(competition, League)
                if competition.done():
                    what = "final table" if league else "winner"
                else:
                    what = "table" if league else "draw"
                keys = [("SPACE", "the " + what), ("ESCAPE", "stop"), ("Q", "sound")]
                if screen.results(ranked, keys, WAIT_RESULTS, "the %s in" % what, progress + " over",
                                  words) == KEY_ESCAPE:
                    return
            else:
                print("%s, %s, %s: %s%s" % (competition.title, stage, arena.name, ", ".join(
                    "%s %d" % (body.name, body.points) for body in ranked), "; " + words if words else ""))
        champion = competition.champion()
        if champion:
            titles[champion.name] = titles.get(champion.name, 0) + 1
        if not screen:
            print_competition(competition, champion)
            return
        if screen.final(competition, champion, titles, again, WAIT_FINAL, arena) == KEY_ESCAPE or not again:
            return


def print_competition(competition, champion):
    if isinstance(competition, League):
        print("%-9s %4s %4s %4s %5s %6s" % ("", "P", "W", "K", "pts", "score"))
        for e in competition.table():
            print("%-9s %4d %4d %4d %5d %6d" % (e.name, e.played, e.wins, e.kills, e.beaten, e.score))
    what = competition.title.lower()
    print("%s wins the %s" % (champion.name, what) if champion else "the %s is shared" % what)


def main(argv):
    args = argv[1:]
    arena_name = DEFAULT_ARENA
    seed = 1
    ticks = TICKS
    seconds = SECONDS
    timing = False
    once = False
    ministry = True
    kind = None                 # or "league" or "tournament", of every robot named or in the directory
    size = None
    rounds = None
    arena_given = False
    checking = False
    names = []
    i = 0
    while i < len(args):
        # Panos takes words starting with - for options of its own, so options start with + as well
        if args[i][:1] == "+":
            args[i] = "-" + args[i][1:]
        if args[i] == "-a":
            arena_name = args[i + 1]
            arena_given = True
            i += 2
        elif args[i] in ("-L", "-K"):
            kind = "league" if args[i] == "-L" else "tournament"
            i += 1
        elif args[i] == "-r":
            size = int(args[i + 1])
            i += 2
        elif args[i] == "-R":
            rounds = int(args[i + 1])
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
        elif args[i] == "-V":
            print("Class Warfare %s" % VERSION)
            return
        elif args[i] == "-c":
            checking = True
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
    if checking:
        check(filenames)
        return
    choosing = dirname is not None and sprites is not None and not once and kind is None

    # The arenas, each an Arena, or why it can't be read; the one named first
    arenas_dirname = beside_game(game_filename, "arenas")
    arenas = []
    Cover.find()
    arena_filenames = arena_files(arenas_dirname)
    for filename in arena_filenames:
        Cover.say("Reading the arenas: %d of %d" % (len(arenas) + 1, len(arena_filenames)))
        try:
            arenas.append(Arena(filename))
            collect_garbage()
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
    if not choosing and kind is None:
        filenames = filenames[:MAX_ROBOTS] if dirname is not None else filenames
    loaded = {}
    working = [a for a in arenas if isinstance(a, Arena)]

    def classes_of(files, most=MAX_ROBOTS):
        classes = []
        for filename in files:
            if filename not in loaded:
                loaded[filename] = load(filename)
                collect_garbage()
            classes += loaded[filename]
        if most and len(classes) > most:
            raise ValueError("at most %d robots" % most)
        return classes

    if kind is not None:
        # A league or a tournament of them all, set from the command line: on the screen, a new one as each ends,
        # unless +b; without, one, printed
        try:
            classes = classes_of(filenames, None)
        except ValueError as e:
            print("classwar: %s" % e)
            return
        if len(classes) < 2:
            print("classwar: a %s needs two robots or more" % kind)
            return
        i = working.index(arenas[arena])
        used = [arenas[arena]] if arena_given else working[i:] + working[:i]
        most = min(MAX_ROBOTS, len(classes), min(len(a.starts) for a in used))
        size = max(2, min(most, size or (most if kind == "league" else 2)))
        rounds = rounds or league_rounds(len(classes), size, len(working))
        make = competition_maker(kind, classes, size, rounds)
        screen = Screen() if sprites is not None else None
        if screen:
            screen.open()
        try:
            compete(make, used, seed, ticks, timing, seconds, ministry, screen, not once)
        finally:
            if screen:
                screen.close()
        return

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
                    chosen, arena, kind = choice
                    files = [filenames[i] for i in chosen]
                    message = None
                if kind is not None:
                    try:
                        if any(filename not in loaded for filename in files):
                            screen.text(1, 1, WALL_COLOUR, "Reading the robots...", 23)
                        classes = classes_of(files, None)
                    except Exception as e:
                        message = "%s: %s" % (type(e).__name__, e)
                        continue
                    settings = set_up(screen, kind, len(classes), working, arenas[arena], seconds)
                    if settings is None:
                        continue
                    size, rounds, used, round_seconds, again = settings
                    compete(competition_maker(kind, classes, size, rounds), used, seed, ticks, timing,
                            round_seconds, ministry, screen, again)
                    continue
                if any(filename not in loaded for filename in files):
                    screen.text(1, 1, WALL_COLOUR, "Reading the robots...", 23)   # MicroPython compiles each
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
                again = [("SPACE", "choose again"), ("Q", "sound")] if choosing else \
                    [("SPACE", "fight again"), ("ESCAPE", "back to Panos"), ("Q", "sound")]
                key = screen.results(ranked, again)
                if key == KEY_ESCAPE and not choosing:
                    break
        finally:
            screen.close()
    # The last round's results, for the record: not after rounds played on the screen, which showed them, unless the
    # run was one round (+b) or timed (+T)
    if game is None or screen and not once and not timing:
        return
    print("%s, seed %d: %d ticks%s" % (game.arena_name, game.seed, game.tick, ", stopped" if game.stopped else ""))
    if timing:
        print("heap free: %d at the start, %d at the end" % tuple(game.heap))
        print("cs: battle %d: thinking %d, moving %d, showing %d" % (
            game.ended - game.begun, game.times[0], game.times[1], game.times[2]))
        print("turns (cs thinking): " + ", ".join("%s %d (%d)" % (body.name, body.turns, body.used)
                                                  for body in game.bodies))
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
