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
# other systems - does too. classwar-mpy is the game compiled; its source, if installed, is in the directory
# source, and runs from the game's directory as micropy source.classwar-py, which starts minutes later.
#
# Without the sprites module (as in MicroPython on the host) one round runs without drawing, and only the result is
# printed: a directory gives its first six robots. See docs/robots.md for how to write a robot.
#
# The game is in modules, each compiled by itself: cwcommon, cwrobot, cwgame and cwscreen. This one runs it.

from cwcommon import *
from cwrobot import *
from cwgame import *
from cwscreen import *

def beside_game(game_filename, dirname):
    """The directory DIRNAME beside the game's own file, or else in the current directory: the source edition, in
    the game's directory source, is run from the game's directory, as micropy source.classwar-py"""
    i = game_filename.rfind(os.sep)
    beside = game_filename[:i + 1] + dirname if i >= 0 else dirname
    return beside if is_directory(beside) else dirname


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
        except ValueError as e:
            arenas.append(str(e))
    collect_garbage()               # once: cwengine.parse_arena leaves little garbage an arena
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

    def classes_of(files, most=MAX_ROBOTS, screen=None):
        """The robots FILES define, each file read once; on SCREEN, if given, which is being read, one by one, as
        MicroPython compiles each, which takes a while"""
        unread = [filename for filename in files if filename not in loaded]
        for number, filename in enumerate(unread, 1):
            index = filenames.index(filename) if filename in filenames else None
            if screen:
                screen.reading(number, len(unread), robot_name(filename), index)
            loaded[filename] = load(filename)
            collect_garbage()
            if screen:
                screen.reading(number, len(unread), robot_name(filename), index, done=True)
        classes = []
        for filename in files:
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
                        classes = classes_of(files, None, screen)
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
                try:
                    classes = classes_of(files, screen=screen)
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
    if game.survival > game.least_survival:
        print("surviving scored %d" % game.survival)
    if game.operations:
        print("the Ministry of Engagement bombed %d zone%s" % (game.operations, "" if game.operations == 1 else "s"))


main(sys.argv)
