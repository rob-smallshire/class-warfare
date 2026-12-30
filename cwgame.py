# Class Warfare: the arenas, a round, and leagues and tournaments.

from cwcommon import *
from cwrobot import *


class Body:
    """The game's own record of a robot; the engine keeps where it is."""

    def __init__(self, robot, index, name):
        self.robot = robot
        self.index = index
        self.name = name
        self.broken = None
        self.used = 0               # centiseconds spent thinking, on Panos, where they are counted
        self.turns = 0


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
        try:
            name, palette, self.walls, self.starts = cwengine.parse_arena(text)
        except ValueError as e:
            raise ValueError("%s: %s" % (filename, e))
        if name is not None:
            self.name = name
        if palette is not None:
            try:
                self.palette = tuple(int(word) for word in palette.split())
            except ValueError:
                self.palette = ()
            if len(self.palette) != 4:
                raise ValueError("%s: palette needs four colours" % filename)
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
        self.survival = self.least_survival = POINTS_ALIVE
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
        # Surviving, and being the last left, score at least POINTS_ALIVE and POINTS_LAST, and more if it takes more
        # to put every survivor above every robot destroyed
        self.least_survival = POINTS_ALIVE + (POINTS_LAST if alive == 1 and len(self.bodies) > 1 else 0)
        self.survival = survival_bonus(self.bodies, self.least_survival)
        for body in self.bodies:
            if body.alive:
                body.points += self.survival
        return sorted(self.bodies, key=lambda body: (body.points, body.alive, body.health), reverse=True)


def survival_bonus(bodies, least):
    """The points each survivor of a round gets for surviving, given BODIES' points for hits and kills: LEAST, or
    more when it takes more to put the lowest survivor one point above the best robot destroyed, so that a robot
    destroyed never finishes above one that survived"""
    survivors = [body.points for body in bodies if body.alive]
    destroyed = [body.points for body in bodies if not body.alive]
    if not survivors or not destroyed:
        return least
    return max(least, max(destroyed) - min(survivors) + 1)


def winner(ranked):
    """The robot with the most points, or None if two share them"""
    if len(ranked) > 1 and ranked[0].points > ranked[1].points:
        return ranked[0]
    return None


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


def arena_files(dirname):
    """The arenas' files in a directory, as robot_files"""
    suffix = "-arn" if os.sep == "." else ".arn"
    try:
        names = os.listdir(dirname)
    except (AttributeError, OSError):
        return []
    return sorted(dirname + os.sep + name for name in names if name.endswith(suffix))
