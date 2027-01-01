# Class Warfare: the screens: the font, the logo, choosing, setting up, the round's side, and the results.

from cwcommon import *
from cwgame import *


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


def centred(words, width=8):
    return ("%" + "-%ds" % width) % (" " * ((width - len(words)) // 2) + words)


# Leagues and tournaments: rounds one after another, chosen and scored by the game, for as many robots as are
# taken, more than a round holds if need be; and, for a demo, a new season or tournament when one ends.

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

    def reading(self, number, count, name, index=None, done=False):
        """The robots being read, NUMBER of COUNT, NAME: said at the top and under the frames, and, if INDEX, its line on
        the choosing screen lit while it is read, then put back once DONE"""
        line = getattr(self, "choice_line", None)
        if done:
            if line and index is not None:
                line(index, False)
            return
        words = "Reading robot %d of %d" % (number, count)
        self.text(1, 1, WALL_COLOUR, words + "." * max(0, min(3, 23 - len(words))), 23)    # fewer dots if need be
        self.message(name)
        if line and index is not None:
            if number == 1:
                line(self.choice_state["cursor"], False)    # the cursor's light out, while the robots are lit in turn
            line(index, True)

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

        def line(i, lit=None):
            """Robot I's line, if it is in view: lit if LIT, or, if LIT is None, if the cursor is on it"""
            first = state["first"]
            if not first <= i < first + shown:
                return
            taken = i in chosen
            order = chosen.index(i) if taken else None
            ink = colours(order)[1] if taken else WALL_COLOUR
            mark = (str(order + 1) if order < 9 else "+") if taken else " "
            if lit or lit is None and i == state["cursor"]:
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

        self.choice_line = line             # for reading(), as the robots chosen are read
        self.choice_state = state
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
        # The screen under the tanks is new: the host is to save it afresh, and put back none of what it saved in an
        # earlier round. It drops that round's tanks and bullets too, so that none is drawn again where it was; this
        # round's come back with their first targets, jumped to their starts. Before start: a field between the two
        # would draw the earlier round's where they were, and forget would then leave them on the screen
        sprites.forget()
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
            if game.survival > game.least_survival:
                self.text(2, row + 2, TEXT_COLOUR, "Surviving scored %d" % game.survival)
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
