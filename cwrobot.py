# Class Warfare: what a robot is given, the Robot class and the functions its file can use; loading a robot's file;
# and checking a robot without a round (+c).

from cwcommon import *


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
