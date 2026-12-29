#!/usr/bin/env python3
"""Make a new robot from a template, ready to fight and to change.

    python3 tools/new-robot.py NAME [--dir DIRECTORY] [--bare] [--force]

writes DIRECTORY/NAME.py (by default robots/NAME.py): a class NAME, capitalised, a subclass of Robot, whose think()
already does something sensible, sweeping its turret, turning away from walls, firing at what it sees and getting out
of the Ministry of Engagement's way, with what a robot knows and the orders it can give listed in its comments, from
docs/robots.md. With --bare, a think() that does nothing, and the same comments. It won't write over a file that is
there, without --force.

NAME is the file's name on Panos too, robots.NAME-py, which ADFS keeps as a leaf of at most 10 characters: so NAME is
1 to 10 lower case letters and digits, beginning with a letter.
"""

import argparse
import re
import sys
from pathlib import Path

GAME_DIRPATH = Path(__file__).resolve().parent.parent
LONGEST_NAME = 10                               # ADFS's leaf names

WIDEST = 78                                     # the Panos editor's lines
HEADER = '''# {title}: a robot for Class Warfare. (Say here what it does.)
#
# What it knows, set before each turn (docs/robots.md says more):
#   self.x, self.y      its middle, in pixels, 0 to 255 from the left and
#                       the top
#   self.heading        the way its hull faces, in 256ths of a turn: 0 east,
#                       64 north, 128 west, 192 south
#   self.turret         the way its turret (gun and radar) faces, the same
#   self.health         100 to begin with; a hit takes 10
#   self.gun            ticks until the gun can fire: 0 when it can
#   self.targets        robots in its radar, nearest first, each (distance,
#                       bearing): bearing in 256ths of a turn from the
#                       turret, positive to the left
#   self.ahead          pixels it could drive straight ahead before a wall
#                       or a barrier, up to 160
#   self.bumped         whether it hit a wall, a barrier or a robot since
#                       its last turn
#   self.hurt           whether it was hit since its last turn
#   self.tick           the tick it is
#   self.warning        the Ministry of Engagement's warning, (x, y, radius,
#                       ticks), or None
#   self.wall(x, y)     whether a tank can't drive to a pixel of the arena:
#                       a wall or a barrier (water, wire) is there
#   self.threatened()   whether it is where the Ministry's shots may land
#
# Its orders, which stand until changed:
#   self.speed = n      pixels a tick, -1 to 3
#   self.turning = n    the hull's turn a tick, -8 (clockwise) to 8
#   self.turret_turning = n
#                       the turret's turn on the hull, -16 to 16
#   self.fire()         a bullet the way the turret faces, if self.gun is 0
#   self.escape()       orders to drive out of the Ministry's way
'''

SENSIBLE = '''
class {title}(Robot):
    def think(self):
        if self.threatened():
            self.escape()           # the Ministry's crosshairs on it: away
            return
        if self.ahead < 24 or self.bumped:
            # a wall ahead: turn, slowly
            self.speed = 1
            self.turning = 8
        else:
            self.speed = 2
            self.turning = 0
        if self.targets:
            # a robot in the radar: the turret onto it, firing when on it
            distance, bearing = self.targets[0]
            self.turret_turning = bearing
            if -3 <= bearing <= 3:
                self.fire()
        else:
            self.turret_turning = 10    # nothing seen: sweep
'''

BARE = '''
class {title}(Robot):
    def think(self):
        pass
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("name", help="the robot's name, and its file's: 1 to 10 lower case letters and digits")
    parser.add_argument("--dir", dest="dirpath", type=Path, default=GAME_DIRPATH / "robots",
                        help="where to write it, by default the game's robots directory")
    parser.add_argument("--bare", action="store_true", help="a think() that does nothing")
    parser.add_argument("--force", action="store_true", help="write over a robot that is there")
    arguments = parser.parse_args()
    name = arguments.name
    if not re.fullmatch(r"[a-z][a-z0-9]{0,%d}" % (LONGEST_NAME - 1), name):
        sys.exit(f"new-robot: {name!r}: a robot's name is 1 to {LONGEST_NAME} lower case letters and digits, "
                 "beginning with a letter (Panos keeps it as robots.NAME-py)")
    title = name.capitalize()
    filepath = arguments.dirpath / f"{name}.py"
    if filepath.exists() and not arguments.force:
        sys.exit(f"new-robot: {filepath} is there already (--force to write over it)")
    arguments.dirpath.mkdir(parents=True, exist_ok=True)
    text = HEADER.format(title=title) + (BARE if arguments.bare else SENSIBLE).format(title=title)
    assert max(len(line) for line in text.splitlines()) <= WIDEST, "new-robot: the template is too wide"
    filepath.write_text(text)
    print(f"new-robot: {filepath}, class {title}. Try it against the tracker:")
    print(f"    micropy classwar-mpy robots.{name}-py robots.tracker-py      on Panos, from a disc made with it")
    print(f"    micropython classwar.py {filepath} robots/tracker.py      on the Mac")

if __name__ == "__main__":
    main()
