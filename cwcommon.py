# Class Warfare: what the game's parts share: the constants, the robots' colours, the clock, the random numbers,
# the cover, and the beeb and sprites modules, None where there are none. classwar.py runs the game.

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

VERSION = "2026.4"              # bump-my-version keeps it: see .bumpversion.toml
CELL = 8                        # pixels a side of a wall cell
COLS = ROWS = 32                # the arena: 256 pixels square, at the screen's left, the scores to its right
TICKS = 3000                    # the longest battle
SECONDS = 180                   # and the longest shown, which the clock counts down
MAX_ROBOTS = 6                  # three colours, two designs

# The score: each hit landed, each robot destroyed (by its shells: the Ministry's bombs score for no one), and
# surviving, and being the last left. The highest wins. Surviving and being last score more when a survivor needs it
# to finish above every robot destroyed (Game.result).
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


def colours(index):
    """Robot INDEX's design, ink and contrast"""
    return index // 3, 1 + index % 3, 0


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


def is_directory(name):
    try:
        return os.stat(name)[0] & 0o170000 == 0o040000
    except (AttributeError, OSError):
        return False
