#!/usr/bin/env python3
"""Make an arena's picture, the background the game puts into the screen before a round.

    uv run --with pillow python tools/make-arena.py draw ARENA THEME [--out PICTURE.png] [--seed N]
    uv run --with pillow python tools/make-arena.py convert ARENA [PICTURE.png] [--preview PREVIEW.png]

ARENA is an arena's file, such as arenas/bloc.arn (classwar.py's Arena says what is in one). An arena's picture is
256 by 256 pixels in MODE 1, text columns 0 to 31, in the arena's four colours. The screen shows its pixels twice as
wide as they are tall, so a picture drawn square, at any size, is squeezed to 256 by 256 as it is converted.

draw paints a picture from the arena's walls in a theme (see THEMES): the walls as blocks seen from above and a
little to the south, their tops textured and their south faces showing, shadows, and things on the floor; the floor
mostly its own colour, the palette's first, so the tanks show on it. It writes PICTURE.png, by default art/arenas/NAME.png, square, at 512 by 512.

convert gives each pixel of the picture (by default art/arenas/NAME.png) the nearest of the arena's colours, and
writes the arena's picture file beside it, NAME.art: the screen's bytes, 32 text rows of 512 (32 character cells, 8
bytes down each, a byte 4 pixels, the left in bits 7 and 3), run-length coded as sprites.picture takes them:
    1 to &7F, then that many bytes            the bytes
    &81 to &FF, then a byte                   the byte, &01 to &7F times
With --preview, the picture as the screen shows it, with the arena's wall cells outlined in white and its starts
marked, to check that the walls drawn are where the game has them: a tank stops at a wall cell, and only there.
"""

import argparse
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw

GAME_DIRPATH = Path(__file__).resolve().parent.parent
COLS = ROWS = 32
CELL = 8
SIZE = COLS * CELL
GRID = "#~. 123456"
# The BBC Micro's physical colours, as VDU 19 numbers them
PHYSICAL_RGB = ((0, 0, 0), (255, 0, 0), (0, 255, 0), (255, 255, 0), (0, 0, 255), (255, 0, 255), (0, 255, 255),
                (255, 255, 255))


class Arena:
    """An arena's file, read as classwar.py's Arena reads it"""

    def __init__(self, filepath):
        self.filepath = Path(filepath)
        self.name = self.filepath.stem
        self.palette = (0, 1, 3, 6)
        rows = []
        for line in self.filepath.read_text().splitlines():
            line = line.rstrip()
            words = line.split()
            if len(line) == COLS and not line.strip(GRID):
                rows.append(line)
            elif words and words[0] == "name":
                self.name = line[4:].strip()
            elif words and words[0] == "palette":
                self.palette = tuple(int(word) for word in words[1:])
        if len(rows) != ROWS or len(self.palette) != 4:
            raise SystemExit(f"make-arena: {filepath}: {len(rows)} rows of cells and {len(self.palette)} colours")
        self.rows = rows
        self.starts = {}
        for r, row in enumerate(rows):
            for c, ch in enumerate(row):
                if ch.isdigit():
                    self.starts[int(ch)] = (c * CELL + CELL // 2, r * CELL + CELL // 2)
        self.colours = [PHYSICAL_RGB[p] for p in self.palette]

    def wall(self, c, r):
        return not (0 <= c < COLS and 0 <= r < ROWS) or self.rows[r][c] == "#"

    def barrier(self, c, r):
        """A barrier's cell: water, wire, a ditch, which a tank can't cross but shells and the radar pass over"""
        return 0 <= c < COLS and 0 <= r < ROWS and self.rows[r][c] == "~"

    def picture_filepath(self):
        return self.filepath.with_suffix(".art")


# Painting: a picture is a bytearray of SIZE * SIZE colours, 0 to 3

BAYER = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))


def dots(x, y, level):
    """Whether pixel (x, y) is lit in an ordered dither of LEVEL sixteenths"""
    return BAYER[y & 3][x & 3] < level


def noise(x, y, seed=0):
    """A number 0 to 1 that changes from pixel to pixel but is the same each time"""
    h = (x * 374761393 + y * 668265263 + seed * 2246822519) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return (h ^ (h >> 16)) / 0xFFFFFFFF


def smooth_noise(x, y, scale, seed=0):
    """Noise that changes over SCALE pixels"""
    gx, gy = x / scale, y / scale
    x0, y0 = int(gx), int(gy)
    fx, fy = gx - x0, gy - y0
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b = noise(x0, y0, seed), noise(x0 + 1, y0, seed)
    c, d = noise(x0, y0 + 1, seed), noise(x0 + 1, y0 + 1, seed)
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


class Canvas:
    def __init__(self, arena):
        self.arena = arena
        self.pixels = bytearray(SIZE * SIZE)

    def get(self, x, y):
        return self.pixels[y * SIZE + x] if 0 <= x < SIZE and 0 <= y < SIZE else 0

    def put(self, x, y, colour):
        if 0 <= x < SIZE and 0 <= y < SIZE:
            self.pixels[y * SIZE + x] = colour

    def wall_at(self, x, y):
        return self.arena.wall(x // CELL, y // CELL) if 0 <= x < SIZE and 0 <= y < SIZE else True

    def barrier_at(self, x, y):
        return 0 <= x < SIZE and 0 <= y < SIZE and self.arena.barrier(x // CELL, y // CELL)

    def rect(self, left, top, right, bottom, colour):
        for y in range(top, bottom + 1):
            for x in range(left, right + 1):
                self.put(x, y, colour)

    def sprite(self, left, top, rows, colours):
        """A little picture: ROWS of characters, each a key of COLOURS, or anything else to leave the pixel"""
        for dy, row in enumerate(rows):
            for dx, ch in enumerate(row):
                if ch in colours:
                    self.put(left + dx, top + dy, colours[ch])


def components(arena, kind=None):
    """The walls as groups of joined cells, each a set of (c, r), the edge's group first; or, with KIND
    arena.barrier, the barriers"""
    kind = kind or arena.wall
    seen, groups = set(), []
    for r in range(ROWS):
        for c in range(COLS):
            if kind(c, r) and (c, r) not in seen:
                group, todo = set(), [(c, r)]
                seen.add((c, r))
                while todo:
                    cc, rr = todo.pop()
                    group.add((cc, rr))
                    for nc, nr in ((cc + 1, rr), (cc - 1, rr), (cc, rr + 1), (cc, rr - 1)):
                        if 0 <= nc < COLS and 0 <= nr < ROWS and kind(nc, nr) and (nc, nr) not in seen:
                            seen.add((nc, nr))
                            todo.append((nc, nr))
                groups.append(group)
    groups.sort(key=lambda group: (0, 0) not in group)
    return groups


def bounds(group):
    cs = [c for c, r in group]
    rs = [r for c, r in group]
    return min(cs), min(rs), max(cs), max(rs)


# The walls as blocks. Each wall pixel is top or face: face if a wall's open south side is within FACE pixels below.

FACE = 5


def wall_shape(canvas, x, y):
    """(part, u, v): part 'top' or 'face'; for a face, v its row from the top of the face, 0 to FACE - 1"""
    for k in range(1, FACE + 1):
        if not canvas.wall_at(x, y + k):
            return "face", x, FACE - k
    return "top", x, y


def edge_of_top(canvas, x, y):
    """Which open sides the top pixel (x, y) is on the edge of: a set of n, w, e (the south edge is the face)"""
    sides = set()
    if not canvas.wall_at(x, y - 1):
        sides.add("n")
    if not canvas.wall_at(x - 1, y):
        sides.add("w")
    if not canvas.wall_at(x + 1, y):
        sides.add("e")
    return sides


def paint_shadows(canvas, colour, level, length=5):
    """Dots on the floor to the south and east of the walls"""
    for y in range(SIZE):
        for x in range(SIZE):
            if canvas.wall_at(x, y):
                continue
            for k in range(1, length + 1):
                if canvas.wall_at(x - k, y - k // 2) and canvas.wall_at(x - k, y - k // 2 - 1):
                    if dots(x, y, level - k):
                        canvas.put(x, y, colour)
                    break


def paint_patches(canvas, colour, density, scale, threshold, seed, level=6):
    """Dithered patches on the floor, of COLOUR, where smooth noise is above THRESHOLD, away from the walls' feet"""
    for y in range(SIZE):
        for x in range(SIZE):
            if canvas.wall_at(x, y) or canvas.get(x, y):
                continue
            n = smooth_noise(x, y, scale, seed)
            if n > threshold:
                deeper = min(16, level + int((n - threshold) * density))
                if dots(x, y, deeper) and noise(x, y, seed + 9) < 0.85:
                    canvas.put(x, y, colour)


def bricks(x, y, mortar, brick, width=8, height=4, speckle=0.0, seed=0, dark=None):
    """A brick wall's pixel"""
    row = y // height
    if y % height == height - 1:
        return mortar
    if (x + (width // 2 if row % 2 else 0)) % width == width - 1:
        return mortar
    if speckle and noise(x, y, seed) < speckle:
        return dark if dark is not None else mortar
    return brick


def circle_pixels(cx, cy, radius):
    for y in range(int(cy - radius), int(cy + radius) + 1):
        for x in range(int(cx - radius), int(cx + radius) + 1):
            if (x - cx) ** 2 + (y - cy) ** 2 <= radius * radius:
                yield x, y


# Themes: each paints a whole picture, its colours 1 to 3 meaning what the arena's palette makes them

def paint_cylinder(canvas, cx, cy, radius, body, light, trim, seed):
    """A round tank seen from above: a lit dome inside a riveted rim, a hatch, its shadow to the south east"""
    for x, y in circle_pixels(cx + radius * 0.3, cy + radius * 0.3, radius):
        if not canvas.wall_at(x, y) and canvas.get(x, y):
            canvas.put(x, y, 0)
    for x, y in circle_pixels(cx, cy, radius):
        d = math.hypot(x - cx, y - cy)
        lx, ly = (x - cx) / radius, (y - cy) / radius
        if d > radius - 1:
            colour = 0
        elif d > radius - 3:
            angle = math.atan2(y - cy, x - cx)
            colour = trim if int((angle + math.pi) * radius / 3) % 3 == 0 and d < radius - 1.5 else body
        else:
            shine = -(lx * 0.6 + ly * 0.8) + (1 - (lx * lx + ly * ly)) * 0.5
            if 0.38 < math.hypot(lx + 0.3, ly + 0.35) < 0.48 and lx < -0.05 and ly < 0.1:
                colour = light                      # the highlight
            elif shine > 0.7:
                colour = body if dots(x, y, 12) else light
            elif shine > -0.1:
                colour = body
            elif shine > -0.5:
                colour = body if dots(x, y, 8) else 0
            else:
                colour = body if dots(x, y, 3) else 0
        canvas.put(x, y, colour)
    hatch = ("..000..", ".0ttt0.", "0tt0tt0", "0t000t0", "0tt0tt0", ".0ttt0.", "..000..")
    canvas.sprite(int(cx + radius * 0.25), int(cy - radius * 0.1), hatch, {"0": 0, "t": trim})


def paint_conveyor(canvas, pixels, frame, roller, hazard, seed):
    """A shape as a conveyor: a hazard-striped frame, rollers across, crates riding on it"""
    rnd = random.Random(seed)
    depth = depth_in(pixels)
    xs = [x for x, y in pixels]
    ys = [y for x, y in pixels]
    across_x = max(xs) - min(xs) >= max(ys) - min(ys)
    for (x, y), d in depth.items():
        below = next((k for k in range(1, 5) if (x, y + k) not in pixels), None)
        if d == 1:
            colour = 0
        elif below is not None:
            colour = hazard if ((x + y) // 2) % 2 == 0 else 0
        elif d <= 3:
            colour = hazard if ((x + y) // 3) % 2 == 0 else 0
        else:
            t = x if across_x else y
            phase = t % 4
            colour = roller if phase == 1 else (frame if phase == 2 and dots(x, y, 8) else 0 if phase == 3 else
                                                roller if dots(x, y, 6) else 0)
        canvas.put(x, y, colour)
    inner = [p for p, d in depth.items() if d > 5]
    for _ in range(max(1, len(inner) // 160)):
        x, y = rnd.choice(inner)
        w, h = rnd.randrange(7, 11), rnd.randrange(6, 9)
        if all(depth.get((x + dx, y + dy), 0) > 4 for dx in (0, w) for dy in (0, h)):
            for yy in range(y, y + h + 1):
                for xx in range(x, x + w + 1):
                    edge = xx in (x, x + w) or yy in (y, y + h)
                    canvas.put(xx, yy, 0 if edge else frame if (xx - x == yy - y or xx - x == h - (yy - y))
                               else hazard if yy - y < 2 else frame if dots(xx, yy, 6) else hazard)


# A little font for slogans, Cyrillic capitals as 4 by 5 pixels
GLYPHS = {
    "С": ("0111", "1000", "1000", "1000", "0111"), "Л": ("0111", "0101", "0101", "0101", "1101"),
    "А": ("0110", "1001", "1111", "1001", "1001"), "В": ("1110", "1001", "1110", "1001", "1110"),
    "Т": ("1111", "0110", "0110", "0110", "0110"), "Р": ("1110", "1001", "1110", "1000", "1000"),
    "У": ("1001", "1001", "0111", "0001", "1110"), "Д": ("0110", "0110", "0110", "1111", "1001"),
    "М": ("1001", "1111", "1111", "1001", "1001"), "И": ("1001", "1011", "1101", "1001", "1001"),
    "Ю": ("1010", "1101", "1101", "1101", "1010"), " ": ("0000",) * 5,
}


def paint_words(canvas, left, top, words, colour):
    x = left
    for ch in words:
        for dy, row in enumerate(GLYPHS[ch]):
            for dx, bit in enumerate(row):
                if bit == "1":
                    canvas.put(x + dx, top + dy, colour)
        x += 5


def star_points(cx, cy, radius, inner=0.42, turn=-math.pi / 2):
    return [(cx + math.cos(turn + k * math.pi / 5) * (radius if k % 2 == 0 else radius * inner),
             cy + math.sin(turn + k * math.pi / 5) * (radius if k % 2 == 0 else radius * inner)) for k in range(10)]


def inside_polygon(x, y, points):
    inside = False
    for i in range(len(points)):
        (x0, y0), (x1, y1) = points[i], points[i - 1]
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            inside = not inside
    return inside


def paint_star(canvas, cx, cy, radius, fill, light, edge):
    """A five-pointed star, each arm lit on one side, embossed"""
    points = star_points(cx, cy, radius)
    for y in range(int(cy - radius) - 1, int(cy + radius) + 2):
        for x in range(int(cx - radius) - 1, int(cx + radius) + 2):
            if inside_polygon(x + 0.5, y + 0.5, points):
                near_edge = not all(inside_polygon(x + 0.5 + dx, y + 0.5 + dy, points)
                                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                angle = math.atan2(y + 0.5 - cy, x + 0.5 - cx) + math.pi / 2
                arm = (angle % (2 * math.pi / 5)) / (2 * math.pi / 5)       # across an arm, 0 to 1
                if near_edge:
                    colour = edge
                elif arm < 0.5:
                    colour = light if dots(x, y, 9) else fill
                else:
                    colour = fill
                canvas.put(x, y, colour)


def theme_bloc(canvas, arena, seed):
    """A square in a 1970s Soviet town: concrete panel blocks round it, rows of windows, a red banner; fences with
    barbed wire; concrete barriers with stencilled stars; a monument to the red star in the middle; cracked
    concrete, and the lines for parades"""
    red, yellow, concrete = 1, 2, 3
    rnd = random.Random(seed)
    groups = components(arena)
    # The ground: concrete slabs' seams, here and there; cracks; the parade lines round the middle
    for y in range(SIZE):
        for x in range(SIZE):
            if canvas.wall_at(x, y):
                continue
            seam = y % 32 == 0 or x % 32 == 0
            if seam and smooth_noise(x, y, 40.0, seed) > 0.62 and dots(x, y, 6):
                canvas.put(x, y, concrete)
            elif smooth_noise(x, y, 14.0, seed + 6) > 0.74 and dots(x, y, 2):
                canvas.put(x, y, concrete)
    for _ in range(14):                              # cracks, wandering
        x, y = rnd.randrange(16, SIZE - 16), rnd.randrange(16, SIZE - 16)
        for _ in range(rnd.randrange(10, 30)):
            if not canvas.wall_at(x, y):
                canvas.put(x, y, concrete)
            x += rnd.choice((-1, 0, 1, 1))
            y += rnd.choice((-1, 0, 1))
    middle = SIZE // 2
    for k in range(-56, 57):                        # dashed lines, a square round the monument
        if (k // 4) % 2 == 0:
            for x, y in ((middle + k, middle - 56), (middle + k, middle + 55), (middle - 56, middle + k),
                         (middle + 55, middle + k)):
                if not canvas.wall_at(x, y):
                    canvas.put(x, y, yellow)

    def panels(x, y):
        """Prefabricated concrete: big panels, seamed, speckled"""
        if y % 12 == 0 or x % 20 == 0:
            return 0
        return concrete if noise(x, y, seed) > 0.12 else 0

    monument = None
    for index, group in enumerate(groups):
        left, top, right, bottom = bounds(group)
        width, height = right - left + 1, bottom - top + 1
        pixels = group_pixels(group)
        if index > 0 and width >= 4 and height >= 4 and len(group) == width * height:
            monument = ((left + right + 1) * CELL / 2, (top + bottom + 1) * CELL / 2, width * CELL / 2)
            continue
        if index == 0:
            # The panel blocks: the top and bottom bands, tall faces with windows; the sides, fences
            band = {(x, y) for x, y in pixels if y < 3 * CELL or y >= SIZE - 3 * CELL or x < CELL or x >= SIZE - CELL}
            paint_bed(canvas, band, concrete, red, panels, seed, rim=2, face_height=12)
            for x, y in band:
                if (x, y + 1) not in band and (x, y - 12) in band and y < SIZE - 2 and x > CELL + 2 and \
                        x < SIZE - CELL - 3:
                    # The face: concrete, with two rows of windows, a few lit, and a dark band at its foot
                    for v in range(12):
                        canvas.put(x, y - 11 + v, concrete if dots(x, y + v, 13) else 0)
                    for top, row in ((1, 0), (6, 1)):
                        column = x // 7
                        lit = noise(column, row + y // 64, seed + 3) < 0.3
                        if x % 7 in (1, 2, 3, 4):
                            for v in range(3):
                                inner = x % 7 in (2, 3) and v == 1
                                canvas.put(x, y - 11 + top + v, yellow if lit and (v < 2 or x % 7 != 4) else
                                           (concrete if inner and not lit and row == 0 else 0))
                        elif x % 7 == 6 and row == 1:
                            canvas.put(x, y - 11 + top + 3, red)               # a balcony's edge
                    canvas.put(x, y, 0)
            fence = pixels - band
            for x, y in fence:
                canvas.put(x, y, 0)
            for x, y in fence:
                u = x % CELL
                if y % 14 == 0 and 1 <= u <= 6:
                    canvas.put(x, y, yellow)                                    # posts
                elif 2 <= u <= 5 and ((x + y) % 4 == 0 or (x - y) % 4 == 0):
                    canvas.put(x, y, concrete)                                  # the mesh
                elif u in (0, 7) and (y // 2) % 3 != 0:
                    canvas.put(x, y, yellow if (y + u) % 5 < 2 else 0)          # barbed wire coils
            # The banner across the top block's face, and its slogan
            bx = middle - 46
            for y in range(4, 15):
                for x in range(bx, bx + 92):
                    canvas.put(x, y, red if 0 < x - bx < 91 and 4 < y < 14 else 0)
            paint_words(canvas, bx + 4, 7, "СЛАВА ТРУДУ", yellow)
            paint_star(canvas, bx + 85, 9, 4.5, yellow, yellow, yellow)
            paint_star(canvas, bx + 6 + 92 - 98, 9, 0, red, red, red)
            # Floodlights on the roofs
            for fx in (30, SIZE - 30):
                canvas.sprite(fx - 5, 2, ("y0.0y", "yy0yy", "..0..", "..0.."), {"y": yellow, "0": 0})
            continue
        # The barriers: concrete, a red base, a star stencilled on top
        paint_bed(canvas, rounded(pixels, 3), concrete, red, panels, seed, rim=2, face_height=5)
        cells = sorted(group)
        corner = max(cells, key=lambda cell: sum((cell[0] + dc, cell[1] + dr) in group
                                                for dc in (-1, 0, 1) for dr in (-1, 0, 1)))
        paint_star(canvas, corner[0] * CELL + 4, corner[1] * CELL + 2, 4.5, red, red, red)
    paint_barriers(canvas, arena, "fence", (yellow, concrete, yellow))     # barbed wire
    if monument:
        cx, cy, half = monument
        for step in range(4):                        # the plinth's steps, wider than its block
            size = half + 7 - step * 4
            for y in range(int(cy - size), int(cy + size)):
                for x in range(int(cx - size), int(cx + size)):
                    on_edge = min(x - (cx - size), (cx + size) - 1 - x, y - (cy - size), (cy + size) - 1 - y) < 1
                    south = y >= cy + size - 2
                    canvas.put(x, y, 0 if on_edge else red if south and step == 0 else
                               concrete if not dots(x, y, 2 + step * 2) else 0)
        for y in range(int(cy - half + 6), int(cy + half - 6)):
            for x in range(int(cx - half + 6), int(cx + half - 6)):
                canvas.put(x, y, red if dots(x, y, 12) else 0)
        paint_star(canvas, cx, cy - 1, half + 1, red, yellow, 0)
        paint_shadows(canvas, concrete, 6)


def group_pixels(group):
    return {(x, y) for c, r in group for y in range(r * CELL, r * CELL + CELL) for x in range(c * CELL, c * CELL + CELL)}


def rounded(pixels, radius=3):
    """A shape's pixels with its corners rounded off, inner and outer: those with more than half a disc about them
    inside"""
    xs = [x for x, y in pixels]
    ys = [y for x, y in pixels]
    disc = [(dx, dy) for dy in range(-radius, radius + 1) for dx in range(-radius, radius + 1)
            if dx * dx + dy * dy <= radius * radius + radius]
    out = set()
    for y in range(min(ys) - radius, max(ys) + radius + 1):
        for x in range(min(xs) - radius, max(xs) + radius + 1):
            if sum((x + dx, y + dy) in pixels for dx, dy in disc) * 2 > len(disc):
                out.add((x, y))
    return out


def depth_in(pixels, most=8):
    """How far in each pixel of a shape is, 1 at its edge, counted to MOST"""
    depth, edge = {}, []
    for x, y in pixels:
        if any(p not in pixels for p in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))):
            depth[(x, y)] = 1
            edge.append((x, y))
    frontier = edge
    for d in range(2, most + 1):
        nxt = []
        for x, y in frontier:
            for p in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if p in pixels and p not in depth:
                    depth[p] = d
                    nxt.append(p)
        frontier = nxt
    for p in pixels:
        depth.setdefault(p, most)
    return depth


def paint_bed(canvas, pixels, cap, face, inside, seed, rim=3, face_height=4):
    """A shape as a raised bed seen from above and a little south: a rim of capstones, a brick face where it drops
    to the floor on the south, and INSIDE(x, y) within"""
    depth = depth_in(pixels)
    for (x, y), d in depth.items():
        below = next((k for k in range(1, face_height + 1) if (x, y + k) not in pixels and y + k < SIZE), None)
        if below is not None:
            v = face_height - below
            colour = 0 if v == face_height - 1 or (x - 1, y) not in pixels or (x + 1, y) not in pixels else \
                bricks(x, v, 0, face, 6, 2)
        elif d <= rim:
            across = (x - rim, y) in pixels and (x + rim, y) in pixels and depth.get((x, y - rim), 9) <= rim * 2 \
                and ((x, y - 2) not in pixels or (x, y + 2 + face_height) not in pixels or d < rim)
            joint = (x % 7 == 0) if across else (y % 6 == 0)
            colour = 0 if joint or d == 1 and noise(x, y, seed) < 0.15 else cap
        else:
            colour = inside(x, y)
        canvas.put(x, y, colour)


def paint_canopy(canvas, cx, cy, radius, light, mid, shade, seed, shadow=None):
    """A tree seen from above: a crown of leaf clumps, irregular at its edge, lit from the north west, with its
    shadow (if SHADOW, the floor's pixels it darkens to black) to the south east"""
    rnd = random.Random(seed)
    clumps = [(cx, cy, radius * 0.55)]
    for _ in range(int(radius * 1.6)):
        angle = rnd.uniform(0, 2 * math.pi)
        dist = radius * math.sqrt(rnd.uniform(0.05, 1.0)) * 0.72
        clumps.append((cx + math.cos(angle) * dist, cy + math.sin(angle) * dist, radius * rnd.uniform(0.22, 0.4)))
    clumps.sort(key=lambda clump: clump[1] + clump[0] * 0.3)
    owner = {}
    for index, (x0, y0, r) in enumerate(clumps):
        for x, y in circle_pixels(x0, y0, r):
            owner[(x, y)] = index
    if shadow is not None:
        for x, y in owner:
            sx, sy = x + int(radius * 0.35), y + int(radius * 0.3)
            if not canvas.wall_at(sx, sy) and (sx, sy) not in owner:
                shadow.add((sx, sy))
    for (x, y), index in owner.items():
        x0, y0, r = clumps[index]
        lx, ly = (x - x0) / r, (y - y0) / r
        local = -(lx * 0.6 + ly * 0.8)
        whole = -((x - cx) * 0.6 + (y - cy) * 0.8) / radius
        rim = lx * lx + ly * ly
        value = local * 0.6 + whole * 0.45 + (noise(x, y, seed) - 0.5) * 0.3 - 0.12
        if rim > 0.7 and local < 0.15:
            colour = 0 if dots(x, y, 11) else shade     # the dark gap below a clump
        elif value > 0.55:
            colour = light if dots(x, y, 11) else mid
        elif value > 0.05:
            colour = mid if not dots(x, y, 2) else light
        elif value > -0.35:
            colour = mid if dots(x, y, 9) else shade
        else:
            colour = shade if dots(x, y, 7) else 0
        canvas.put(x, y, colour)
    for x, y in owner:                                   # an outline where the crown meets the ground
        for p in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if p not in owner and 0 <= p[0] < SIZE and 0 <= p[1] < SIZE and canvas.wall_at(*p) is False \
                    and canvas.get(*p) != 0 and p[1] > y:
                canvas.put(p[0], p[1], 0)


def theme_garden(canvas, arena, seed):
    """A walled garden: raised beds of grass and flowers, rimmed with yellow capstones over red brick; trees for the
    smaller groups and the corners, their crowns free of the cells"""
    red, green, yellow = 1, 2, 3
    rnd = random.Random(seed)
    groups = components(arena)
    paint_patches(canvas, green, 18, 16.0, 0.62, seed + 5, level=3)

    def grass(x, y):
        if noise(x // 2, y // 2, seed + 11) < 0.05:
            return yellow
        if noise(x // 2, y // 2, seed + 12) < 0.025:
            return red
        return green if dots(x, y, 9) or noise(x, y, seed) < 0.2 else 0

    trees = []
    edge = groups[0]
    corners = [cell for cell in edge if (cell[0] < 5 or cell[0] > 26) and (cell[1] < 5 or cell[1] > 26)]
    for corner in ((2, 2), (29, 2), (2, 29), (29, 29)):
        near = [cell for cell in corners if abs(cell[0] - corner[0]) < 5 and abs(cell[1] - corner[1]) < 5]
        if len(near) > 6:
            trees.append((corner[0] * CELL + 4, corner[1] * CELL + 4, 26))
    paint_bed(canvas, rounded(group_pixels(edge), 4), yellow, red, grass, seed)
    for group in groups[1:]:
        left, top, right, bottom = bounds(group)
        width, height = right - left + 1, bottom - top + 1
        if width <= 4 and height <= 4:
            trees.append(((left + right + 1) * CELL / 2, (top + bottom + 1) * CELL / 2, max(width, height) * 5 + 2))
        else:
            paint_bed(canvas, rounded(group_pixels(group), 4), yellow, red, grass, seed)
    shadow = set()
    for n, (x, y, radius) in enumerate(trees):
        paint_canopy(canvas, x, y, radius, yellow, green, red, seed + n, shadow)
    for x, y in shadow:
        if canvas.get(x, y) and not canvas.wall_at(x, y) and not dots(x, y, 3):
            canvas.put(x, y, 0)
    for n, (x, y, radius) in enumerate(trees):        # the crowns again, over their neighbours' shadows
        paint_canopy(canvas, x, y, radius, yellow, green, red, seed + n)
    flower = (".y.", "yry", ".y.")
    for _ in range(30):
        x, y = rnd.randrange(8, SIZE - 8), rnd.randrange(8, SIZE - 8)
        if all(not canvas.wall_at(x + dx, y + dy) for dx in range(-2, 5) for dy in range(-2, 5)) and \
                smooth_noise(x, y, 16.0, seed + 5) > 0.58:
            canvas.sprite(x, y, flower, {"y": yellow, "r": red})
    paint_barriers(canvas, arena, "pond", (yellow, green, yellow, red))   # a lily pond


def theme_works(canvas, arena, seed):
    """A factory floor: magenta walls with cyan pipes, round tanks for the square blocks, conveyors for the long
    ones, grilles and oil on the floor"""
    panel, pipe, hazard = 1, 2, 3
    rnd = random.Random(seed)
    groups = components(arena)
    for _ in range(5):                              # grilles in the floor
        for _ in range(60):
            c, r = rnd.randrange(3, 26), rnd.randrange(3, 26)
            if all(not arena.wall(c + dc, r + dr) for dc in range(-1, 4) for dr in range(-1, 4)):
                cx, cy = c * CELL + 12, r * CELL + 12
                for x, y in circle_pixels(cx, cy, 11):
                    d = math.hypot(x - cx, y - cy)
                    canvas.put(x, y, pipe if d > 10 or ((x + y) % 5 == 0 or (x - y) % 5 == 0) and d < 9 else 0)
                break
    paint_patches(canvas, panel, 10, 18.0, 0.72, seed + 2, level=2)

    def top_of(x, y):
        if y % 16 == 0 or x % 24 == 0:
            return 0
        return panel if noise(x, y, seed) > 0.15 or not dots(x, y, 6) else 0

    def face_of(x, v):
        return 0 if v == FACE - 1 else hazard if ((x + v) // 3) % 2 == 0 else 0

    others = []
    for index, group in enumerate(groups):
        left, top, right, bottom = bounds(group)
        width, height = right - left + 1, bottom - top + 1
        full = len(group) == width * height
        if index > 0 and full and width >= 4 and height >= 4:
            paint_cylinder(canvas, (left + right + 1) * CELL / 2, (top + bottom + 1) * CELL / 2,
                           min(width, height) * CELL / 2 + 1, panel, hazard, pipe, seed + index)
        elif index > 0 and full and max(width, height) >= 3 * min(width, height) and min(width, height) >= 3:
            paint_conveyor(canvas, rounded(group_pixels(group), 2), panel, pipe, hazard, seed + index)
        else:
            others.append(group)
    walls = set().union(*others) if others else set()
    for y in range(SIZE):
        for x in range(SIZE):
            if (x // CELL, y // CELL) in walls:
                part, u, v = wall_shape(canvas, x, y)
                colour = face_of(x, v) if part == "face" else top_of(x, y)
                if part == "top" and edge_of_top(canvas, x, y):
                    colour = 0 if dots(x, y, 4) else panel
                canvas.put(x, y, colour)
    # Pipes along the walls: two cyan runs, bending round the corners of the edge's inside
    for offset in (3, 6):
        for x in range(SIZE):
            for y in range(SIZE):
                if (x // CELL, y // CELL) in walls and canvas.wall_at(x, y) and wall_shape(canvas, x, y)[0] == "top":
                    near = [canvas.wall_at(x + dx, y + dy) for dx, dy in ((0, offset), (0, -offset), (offset, 0), (-offset, 0))]
                    if not all(near) and all(canvas.wall_at(x + dx, y + dy) for dx, dy in
                                             ((0, offset - 1), (0, 1 - offset), (offset - 1, 0), (1 - offset, 0))):
                        canvas.put(x, y, pipe if (x + y) % 23 else hazard)
    paint_barriers(canvas, arena, "belt", (hazard, pipe, panel))              # conveyors
    paint_shadows(canvas, pipe, 5)


# The sun, low in the north west: the direction towards it, across and up
SUN = (-0.55, -0.7, 0.45)


def lit(height, x, y):
    """How lit a heightfield is at (x, y), 0 to 1: its slope's normal against the sun"""
    h = height.get((x, y), 0)
    gx = (height.get((x + 1, y), h) - height.get((x - 1, y), h)) / 2
    gy = (height.get((x, y + 1), h) - height.get((x, y - 1), h)) / 2
    normal = (-gx, -gy, 1.0)
    dot = sum(n * l for n, l in zip(normal, SUN))
    return max(0.0, dot / math.sqrt(sum(n * n for n in normal)) / math.sqrt(sum(l * l for l in SUN)))


def grey(x, y, value, white, grey_colour):
    """VALUE, 0 dark to 1 bright, as black, GREY_COLOUR and WHITE dithered"""
    level = int(value * 48)
    if level >= 32:
        return white if dots(x, y, level - 32) or level >= 46 else grey_colour
    if level >= 16:
        return grey_colour if dots(x, y, level - 16) or level >= 30 else 0
    return grey_colour if dots(x, y, level // 2) else 0


def paint_rock(canvas, pixels, white, grey_colour, seed, height_scale=1.6, shadows=None, dome=False):
    """A shape as rock, its height rising from its edge (or, if DOME, a boulder's rounded top), lumpy, lit by the
    sun; where it shades the ground to the south east, into SHADOWS"""
    depth = depth_in(pixels, 12)
    height = {}
    mx = sum(x for x, y in pixels) / len(pixels)
    my = sum(y for x, y in pixels) / len(pixels)
    reach = max(math.hypot(x - mx, y - my) for x, y in pixels) + 1
    for (x, y), d in depth.items():
        if dome:
            r = math.hypot(x - mx, y - my) / reach
            base = math.sqrt(max(0.0, 1 - r * r)) * reach * height_scale
        else:
            base = math.sqrt(min(d, 12)) * height_scale * 3
        height[(x, y)] = (base + smooth_noise(x, y, 9.0, seed) * (3 if dome else 9)
                          + smooth_noise(x, y, 4.0, seed + 1) * (2 if dome else 4) + noise(x, y, seed + 2) * 0.8)
    for (x, y) in pixels:
        value = lit(height, x, y)
        if depth[(x, y)] == 1 and value < 0.5:
            value *= 0.5
        canvas.put(x, y, grey(x, y, min(1.0, 0.12 + value * 1.05), white, grey_colour))
    if shadows is not None:
        for (x, y), h in height.items():
            for k in range(1, int(h * 1.1) + 2):
                sx, sy = int(x - SUN[0] * k * 1.2), int(y - SUN[1] * k * 1.2)
                if (sx, sy) not in pixels:
                    shadows.add((sx, sy))


def blob(group, seed, spill=3, wobble=4.0):
    """A group of cells as a lumpy shape: its cells, rounded, the edge moved in and out by up to SPILL pixels"""
    pixels = group_pixels(group)
    left, top, right, bottom = bounds(group)
    out = set()
    for y in range(top * CELL - spill, (bottom + 1) * CELL + spill):
        for x in range(left * CELL - spill, (right + 1) * CELL + spill):
            reach = (smooth_noise(x, y, wobble, seed) - 0.5) * 2 * spill
            near = min((abs(x - px) + abs(y - py) for px, py in
                        ((min(max(x, c * CELL), c * CELL + CELL - 1), min(max(y, r * CELL), r * CELL + CELL - 1))
                         for c, r in group)), default=99)
            inside = (x, y) in pixels
            if inside and reach > -spill * 0.6 or not inside and near <= reach:
                out.add((x, y))
    return rounded(out, 2)


def paint_crater(canvas, cx, cy, radius, white, grey_colour, seed):
    """A crater under a low sun: the near rim's shadow over most of it, its far wall a lit crescent, the rim's top
    catching the light on the sun's side, a little ejecta about it"""
    sx, sy = SUN[0], SUN[1]
    norm = math.hypot(sx, sy)
    sx, sy = sx / norm, sy / norm
    for y in range(int(cy - radius * 1.7), int(cy + radius * 1.7) + 1):
        for x in range(int(cx - radius * 1.7), int(cx + radius * 1.7) + 1):
            if canvas.wall_at(x, y):
                continue
            d = math.hypot(x - cx, y - cy)
            ux, uy = ((x - cx) / d, (y - cy) / d) if d else (0.0, 0.0)
            facing = ux * sx + uy * sy                          # 1 on the sun's side
            wobble = (noise(x, y, seed) - 0.5) * 0.2
            if d < radius:
                # In the near rim's shadow if, looking towards the sun, the rim is close
                shifted = math.hypot(x + sx * radius * 0.7 - cx, y + sy * radius * 0.7 - cy)
                if shifted > radius:
                    value = 0.0 if not dots(x, y, 1) else 0.2
                elif d > radius * 0.6:
                    value = 0.75 - facing * 0.3 + wobble      # the far wall, facing the sun
                else:
                    value = 0.45 + wobble
            elif d < radius + 1.5:
                if facing < 0.1:
                    continue
                value = 0.3 + facing * 0.6 + wobble            # the rim, on the sun's side
            else:
                fall = (radius * 1.7 - d) / (radius * 0.7)
                if noise(x, y, seed + 4) > 0.22 * fall:
                    continue
                value = 0.3 + wobble
            canvas.put(x, y, grey(x, y, max(0.0, min(1.0, value)), white, grey_colour))


def paint_lander(canvas, cx, cy, size, white, grey_colour, gold, shadows):
    """A lunar lander from above: an octagonal descent stage in crinkled foil, four legs out to their pads, the
    ascent stage on top with its hatch and dish"""
    half = size / 2
    legs = [(cx + dx * (half + 6), cy + dy * (half + 6)) for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1))]
    for fx, fy in legs:
        steps = int(max(abs(fx - cx), abs(fy - cy)))
        for t in range(steps):
            x = cx + (fx - cx) * t / steps
            y = cy + (fy - cy) * t / steps
            canvas.put(int(x), int(y), grey_colour)
            canvas.put(int(x) + 1, int(y), 0)
            shadows.add((int(x - SUN[0] * 6), int(y - SUN[1] * 6)))
        for x, y in circle_pixels(fx, fy, 2.6):
            canvas.put(x, y, white if x + y < fx + fy else grey_colour)
    corner = half * 0.42
    octagon = [(cx - half + corner, cy - half), (cx + half - corner, cy - half), (cx + half, cy - half + corner),
               (cx + half, cy + half - corner), (cx + half - corner, cy + half), (cx - half + corner, cy + half),
               (cx - half, cy + half - corner), (cx - half, cy - half + corner)]
    for y in range(int(cy - half) - 1, int(cy + half) + 2):
        for x in range(int(cx - half) - 1, int(cx + half) + 2):
            if not inside_polygon(x + 0.5, y + 0.5, octagon):
                continue
            edge = not all(inside_polygon(x + 0.5 + dx, y + 0.5 + dy, octagon) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            crinkle = smooth_noise(x, y, 2.5, 5) + (x - cx + y - cy) / size * -0.6
            if edge:
                colour = 0
            elif crinkle > 0.75:
                colour = white
            elif crinkle > 0.25:
                colour = gold if not dots(x, y, 2) else 0
            else:
                colour = gold if dots(x, y, 8) else 0
            canvas.put(x, y, colour)
            for k in range(3, 14):
                shadows.add((int(x - SUN[0] * k), int(y - SUN[1] * k)))
    # The ascent stage: a faceted cabin, its hatch to the south, a dish on a strut
    cabin = [(cx - 8, cy - 6), (cx + 2, cy - 9), (cx + 9, cy - 3), (cx + 8, cy + 6), (cx - 2, cy + 8), (cx - 9, cy + 3)]
    for y in range(int(cy - 10), int(cy + 10)):
        for x in range(int(cx - 10), int(cx + 10)):
            if inside_polygon(x + 0.5, y + 0.5, cabin):
                edge = not all(inside_polygon(x + 0.5 + dx, y + 0.5 + dy, cabin) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                facet = (x - cx) * -0.55 + (y - cy) * -0.7
                canvas.put(x, y, 0 if edge else white if facet > 2 else grey_colour if facet > -3 or dots(x, y, 10) else 0)
    canvas.sprite(int(cx) - 6, int(cy) - 3, ("0000", "0ww0", "0000"), {"0": 0, "w": gold})        # a window
    canvas.sprite(int(cx) - 1, int(cy) + 3, ("00000", "0ggg0", "0ggg0", "00000"), {"0": 0, "g": gold})  # the hatch
    for x, y in circle_pixels(cx + 9, cy - 10, 3.2):
        canvas.put(x, y, white if (x - cx - 9) + (y - cy + 10) < 0 else grey_colour)
    canvas.put(int(cx + 9), int(cy - 10), 0)


def theme_moon(canvas, arena, seed):
    """A lunar plain under a low sun: dust, craters, rover tracks; the crater's rim and the boulders as lit rock,
    throwing long shadows; the lander in the middle"""
    white, grey_colour, gold = 1, 2, 3
    rnd = random.Random(seed)
    groups = components(arena)
    for y in range(SIZE):                            # the dust: faint, in drifts
        for x in range(SIZE):
            if not canvas.wall_at(x, y):
                n = smooth_noise(x, y, 26.0, seed) * 0.7 + smooth_noise(x, y, 9.0, seed + 1) * 0.3
                if noise(x, y, seed + 3) < 0.008 + max(0.0, n - 0.5) * 0.16:
                    canvas.put(x, y, white if noise(x, y, seed + 5) < 0.2 else grey_colour)
    craters = []
    for _ in range(400):
        radius = rnd.choice((3, 4, 4, 5, 6, 7, 9, 12, 16, 20))
        x, y = rnd.uniform(16, SIZE - 16), rnd.uniform(16, SIZE - 16)
        if all(math.hypot(x - cx, y - cy) > radius + r + 3 for cx, cy, r in craters) and \
                not any(canvas.wall_at(int(x + dx), int(y + dy)) for dx in (-radius, 0, radius) for dy in (-radius, 0, radius)):
            craters.append((x, y, radius))
        if len(craters) >= 34:
            break
    for x, y, radius in sorted(craters, key=lambda crater: -crater[2]):
        paint_crater(canvas, x, y, radius, white, grey_colour, seed + int(x * 7 + y))
    # Rover tracks: two lines of tread, winding in from the west to the lander and away to the north east
    for phase, (x0, y0, x1, y1) in enumerate(((10, 200, 116, 140), (140, 116, 246, 40))):
        for t in range(0, 400):
            f = t / 400
            x = x0 + (x1 - x0) * f + math.sin(f * 7 + phase) * 9
            y = y0 + (y1 - y0) * f + math.cos(f * 5 + phase * 2) * 6
            dx, dy = (x1 - x0), (y1 - y0)
            length = math.hypot(dx, dy)
            px, py = -dy / length * 3, dx / length * 3
            for side in (-1, 1):
                tx, ty = int(x + px * side), int(y + py * side)
                if not canvas.wall_at(tx, ty) and t % 3 != 0:
                    canvas.put(tx, ty, grey_colour if t % 3 == 1 else 0)
    shadows = set()
    lander = None
    for index, group in enumerate(groups):
        left, top, right, bottom = bounds(group)
        if index > 0 and right - left >= 3 and bottom - top >= 3:
            lander = ((left + right + 1) * CELL / 2, (top + bottom + 1) * CELL / 2, (right - left + 1) * CELL + 2)
            continue
        if index == 0:
            paint_rock(canvas, blob(group, seed, spill=7, wobble=6.0), white, grey_colour, seed, 1.3, shadows)
        else:
            paint_rock(canvas, blob(group, seed + index, spill=5, wobble=4.0), white, grey_colour, seed + index,
                       1.1, shadows, dome=True)
    if lander:
        lander_shadows = set()
        paint_lander(canvas, lander[0], lander[1], lander[2], white, grey_colour, gold, lander_shadows)
        shadows |= {p for p in lander_shadows if not canvas.wall_at(*p)}
    rock = set()
    for group in groups:
        rock |= group_pixels(group)
    for x, y in shadows:
        if 0 <= x < SIZE and 0 <= y < SIZE and not canvas.wall_at(x, y):
            if lander and math.hypot(x - lander[0], y - lander[1]) < lander[2] / 2 + 1:
                continue
            canvas.put(x, y, 0 if not dots(x, y, 1) else canvas.get(x, y))
    if lander:                                       # the lander again, over the shadows of its own legs
        paint_lander(canvas, lander[0], lander[1], lander[2], white, grey_colour, gold, set())


# For the newer themes: a Latin font of 3 by 5 pixels, for stencils and signs, and raised shapes in general

LATIN = {
    "A": (".#.", "#.#", "###", "#.#", "#.#"), "B": ("##.", "#.#", "##.", "#.#", "##."),
    "C": (".##", "#..", "#..", "#..", ".##"), "D": ("##.", "#.#", "#.#", "#.#", "##."),
    "E": ("###", "#..", "##.", "#..", "###"), "F": ("###", "#..", "##.", "#..", "#.."),
    "G": (".##", "#..", "#.#", "#.#", ".##"), "H": ("#.#", "#.#", "###", "#.#", "#.#"),
    "I": ("###", ".#.", ".#.", ".#.", "###"), "K": ("#.#", "#.#", "##.", "#.#", "#.#"),
    "L": ("#..", "#..", "#..", "#..", "###"), "M": ("#.#", "###", "###", "#.#", "#.#"),
    "N": ("##.", "#.#", "#.#", "#.#", "#.#"), "O": (".#.", "#.#", "#.#", "#.#", ".#."),
    "P": ("##.", "#.#", "##.", "#..", "#.."), "R": ("##.", "#.#", "##.", "#.#", "#.#"),
    "S": (".##", "#..", ".#.", "..#", "##."), "T": ("###", ".#.", ".#.", ".#.", ".#."),
    "U": ("#.#", "#.#", "#.#", "#.#", "###"), "V": ("#.#", "#.#", "#.#", "#.#", ".#."),
    "W": ("#.#", "#.#", "###", "###", "#.#"), "Y": ("#.#", "#.#", ".#.", ".#.", ".#."),
    "X": ("#.#", "#.#", ".#.", "#.#", "#.#"), "Q": (".#.", "#.#", "#.#", "##.", ".##"),
    "0": ("###", "#.#", "#.#", "#.#", "###"), "1": (".#.", "##.", ".#.", ".#.", "###"),
    "2": ("##.", "..#", ".#.", "#..", "###"), "3": ("##.", "..#", ".#.", "..#", "##."),
    "4": ("#.#", "#.#", "###", "..#", "..#"), "5": ("###", "#..", "##.", "..#", "##."),
    "6": (".##", "#..", "###", "#.#", "###"), "7": ("###", "..#", ".#.", ".#.", ".#."),
    "8": ("###", "#.#", "###", "#.#", "###"), "9": ("###", "#.#", "###", "..#", "##."),
    "!": (".#.", ".#.", ".#.", "...", ".#."), "-": ("...", "...", "###", "...", "..."),
    ".": ("...", "...", "...", "...", ".#."), "&": (".#.", "#.#", ".#.", "#.#", ".##"),
    "'": (".#.", ".#.", "...", "...", "..."), " ": ("...",) * 5,
}


def text_width(text, scale=1):
    return len(text) * 4 * scale - scale


def paint_text(canvas, left, top, text, colour, scale=1):
    """TEXT in the Latin font, SCALE pixels a dot, its top left at (LEFT, TOP)"""
    x = left
    for ch in text:
        for dy, row in enumerate(LATIN.get(ch.upper(), LATIN[" "])):
            for dx, bit in enumerate(row):
                if bit == "#":
                    canvas.rect(x + dx * scale, top + dy * scale, x + dx * scale + scale - 1,
                                top + dy * scale + scale - 1, colour)
        x += 4 * scale


def paint_text_centred(canvas, cx, top, text, colour, scale=1):
    paint_text(canvas, int(cx - text_width(text, scale) / 2), top, text, colour, scale)


def paint_solid(canvas, pixels, top, face, face_height=FACE):
    """A raised shape seen from above and a little south: TOP(x, y, d) on top, d how far in from its edge, 1 to 8;
    FACE(x, v) on its south face, v from 0 at its top to FACE_HEIGHT - 1 at the floor"""
    depth = depth_in(pixels)
    for (x, y), d in depth.items():
        below = next((k for k in range(1, face_height + 1) if (x, y + k) not in pixels), None)
        if below is not None and y + below < SIZE:
            canvas.put(x, y, face(x, face_height - below))
        else:
            canvas.put(x, y, top(x, y, d))


def wall_pixels(arena, cells=None):
    """The pixels of the wall cells, or of CELLS"""
    return group_pixels(cells if cells is not None else
                        {(c, r) for r in range(ROWS) for c in range(COLS) if arena.wall(c, r)})


def barrier_pixels(arena):
    """The pixels of the barrier cells"""
    return group_pixels({(c, r) for r in range(ROWS) for c in range(COLS) if arena.barrier(c, r)})


def barrier_runs(arena):
    """Each barrier cell's way and place in its barrier: {(c, r): (along_row, offset, thickness)}, ALONG_ROW true if
    its run along the row is longer than down its column, OFFSET how many pixels from the barrier's near side its
    cell starts, THICKNESS the barrier's, in pixels, across its way"""
    def run(c, r, dc, dr):
        n = 1
        while arena.barrier(c + dc * n, r + dr * n):
            n += 1
        return n

    way = {}
    for r in range(ROWS):
        for c in range(COLS):
            if arena.barrier(c, r):
                across = run(c, r, 1, 0) + run(c, r, -1, 0) - 1
                down = run(c, r, 0, 1) + run(c, r, 0, -1) - 1
                way[(c, r)] = across >= down
    runs = {}
    for (c, r), along_row in way.items():
        dc, dr = (0, 1) if along_row else (1, 0)
        before = 0
        while way.get((c - dc * (before + 1), r - dr * (before + 1))) == along_row:
            before += 1
        after = 0
        while way.get((c + dc * (after + 1), r + dr * (after + 1))) == along_row:
            after += 1
        runs[(c, r)] = (along_row, before * CELL, (before + after + 1) * CELL)
    return runs


def paint_barriers(canvas, arena, style, colours, cells=None):
    """The barrier cells, or CELLS of them, in STYLE, of COLOURS (in that style's order): 'rails' (rail, bar,
    shadow), railings and bars the floor shows through; 'fence' (post, mesh, barb), wire mesh between posts, barbed
    along its sides; 'rope' (post, belt, outline), a queue's posts and belts; 'belt' (frame, roller, box), a
    conveyor; 'pond' (rim, pad, flower, fish), water of colour 0, lily pads; 'hedge' (top, speckle), a low box hedge
    of colour 0"""
    runs = barrier_runs(arena)
    for (c, r), (along_row, offset, thickness) in runs.items():
        if cells is not None and (c, r) not in cells:
            continue
        for y in range(r * CELL, r * CELL + CELL):
            for x in range(c * CELL, c * CELL + CELL):
                u = x if along_row else y                                       # along the barrier
                v = (y - r * CELL if along_row else x - c * CELL) + offset      # across it
                last = thickness - 1
                if style == "rails":
                    rail, bar, shadow = colours
                    if v in (1, last - 1) or u % 16 in (0, 1):
                        canvas.put(x, y, rail)
                    elif 1 < v < last - 1 and u % 4 == 0:
                        canvas.put(x, y, bar)
                    elif v == last and u % 4 in (0, 1):
                        canvas.put(x, y, shadow)
                elif style == "fence":
                    post, mesh, barb = colours
                    if u % 16 in (0, 1):
                        canvas.put(x, y, post)
                    elif v in (0, last):
                        canvas.put(x, y, barb if (u // 2) % 3 != 0 else 0)
                    elif (u + v) % 4 == 0 or (u - v) % 4 == 0:
                        canvas.put(x, y, mesh)
                elif style == "rope":
                    post, belt, outline = colours
                    middle = v % CELL
                    pu = u % 24
                    if 9 <= pu <= 14 and 1 <= middle <= 6:
                        edge = pu in (9, 14) or middle in (1, 6)
                        canvas.put(x, y, outline if edge else post)
                    elif middle in (3, 4):
                        canvas.put(x, y, belt)
                    elif middle == 5 and dots(x, y, 8):
                        canvas.put(x, y, outline)
                elif style == "belt":
                    frame, roller, box = colours
                    if v in (0, last):
                        canvas.put(x, y, frame if (u // 3) % 2 else 0)
                    elif u % 4 == 0:
                        canvas.put(x, y, roller)
                    else:
                        canvas.put(x, y, 0)
                    if (u // 12) % 5 == 2 and 2 <= v <= last - 2 and 2 <= u % 12 <= 9:
                        canvas.put(x, y, box if (u % 12) not in (2, 9) and v not in (2, last - 2) else 0)
                elif style == "pond":
                    rim, pad, flower, fish = colours
                    canvas.put(x, y, 0)
                elif style == "hedge":
                    top, speckle = colours
                    canvas.put(x, y, speckle if v in (0, last) or u % 8 == 0 or dots(x, y, 10) else
                               top if dots(x, y, 4) else 0)
    if style == "pond":
        pixels = group_pixels(cells if cells is not None else set(runs))
        for x, y in pixels:
            if any(p not in pixels for p in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))):
                canvas.put(x, y, rim)
            elif smooth_noise(x, y, 5.0, 77) > 0.7:
                canvas.put(x, y, pad if (x + y) % 5 else 0)
            elif noise(x, y, 78) < 0.012:
                canvas.put(x, y, flower)
        left, top = min(x for x, _ in pixels), min(y for _, y in pixels)
        for k, (fx, fy) in enumerate(((left + 7, top + 9), (left + 20, top + 22))):
            canvas.rect(fx, fy, fx + 4, fy + 1, fish)
            canvas.put(fx - 1, fy if k else fy + 1, fish)


def chevron(canvas, cx, cy, direction, colour, size=5):
    """An arrow head on the floor, pointing DIRECTION: (1, 0) east, (0, 1) south, and so on"""
    dx, dy = direction
    for k in range(size):
        for w in (-1, 0):
            for side in (-1, 1):
                x = cx + dx * (k + w) - dy * side * (size - k) // 1 + (dx * -size // 2)
                y = cy + dy * (k + w) + dx * side * (size - k) + (dy * -size // 2)
                if not canvas.wall_at(x, y):
                    canvas.put(x, y, colour)


def paint_eye(canvas, cx, cy, half, outline, iris, pupil):
    """The Ministry's eye: an almond, its iris and pupil, rays above"""
    for y in range(int(cy - half), int(cy + half) + 1):
        for x in range(int(cx - half * 2), int(cx + half * 2) + 1):
            u, v = (x - cx) / (half * 2), (y - cy) / half
            lid = 1 - u * u
            if abs(v) <= lid and abs(v) > lid - 0.28:
                canvas.put(x, y, outline)
            elif abs(v) < lid - 0.28 and math.hypot(x - cx, y - cy) < half * 0.62:
                canvas.put(x, y, pupil if math.hypot(x - cx, y - cy) < half * 0.3 else iris)
    for k in range(-3, 4):
        a = -math.pi / 2 + k * 0.32
        for t in range(int(half * 1.3), int(half * 1.9)):
            canvas.put(int(cx + math.cos(a) * t * 1.6), int(cy + math.sin(a) * t), outline)


def theme_gauntlet(canvas, arena, seed):
    """A Compliance Processing Centre: red lino, the queue's lanes taped out and arrowed, stencilled orders; the
    barriers steel, railed in white, hazard-striped; ID booths; the processing hall's desks, and the Ministry's eye"""
    black, yellow, white = 1, 2, 3
    rnd = random.Random(seed)
    for y in range(SIZE):                            # lino: big tiles, faint seams; scuffs
        for x in range(SIZE):
            if canvas.wall_at(x, y):
                continue
            if (x % 24 == 0 or y % 24 == 0) and dots(x, y, 5):
                canvas.put(x, y, black)
            elif noise(x, y, seed) < 0.01 + max(0.0, smooth_noise(x, y, 20.0, seed + 1) - 0.6) * 0.1:
                canvas.put(x, y, black)
    # The lanes: tape along each side, dashed; arrows the way the queue goes, and round its bends
    lanes = ((32, 1), (96, -1), (160, 1))
    for y0, way in lanes:
        for x in range(12, SIZE - 12):
            for y in (y0 - 17, y0 + 16):
                if (x // 4) % 3 != 2 and not canvas.wall_at(x, y):
                    canvas.put(x, y, yellow)
        for x in range(40, SIZE - 30, 44):
            chevron(canvas, x, y0, (way, 0), white)
    chevron(canvas, 232, 62, (0, 1), white)
    chevron(canvas, 24, 126, (0, 1), white)
    chevron(canvas, 176, 190, (0, 1), white)
    for x in range(160, 192):                        # the turnstiles' thresholds
        for y in (183, 184, 199, 200):
            if not canvas.wall_at(x, y):
                canvas.put(x, y, white if (x // 2 + y) % 2 else black)
    # The walls: steel, railed in white along their edges, posts; their faces hazard-striped
    walls = wall_pixels(arena)
    # The hall's desks stand alone; the ID booths stand against the lanes' walls, out of the queue's way, so they
    # are found by where they are: a 2 by 2 block of wall cells, open to the west and east, against a wall above
    # or below it
    booths = [group for group in components(arena)[1:] if len(group) == 4]
    for c in range(1, COLS - 2):
        for r in range(1, ROWS - 2):
            cells = {(c, r), (c + 1, r), (c, r + 1), (c + 1, r + 1)}
            if not all(arena.wall(*cell) for cell in cells) or any(cells == group for group in booths):
                continue
            sides = [all(not arena.wall(c + dc, r + dr) for dc, dr in side) for side in (
                ((-1, 0), (-1, 1)), ((2, 0), (2, 1)), ((0, -1), (1, -1)), ((0, 2), (1, 2)))]
            if sides[0] and sides[1] and sides[2] != sides[3]:      # hung from a wall above or below it
                booths.append(cells)
    booth_pixels = set().union(*(group_pixels(group) for group in booths)) if booths else set()

    def top(x, y, d):
        if d == 1:
            return white if dots(x, y, 14) else black
        if d == 3 and (x + y) % 9:
            return white
        if d <= 4 and x % 16 in (0, 1):
            return white
        return black if not (d >= 5 and dots(x, y, 2)) else yellow

    def face(x, v):
        return black if v == FACE - 1 else yellow if ((x + v) // 3) % 2 == 0 else black
    paint_solid(canvas, walls - booth_pixels, top, face)
    paint_barriers(canvas, arena, "rope", (white, yellow, black))          # the queue belts
    paint_shadows(canvas, black, 7)
    for group in booths:                             # ID booths, or the hall's desks
        left, top_, right, bottom = bounds(group)
        x0, y0 = left * CELL, top_ * CELL
        desk = top_ >= 25
        for y in range(y0, y0 + 16):
            for x in range(x0, x0 + 16):
                edge = x in (x0, x0 + 15) or y in (y0, y0 + 15)
                canvas.put(x, y, black if edge else (yellow if desk else white))
        if desk:                                     # papers, a stamp, a lamp
            canvas.rect(x0 + 3, y0 + 3, x0 + 8, y0 + 9, white)
            canvas.rect(x0 + 4, y0 + 5, x0 + 7, y0 + 5, black)
            canvas.rect(x0 + 4, y0 + 7, x0 + 6, y0 + 7, black)
            canvas.rect(x0 + 10, y0 + 9, x0 + 12, y0 + 11, black)
            canvas.rect(x0 + 10, y0 + 2, x0 + 12, y0 + 4, white)
            canvas.put(x0 + 11, y0 + 5, black)
        else:
            canvas.rect(x0 + 2, y0 + 2, x0 + 13, y0 + 4, yellow)
            paint_text(canvas, x0 + 5, y0 + 6, "ID", black)
            canvas.rect(x0 + 3, y0 + 12, x0 + 12, y0 + 13, black)
        canvas.rect(x0 + 16, y0 + 3, x0 + 17, y0 + 16, black)        # its shadow
        canvas.rect(x0 + 2, y0 + 16, x0 + 17, y0 + 17, black)
    # Orders, stencilled on the floor
    paint_text(canvas, 52, 40, "WAIT TO BE PROCESSED", white)
    paint_text(canvas, 120, 83, "KEEP MOVING", white)
    paint_text(canvas, 36, 147, "RELOCATION ORDER ISSUED", white)
    paint_text(canvas, 110, 237, "PROCESSING", yellow)
    paint_text(canvas, 196, 205, "NEXT", white)
    paint_eye(canvas, 176, 218, 6, white, yellow, black)
    for _ in range(18):                              # dropped forms
        x, y = rnd.randrange(12, SIZE - 12), rnd.randrange(12, SIZE - 12)
        if all(not canvas.wall_at(x + dx, y + dy) and canvas.get(x + dx, y + dy) == 0 for dx in range(4)
               for dy in range(3)):
            canvas.rect(x, y, x + 3, y + 2, white)
            canvas.put(x + 1, y + 1, black)


def theme_citadel(canvas, arena, seed):
    """The Ministry's headquarters by night: brutalist concrete walls, lit windows in their faces, towers at the
    curtain's corners throwing searchlight beams across the dark ground; paving inside; the helipad round the keep"""
    black, cyan, white = 1, 2, 3
    paint_patches(canvas, black, 10, 14.0, 0.6, seed + 3, level=3)
    middle = SIZE / 2
    # Searchlights: cones from the curtain's corner towers out over the ground, pools of light where they fall
    beams = (((44, 44), (18, 128)), ((211, 211), (236, 120)), ((211, 44), (150, 20)), ((44, 211), (100, 236)))
    for (sx, sy), (px, py) in beams:
        length = math.hypot(px - sx, py - sy)
        for y in range(SIZE):
            for x in range(SIZE):
                if canvas.wall_at(x, y):
                    continue
                t = ((x - sx) * (px - sx) + (y - sy) * (py - sy)) / length ** 2
                if not 0 < t < 1.25:
                    continue
                across = abs((x - sx) * (py - sy) - (y - sy) * (px - sx)) / length
                pool = math.hypot((x - px) / 20, (y - py) / 13)
                if pool < 1:
                    canvas.put(x, y, cyan if dots(x, y, 6 if pool > 0.6 else 9) else 0)
                elif across < 3 + t * 16 and t < 1 and dots(x, y, 5 if across < 1 + t * 8 else 3):
                    canvas.put(x, y, cyan)
    inside = lambda x, y: 48 <= x < 208 and 48 <= y < 208
    for y in range(SIZE):                            # paving within the curtain
        for x in range(SIZE):
            if inside(x, y) and not canvas.wall_at(x, y) and (x % 16 == 0 or y % 16 == 0) and dots(x, y, 4):
                canvas.put(x, y, cyan)
    for a in range(0, 360, 2):                       # the helipad's circle round the keep
        for r in (27, 28):
            x, y = int(middle + math.cos(math.radians(a)) * r), int(middle + math.sin(math.radians(a)) * r)
            if not canvas.wall_at(x, y) and (a // 10) % 2 == 0:
                canvas.put(x, y, white)
    paint_text_centred(canvas, middle, 176, "MINISTRY", white, 2)
    paint_text_centred(canvas, middle, 70, "ENSURING SUSTAINABLE CONFLICT", cyan)
    walls = wall_pixels(arena)

    def top(x, y, d):
        if d == 1:
            return white if (x + y) % 2 or not canvas.wall_at(x, y - 1) or not canvas.wall_at(x - 1, y) else black
        if x % 16 == 0 or y % 16 == 0:
            return black
        return cyan if dots(x, y, 11) or noise(x, y, seed) < 0.2 else white if noise(x, y, seed + 1) < 0.03 else black

    def face(x, v):
        if v == FACE - 1:
            return black
        lit = v in (1, 2) and x % 6 in (1, 2) and noise(x // 6, v, seed + 4) < 0.45
        return white if lit else black
    paint_solid(canvas, walls, top, face)
    paint_barriers(canvas, arena, "rails", (white, cyan, black))           # railings, grilles
    paint_shadows(canvas, black, 8, 6)
    # Towers at the curtain's corners: square roofs over the walls, a searchlight on each
    for cx, cy in ((44, 44), (211, 44), (44, 211), (211, 211)):
        for y in range(cy - 11, cy + 12):
            for x in range(cx - 11, cx + 12):
                edge = max(abs(x - cx), abs(y - cy)) >= 10
                canvas.put(x, y, black if edge else white if (x - cx) + (y - cy) < -6 else cyan
                           if dots(x, y, 12) else black)
        for x, y in circle_pixels(cx, cy, 3.5):
            canvas.put(x, y, white)
    # The keep: a tower, its beacon
    for y in range(120, 136):
        for x in range(120, 136):
            edge = x in (120, 135) or y in (120, 135)
            canvas.put(x, y, white if edge else black if (x + y) % 3 else cyan)
    for x, y in circle_pixels(127.5, 127.5, 3):
        canvas.put(x, y, white)
    # Razor wire along the outer wall's foot
    for x in range(8, SIZE - 8):
        for y0 in (9, SIZE - 10):
            if math.sin(x * 1.3) > 0.2 and not canvas.wall_at(x, y0):
                canvas.put(x, y0 + (1 if math.sin(x * 2.6) > 0 else 0), white)


def theme_panopticon(canvas, arena, seed):
    """A correctional facility at night: the watchtower's searchlight across the yard, the exercise track; the
    cell blocks' roofs, rows of lit skylights; razor wire on the walls; each wing lettered, its door striped"""
    red, yellow, white = 1, 2, 3
    middle = SIZE / 2
    yard = lambda x, y: abs(x - middle) <= 68 and abs(y - middle) <= 68 and abs(x - middle) + abs(y - middle) <= 100
    for y in range(SIZE):
        for x in range(SIZE):
            if canvas.wall_at(x, y):
                continue
            if yard(x, y):
                if noise(x, y, seed) < 0.03:
                    canvas.put(x, y, white if noise(x, y, seed + 1) < 0.3 else red)
            elif (x % 16 == 0 or y % 16 == 0) and dots(x, y, 3):
                canvas.put(x, y, red)               # the wings' tiled floors
    # The exercise track: an octagon, dashed, inside the yard
    for y in range(SIZE):
        for x in range(SIZE):
            dx, dy = abs(x - middle), abs(y - middle)
            n = max(dx, dy, (dx + dy) * 0.68)
            if 51 <= n < 53 and not canvas.wall_at(x, y) and (int(math.degrees(math.atan2(y - middle, x - middle))) // 6) % 2:
                canvas.put(x, y, yellow)
    # The searchlight: from the tower towards the west wing's door
    sx, sy, px, py = middle, middle, 66, 154
    length = math.hypot(px - sx, py - sy)
    for y in range(SIZE):
        for x in range(SIZE):
            if canvas.wall_at(x, y):
                continue
            t = ((x - sx) * (px - sx) + (y - sy) * (py - sy)) / length ** 2
            across = abs((x - sx) * (py - sy) - (y - sy) * (px - sx)) / length
            pool = math.hypot((x - px) / 16, (y - py) / 16)
            if pool < 1:
                canvas.put(x, y, white if dots(x, y, 5) else yellow if dots(x + 2, y, 8) else 0)
            elif 0.2 < t < 1 and across < 2 + t * 13:
                if dots(x, y, 3 + int(t * 2)):
                    canvas.put(x, y, yellow)
    for words, x, y in (("AREA A", 128, 20), ("AREA B", 224, 104), ("AREA C", 128, 230), ("AREA D", 32, 104)):
        paint_text_centred(canvas, x, y, words, white, 2)
    walls = wall_pixels(arena)
    blocks = {(x, y) for x, y in walls if abs(x - middle) > 50 and abs(y - middle) > 50 and 8 <= x < 248 and 8 <= y < 248
              and abs(x - middle) + abs(y - middle) > 110}
    tower = {(x, y) for x, y in walls if math.hypot(x - middle, y - middle) < 24}

    def block_top(x, y, d):
        if d == 1:
            return 0
        if d == 2:
            return white
        u, v = x % 10, y % 14
        if 2 <= u <= 7 and 3 <= v <= 6:              # a skylight, barred, mostly lit
            lit = noise(x // 10, y // 14, seed + 5) < 0.7
            return 0 if u in (4, 5) else yellow if lit else 0
        if y % 14 == 0:
            return white if dots(x, y, 6) else red
        return red if dots(x, y, 10) else 0

    def block_face(x, v):
        return 0 if v == FACE - 1 else bricks(x, v, 0, red, 6, 2)

    def wire_top(x, y, d):
        coil = (x + y) % 6
        if d == 1:
            return 0
        return white if coil in (0, 3) and d <= 3 else red if dots(x, y, 9) else 0

    def wire_face(x, v):
        return 0 if v == FACE - 1 else red if (x // 4 + v) % 2 else 0
    paint_solid(canvas, blocks, block_top, block_face)
    paint_solid(canvas, walls - blocks - tower, wire_top, wire_face)
    paint_barriers(canvas, arena, "rails", (white, yellow, red))         # bars
    paint_shadows(canvas, red, 5)
    # The doors: hazard stripes on the wall either side of each
    for y in range(SIZE):
        for x in range(SIZE):
            if (x, y) in walls and (x, y) not in blocks and (x, y) not in tower:
                near_door = any(not canvas.wall_at(x + dx, y + dy) and yard(x + dx, y + dy) is False
                                and not canvas.wall_at(x + dx * 2, y + dy * 2)
                                for dx, dy in ((4, 0), (-4, 0), (0, 4), (0, -4))) and \
                    any(not canvas.wall_at(x + dx, y + dy) and yard(x + dx, y + dy) for dx, dy in ((4, 0), (-4, 0), (0, 4), (0, -4)))
                if near_door and any(canvas.wall_at(x + dx, y + dy) is False and
                                     canvas.wall_at(x + dx, y + dy + 8) is False and canvas.wall_at(x + dx, y + dy - 8) is False
                                     for dx, dy in ((5, 0), (-5, 0))) or False:
                    canvas.put(x, y, yellow if ((x + y) // 3) % 2 else 0)
    # The watchtower: a round roof, dark windows round it, its lamp turned to the west door, a red beacon
    for x, y in circle_pixels(middle - 0.5, middle - 0.5, 15):
        r = math.hypot(x - middle + 0.5, y - middle + 0.5)
        a = math.degrees(math.atan2(y - middle, x - middle)) % 360
        if r > 13.5:
            colour = 0
        elif r > 10:
            colour = 0 if int(a) % 30 < 12 else white
        elif r > 8.5:
            colour = 0
        else:
            colour = white if (x - middle) + (y - middle) < -4 else yellow if dots(x, y, 6) else red
        canvas.put(x, y, colour)
    for x, y in circle_pixels(middle - 11, middle + 7, 3):
        canvas.put(x, y, white)
    for x, y in circle_pixels(middle - 0.5, middle - 0.5, 2):
        canvas.put(x, y, red)


def theme_members(canvas, arena, seed):
    """A golf club: the course mown in stripes, rough at its edges, a putting green and its flag; bunkers, the
    pond; the members' grounds hedged, the clubhouse's slate roof, the gravel drive and the members' cars; and the
    sign on the gate"""
    black, yellow, white = 1, 2, 3
    rnd = random.Random(seed)
    groups = components(arena)
    for y in range(SIZE):                            # the fairway's stripes; rough near the estate wall
        for x in range(SIZE):
            if canvas.wall_at(x, y):
                continue
            edge = min(x, y, SIZE - 1 - x, SIZE - 1 - y)
            if edge < 16 and noise(x, y, seed) < 0.22 - edge * 0.012:
                canvas.put(x, y, black if noise(x, y, seed + 1) < 0.7 else yellow)
            elif ((x + y) // 22) % 2 == 0 and dots(x, y, 2):
                canvas.put(x, y, black)
    grounds = lambda x, y: 80 <= x < 176 and y < 72
    for y in range(8, 72):                           # the grounds: a striped lawn, the gravel drive
        for x in range(80, 176):
            if canvas.wall_at(x, y):
                continue
            drive = 112 <= x < 136 and y >= 40 or 92 <= x < 164 and 40 <= y < 52
            if drive:
                canvas.put(x, y, yellow if dots(x, y, 9) else white if noise(x, y, seed) < 0.05 else 0)
            else:
                canvas.put(x, y, black if (y // 4) % 2 == 0 and dots(x, y, 3) else 0)
    for cx, cy in ((100, 56), (152, 58)):            # the members' cars
        canvas.rect(cx - 9, cy - 4, cx + 9, cy + 4, black)
        canvas.rect(cx - 8, cy - 3, cx + 8, cy + 3, white)
        canvas.rect(cx - 3, cy - 3, cx + 2, cy + 3, black)
        canvas.rect(cx - 2, cy - 2, cx + 1, cy + 2, white)
        canvas.put(cx + 8, cy - 2, yellow)
        canvas.put(cx + 8, cy + 2, yellow)
    # The putting green: finer stripes in a circle, the hole and the flag
    gx, gy = 196, 236
    best = None
    for y in range(40, 216, 4):
        for x in range(30, 226, 4):
            if grounds(x, y):
                continue
            room = min((math.hypot(x - c * CELL - 4, y - r * CELL - 4) for r in range(ROWS) for c in range(COLS)
                        if arena.wall(c, r) and abs(c * CELL - x) < 40 and abs(r * CELL - y) < 40), default=40)
            if room > 30 and (best is None or room > best[0]):
                best = (room, x, y)
    if best:
        gx, gy = best[1], best[2]
    for x, y in circle_pixels(gx, gy, 20):
        if not canvas.wall_at(x, y):
            canvas.put(x, y, black if (y // 2) % 2 == 0 and dots(x, y, 3) else 0)
    for a in range(0, 360, 3):
        canvas.put(int(gx + math.cos(math.radians(a)) * 20), int(gy + math.sin(math.radians(a)) * 20), yellow)
    canvas.rect(gx, gy, gx + 1, gy + 1, black)
    canvas.rect(gx, gy - 12, gx, gy - 1, white)
    for k in range(5):
        canvas.rect(gx + 1, gy - 12 + k // 2 + (k > 2), gx + 6 - k, gy - 12 + k, yellow)
    for k in range(1, 9):
        canvas.put(gx + k, gy + k // 2, black)
    # The walls: the estate's stone wall round the edge; the hedge round the grounds
    clubhouse = next(group for group in groups if (13, 2) in group)
    walls = wall_pixels(arena, groups[0])
    estate = {(x, y) for x, y in walls if x < 8 or y < 8 or x >= SIZE - 8 or y >= SIZE - 8}

    def stone(x, y, d):
        return bricks(x, y, black, white if dots(x, y, 12) else yellow, 7, 4, 0.06, seed, black)

    def hedge_top(x, y, d):
        n = smooth_noise(x, y, 2.5, seed + 7) + (noise(x, y, seed) - 0.5) * 0.4
        if d == 1 and not canvas.wall_at(x, y - 1):
            return yellow
        return yellow if n > 0.62 else black if n < 0.38 else 0

    def hedge_face(x, v):
        return black if v >= 2 or dots(x, v, 8) else 0
    paint_solid(canvas, estate, stone, lambda x, v: black if v == FACE - 1 else bricks(x, v, black, yellow, 7, 2))
    paint_solid(canvas, walls - estate, hedge_top, hedge_face)
    # The clubhouse: a slate roof, its ridge, chimneys, the club's flag
    left, top, right, bottom = bounds(clubhouse)
    x0, y0, x1, y1 = left * CELL, top * CELL, right * CELL + 7, bottom * CELL + 7
    ridge = (y0 + y1) // 2
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if x in (x0, x1) or y in (y0, y1) or y == ridge:
                colour = black
            elif y > y1 - 4:
                colour = black if (x // 3) % 2 else yellow        # the terrace's awning
            else:
                colour = black if (y - y0) % 3 == 0 and (x + (y // 3) * 2) % 5 else white
            canvas.put(x, y, colour)
    for cx in (x0 + 10, x1 - 12):
        canvas.rect(cx, y0 + 2, cx + 4, y0 + 6, black)
        canvas.rect(cx + 1, y0 + 3, cx + 3, y0 + 3, white)
    canvas.rect(x1 - 30, y0 - 7, x1 - 30, ridge, black)
    canvas.rect(x1 - 29, y0 - 7, x1 - 23, y0 - 4, yellow)
    # The pond and the bunkers, lumpy; the spinneys, trees
    # The pond and the bunkers are barriers, as the low hedge across the grounds' front is, which meets the hedges
    barriers = components(arena, arena.barrier)
    hedges = [group for group in barriers
              if any((c + dc, r) in groups[0] for c, r in group for dc in (-1, 1))]
    paint_barriers(canvas, arena, "hedge", (yellow, black), set().union(*hedges))
    others = [group for group in groups[1:] if group is not clubhouse] + \
        [group for group in barriers if group not in hedges]
    pond = max((group for group in barriers if group not in hedges), key=len)
    shadow = set()
    for index, group in enumerate(others):
        left, top, right, bottom = bounds(group)
        square_ = len(group) == 4 and right - left == 1 and bottom - top == 1
        if square_:
            paint_canopy(canvas, (left + 1) * CELL, (top + 1) * CELL, 11, white, yellow, black, seed + index, shadow)
            continue
        shape = blob(group, seed + index, spill=2, wobble=3.0)
        if group is pond:
            for x, y in shape:
                edge = any(p not in shape for p in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))
                ripple = math.sin((x * 0.9 + y * 0.3)) > 0.93 and (y % 5 == 0)
                canvas.put(x, y, yellow if edge and noise(x, y, seed) < 0.5 else black if not ripple else white)
            for _ in range(10):                      # reeds at the edge
                x, y = rnd.choice(sorted(shape))
                if any(p not in shape for p in ((x + 2, y), (x - 2, y), (x, y + 2), (x, y - 2))):
                    canvas.rect(x, y - 2, x, y, yellow)
        else:
            for x, y in shape:
                lip = (x, y - 1) not in shape or (x, y - 2) not in shape
                rake = (x + 2 * y) % 7 == 0
                canvas.put(x, y, black if lip else white if rake and noise(x, y, seed) < 0.6 else yellow
                           if dots(x, y, 12) else white)
    for x, y in shadow:
        if not canvas.wall_at(x, y) and canvas.get(x, y) == 0 and dots(x, y, 9):
            canvas.put(x, y, black)
    for index, group in enumerate(others):           # the trees again, over their shadows
        left, top, right, bottom = bounds(group)
        if len(group) == 4 and right - left == 1 and bottom - top == 1:
            paint_canopy(canvas, (left + 1) * CELL, (top + 1) * CELL, 11, white, yellow, black, seed + index)
    paint_shadows(canvas, black, 6, 4)
    # The sign on the gate, on the hedge beside it
    sign = "MEMBERS ONLY"
    sx = 112 - text_width(sign) - 6
    canvas.rect(sx - 2, 69, sx + text_width(sign) + 1, 77, black)
    canvas.rect(sx - 1, 70, sx + text_width(sign), 76, white)
    paint_text(canvas, sx, 71, sign, black)
    paint_text(canvas, 142, 71, "PRIVATE", yellow)


def paint_edge(canvas, arena, top, face):
    """The walls round the arena's edge, as paint_solid paints them"""
    paint_solid(canvas, group_pixels(components(arena)[0]), top, face)


def crossing_cells(arena, longest=6):
    """The open cells of bridges and crossings: in a run of open cells, along a row or down a column, of at most
    LONGEST, with a barrier at both its ends. Each (c, r): 'h' if the run is along a row (the way across it), 'v' if
    down a column"""
    found = {}
    for horizontal in (True, False):
        for a in range(ROWS):
            b = 0
            while b < COLS:
                c, r = (b, a) if horizontal else (a, b)
                if arena.wall(c, r) or arena.barrier(c, r):
                    b += 1
                    continue
                end = b
                while end < COLS and not (arena.wall(*((end, a) if horizontal else (a, end))) or
                                          arena.barrier(*((end, a) if horizontal else (a, end)))):
                    end += 1
                before = (b - 1, a) if horizontal else (a, b - 1)
                after = (end, a) if horizontal else (a, end)
                if end - b <= longest and arena.barrier(*before) and arena.barrier(*after):
                    for k in range(b, end):
                        found[(k, a) if horizontal else (a, k)] = "h" if horizontal else "v"
                b = end
    return found


def theme_checkpoint(canvas, arena, seed):
    """A divided city by night: wet asphalt under street lamps, the road through the crossing marked out; the Wall,
    its rounded top, graffiti on the West's side; the death strip, raked sand, tank traps and the wire; blocks of
    flats either side, lit windows; the Allied hut and its sign; watchtowers and a searchlight"""
    cyan, yellow, white = 1, 2, 3
    rnd = random.Random(seed)
    for y in range(SIZE):                            # asphalt, pools of lamplight
        for x in range(SIZE):
            if canvas.wall_at(x, y) or canvas.barrier_at(x, y):
                continue
            if noise(x, y, seed) < 0.03:
                canvas.put(x, y, cyan)
    lamps = [(24, 96), (24, 160), (100, 92), (100, 164), (180, 96), (230, 160), (230, 60), (40, 230), (40, 20)]
    for lx, ly in lamps:
        for y in range(ly - 16, ly + 17):
            for x in range(lx - 16, lx + 17):
                d = math.hypot(x - lx, y - ly)
                if d < 16 and not canvas.wall_at(x, y) and not canvas.barrier_at(x, y) and \
                        dots(x, y, int(7 - d * 0.42)):
                    canvas.put(x, y, cyan)
        canvas.rect(lx - 1, ly - 1, lx + 1, ly + 1, white)
    for x in range(8, SIZE - 8):                     # the road through the crossing: its edges, the middle line
        for y in (106, 149):
            if not canvas.wall_at(x, y):
                canvas.put(x, y, white)
        if (x // 6) % 2 == 0 and not canvas.wall_at(x, 127):
            canvas.put(x, 127, yellow)
            canvas.put(x, 128, yellow)
    for y in range(108, 148):                        # the line itself, across the crossing
        if (y // 3) % 2 == 0:
            canvas.put(136, y, white)
            canvas.put(137, y, white)
    paint_text(canvas, 110, 110, "STOP", white)
    # The death strip: raked sand, the tank traps, and the wire along its eastern side
    for x, y in barrier_pixels(arena):
        canvas.put(x, y, yellow if (y % 4 == 0 and dots(x, y, 6)) or noise(x, y, seed + 2) < 0.06 else 0)
        if x % CELL == 7 and (x // CELL) == 19:
            canvas.put(x, y, cyan if y % 3 else white)
    for cy in range(12, SIZE - 8, 22):
        for cx in (144, 152):
            cy2 = cy + (11 if cx == 152 else 0)
            if canvas.barrier_at(cx, cy2):
                for k in range(-3, 4):
                    canvas.put(cx + k, cy2 + k, white)
                    canvas.put(cx + k, cy2 - k, white)
                canvas.put(cx + 1, cy2 + 4, 0)
    # The Wall: concrete slabs, the rounded pipe along their top; graffiti on the West's side
    wall = set()
    for c, r in ((c, r) for r in range(ROWS) for c in (15, 16) if arena.wall(c, r) and 0 < r < ROWS - 1):
        wall |= group_pixels({(c, r)})

    def wall_top(x, y, d):
        if x in (121, 134):
            return white
        if y % 10 == 0:
            return 0
        return white if dots(x, y, 9) else cyan

    def wall_face(x, v):
        return 0 if v == FACE - 1 else white
    paint_solid(canvas, wall, wall_top, wall_face)
    paint_edge(canvas, arena, lambda x, y, d: white if d == 1 else cyan if dots(x, y, 6) else 0,
               lambda x, v: 0 if v == FACE - 1 else cyan)
    for _ in range(40):
        y = rnd.randrange(8, SIZE - 8)
        if (120, y) in wall and (120, y + 3) in wall:
            colour = rnd.choice((yellow, cyan, yellow))
            for k in range(rnd.randrange(3, 7)):
                canvas.put(120 + rnd.randrange(0, 3), y + k, colour)
    # The blocks: flat roofs, rimmed, ventilators; lit windows down their south faces
    blocks = [group for group in components(arena)[1:] if group & {(c, r) for c in range(4, 15) for r in range(ROWS)}
              or group & {(c, r) for c in range(23, 30) for r in range(ROWS)}]
    hut = {(8, 15), (9, 15), (8, 16), (9, 16)}
    towers = [group for group in blocks if len(group) == 4 and group != hut]
    for group in blocks:
        if group == hut or group in towers:
            continue
        pixels = group_pixels(group) - wall

        def roof(x, y, d):
            if d == 1:
                return white
            if d == 2:
                return 0
            return cyan if (x % 12 == 6 and y % 12 in (5, 6)) else (cyan if dots(x, y, 3) else 0)

        def front(x, v):
            if v == FACE - 1:
                return 0
            return yellow if x % 5 in (1, 2) and v in (1, 2) and noise(x // 5, 0, seed + x // 40) < 0.5 else cyan
        paint_solid(canvas, pixels, roof, front)
    # The hut: white, sandbags round its foot, the sign before it
    x0, y0 = 64, 120
    canvas.rect(x0 - 2, y0 - 2, x0 + 17, y0 + 17, yellow)
    for y in range(y0 - 2, y0 + 18):
        for x in range(x0 - 2, x0 + 18):
            if (x + y) % 3 == 0:
                canvas.put(x, y, 0)
    canvas.rect(x0, y0, x0 + 15, y0 + 15, white)
    canvas.rect(x0 + 1, y0 + 1, x0 + 14, y0 + 14, cyan)
    canvas.rect(x0 + 2, y0 + 2, x0 + 13, y0 + 13, white)
    paint_text(canvas, x0 + 2, y0 + 5, "US", 0)
    paint_text(canvas, 30, 86, "YOU ARE LEAVING", white)
    paint_text(canvas, 30, 93, "THE WEST", white)
    # The watchtowers: concrete, their cabins' windows all round, a searchlight across the strip
    for group in towers:
        left, top_, right, bottom = bounds(group)
        x0, y0 = left * CELL, top_ * CELL
        for y in range(y0, y0 + 16):
            for x in range(x0, x0 + 16):
                edge = min(x - x0, x0 + 15 - x, y - y0, y0 + 15 - y)
                canvas.put(x, y, white if edge == 0 else cyan if edge == 1 and (x + y) % 3 else
                           0 if edge == 1 else white if edge > 4 else 0)
        sx, sy = x0 + 8, y0 + 8
        tx, ty = 150, sy + (30 if top_ < 16 else -30)
        length = math.hypot(tx - sx, ty - sy)
        for y in range(SIZE):
            for x in range(SIZE):
                t = ((x - sx) * (tx - sx) + (y - sy) * (ty - sy)) / length ** 2
                if not 0.18 < t < 1.1:
                    continue
                across = abs((x - sx) * (ty - sy) - (y - sy) * (tx - sx)) / length
                if across < 1.5 + t * 9 and not canvas.wall_at(x, y) and dots(x, y, 5):
                    canvas.put(x, y, white)
    paint_shadows(canvas, 0, 6)


def theme_havana(canvas, arena, seed):
    """Havana in the sun: the old town's paving and its plaza, colonial blocks under red tiles round white patios;
    the sea, the Malecón's wall along it; the fortress across the harbour mouth, its lighthouse and cannon; the
    cigar factory and a warehouse on the south shore; old cars parked in the streets"""
    blue, red, white = 1, 2, 3
    rnd = random.Random(seed)
    for y in range(SIZE):                            # paving: big flags, a few red specks of dust
        for x in range(SIZE):
            if canvas.wall_at(x, y) or canvas.barrier_at(x, y):
                continue
            if (x % 16 == 0 or y % 12 == 0) and dots(x, y, 4):
                canvas.put(x, y, white)
            elif noise(x, y, seed) < 0.006:
                canvas.put(x, y, red)
    for y in range(140, 190):                        # the plaza round the fountain: a pattern of tiles
        for x in range(64, 120):
            if not canvas.wall_at(x, y) and ((x // 8 + y // 8) % 2 == 0) and dots(x, y, 5):
                canvas.put(x, y, white)
    # The sea: deep blue, the swell in white, foam along the shores
    for x, y in barrier_pixels(arena):
        crest = smooth_noise(x, y * 2.5, 6.0, seed + 5) > 0.72 and smooth_noise(x, y, 18.0, seed + 6) > 0.45
        canvas.put(x, y, white if crest and (x + y) % 2 == 0 else blue if dots(x, y, 14) else 0)
    for x, y in barrier_pixels(arena):
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if 0 < nx < SIZE - 1 and 0 < ny < SIZE - 1 and not canvas.barrier_at(nx, ny) and \
                    not canvas.wall_at(nx, ny):
                canvas.put(x, y, white)
                if ny > y and y < 40:              # the Malecón's wall, a thick white kerb
                    canvas.put(nx, ny, white)
                    canvas.put(nx, ny + 1, red if (nx // 3) % 4 == 0 else white)
    paint_text(canvas, 40, 40, "EL MALECON", red)
    groups = components(arena)
    fortress = {(c, r) for c in range(22, 30) for r in range(5, 13)}
    for group in groups[1:]:
        pixels = group_pixels(group)
        left, top_, right, bottom = bounds(group)
        if group <= fortress:
            def stone(x, y, d):
                if d == 1:
                    return white if (x + y) % 4 else red
                return white if (x // 4 + y // 3) % 2 == 0 and dots(x, y, 10) else 0

            paint_solid(canvas, pixels, stone, lambda x, v: 0 if v == FACE - 1 else red if (x // 4) % 2 else white)
            continue
        if len(group) == 4 and top_ > 15 and right < 14:
            cx, cy = (left + 1) * CELL, (top_ + 1) * CELL           # the fountain
            for y in range(cy - 9, cy + 9):
                for x in range(cx - 9, cx + 9):
                    d = math.hypot(x - cx + 0.5, y - cy + 0.5)
                    canvas.put(x, y, white if d > 6 else blue if d > 2 or (x + y) % 2 else white)
            continue
        industrial = top_ >= 25

        def tiles(x, y, d):
            if industrial:
                return white if d == 1 else (blue if x % 3 == 0 else white if dots(x, y, 8) else 0)
            if d == 1:
                return 0
            if d >= 6:                                          # the patio
                return white if d > 7 else 0
            return red if (y % 3 and (x + (y // 3) % 2 * 2) % 4) else (0 if dots(x, y, 8) else red)

        def facade(x, v):
            if v == FACE - 1:
                return 0
            return blue if x % 6 in (2, 3) and v in (1, 2) else white
        paint_solid(canvas, pixels, tiles, facade)
        if industrial and left > 15:
            canvas.rect(left * CELL + 8, top_ * CELL + 2, left * CELL + 39, top_ * CELL + 10, white)
            paint_text(canvas, left * CELL + 10, top_ * CELL + 4, "TABACOS", red)
    paint_edge(canvas, arena, lambda x, y, d: white if d == 1 else red if (x // 3 + y // 3) % 2 else white,
               lambda x, v: 0 if v == FACE - 1 else white)
    # The lighthouse on the fortress's corner, the cannon at its embrasures
    lx, ly = 30 * CELL - 4, 5 * CELL + 2
    for y in range(ly - 6, ly + 7):
        for x in range(lx - 6, lx + 7):
            d = math.hypot(x - lx, y - ly)
            if d < 6:
                canvas.put(x, y, red if 2 < d < 4 else white)
    for r in (7, 10):
        canvas.rect(22 * CELL - 6, r * CELL + 3, 22 * CELL + 5, r * CELL + 4, 0)
    # Old cars along the streets, in their own colours
    for x, y in ((60, 92), (110, 112), (28, 140), (90, 216), (200, 240), (150, 214)):
        if all(not canvas.wall_at(x + dx, y + dy) and not canvas.barrier_at(x + dx, y + dy)
               for dx in range(-1, 12) for dy in range(-1, 7)):
            colour = rnd.choice((red, blue, white))
            canvas.rect(x, y + 1, x + 10, y + 4, colour)
            canvas.rect(x + 3, y, x + 7, y + 5, colour)
            canvas.rect(x + 4, y + 1, x + 6, y + 4, white if colour != white else blue)
            for wx in (x + 1, x + 8):
                canvas.put(wx, y, 0)
                canvas.put(wx, y + 5, 0)
    paint_shadows(canvas, red, 5)


def theme_dmz(canvas, arena, seed):
    """The Demilitarised Zone: rough grass either side; the zone itself bare earth, mines and their warning signs,
    coils of wire along its edges, the demarcation line's posts down its middle; the truce huts astride the line,
    corrugated roofs, a kerb of concrete between them; watchtowers and a bunker of sandbags each side"""
    black, red, white = 1, 2, 3
    rnd = random.Random(seed)
    for y in range(SIZE):                            # the grass: tufts, darker patches
        for x in range(SIZE):
            if canvas.wall_at(x, y) or canvas.barrier_at(x, y):
                continue
            if smooth_noise(x, y, 12.0, seed) > 0.66 and dots(x, y, 2) or noise(x, y, seed + 1) < 0.025:
                canvas.put(x, y, black)
    zone = barrier_pixels(arena)
    top_edge = min(y for _, y in zone)
    bottom_edge = max(y for _, y in zone)
    for x, y in zone:                                # the zone: raked earth, the wire along both edges
        canvas.put(x, y, black if dots(x, y, 9) else (white if noise(x, y, seed + 2) < 0.03 else 0))
        if y - top_edge < 4 or bottom_edge - y < 4:
            v = (y - top_edge) if y - top_edge < 4 else bottom_edge - y
            canvas.put(x, y, white if (x + v * 2) % 5 in (0, 1) and v in (0, 1, 2) else black)
    middle = (top_edge + bottom_edge) // 2
    for x in range(8, SIZE - 8, 12):                 # the line: its posts
        if canvas.barrier_at(x, middle):
            canvas.rect(x, middle - 2, x + 1, middle + 2, white)
            canvas.put(x, middle - 3, red)
    for _ in range(30):                              # mines' signs: red triangles
        x, y = rnd.randrange(8, SIZE - 8), rnd.randrange(top_edge + 5, bottom_edge - 8)
        if all(canvas.barrier_at(x + dx, y + dy) for dx in (-3, 3) for dy in (0, 4)) and abs(y - middle) > 4:
            for k in range(4):
                canvas.rect(x - k, y + k, x + k, y + k, red)
            canvas.put(x, y + 2, white)
    for group in components(arena)[1:]:
        pixels = group_pixels(group)
        left, top_, right, bottom = bounds(group)
        if bottom - top_ >= 4:                        # the truce huts: corrugated roofs, the kerb under them
            paint_solid(canvas, pixels, lambda x, y, d: black if d == 1 else (white if x % 3 else black),
                        lambda x, v: black if v == FACE - 1 else (white if v % 2 else black))
        elif len(group) == 4:                         # watchtowers
            paint_solid(canvas, pixels, lambda x, y, d: white if d == 1 else red if d == 2 else
                        (black if dots(x, y, 8) else white), lambda x, v: black)
        else:                                         # bunkers: sandbags
            paint_solid(canvas, pixels, lambda x, y, d: black if d == 1 or (y % 4 == 0) or
                        (x + (y // 4) * 3) % 6 == 0 else white, lambda x, v: black if v % 2 else white)
    for y in range(middle - 1, middle + 2):           # the kerb between the huts, the line itself
        for x in range(13 * CELL + 2, 18 * CELL - 2):
            canvas.put(x, y, white)
    paint_text(canvas, 104, middle - 12, "MDL", white)
    paint_edge(canvas, arena, lambda x, y, d: white if d == 1 else black if dots(x, y, 10) else 0,
               lambda x, v: black)
    paint_shadows(canvas, black, 5)


def theme_archipelago(canvas, arena, seed):
    """Camps on islands in a frozen sea: snow on the land, drifts and footprints; the sea dark, ice floes on it,
    black rocks along the shores; bridges of planks; the barracks' long roofs under snow, their chimneys smoking;
    the commandant's tower, a red star on it"""
    blue, black, red = 1, 2, 3
    rnd = random.Random(seed)
    for y in range(SIZE):                            # snow: drifts in blue shadow
        for x in range(SIZE):
            if canvas.wall_at(x, y) or canvas.barrier_at(x, y):
                continue
            if smooth_noise(x, y, 10.0, seed) > 0.66 and dots(x, y, 3):
                canvas.put(x, y, blue)
    for _ in range(10):                              # footprints, wandering
        x, y = rnd.randrange(16, SIZE - 16), rnd.randrange(16, SIZE - 16)
        for step in range(40):
            if not canvas.wall_at(x, y) and not canvas.barrier_at(x, y) and step % 3 == 0:
                canvas.put(x + (step // 3) % 2 * 2, y, black)
            x += rnd.choice((-1, 0, 1, 1))
            y += rnd.choice((-1, 0, 1))
    # The sea: dark water, ice floes, rocks where it meets the land
    for x, y in barrier_pixels(arena):
        floe = smooth_noise(x, y, 7.0, seed + 3) > 0.68
        canvas.put(x, y, 0 if floe and not (x * 3 + y) % 11 == 0 else blue if dots(x, y, 12) else black)
    for x, y in barrier_pixels(arena):
        near = any(not canvas.barrier_at(x + dx, y + dy) and not canvas.wall_at(x + dx, y + dy)
                   for dx, dy in ((2, 0), (-2, 0), (0, 2), (0, -2)))
        if near and noise(x, y, seed + 4) < 0.6:
            canvas.put(x, y, black)
    # The bridges: planks across the way over, rails along their sides
    for (c, r), way in crossing_cells(arena).items():
        for y in range(r * CELL, r * CELL + CELL):
            for x in range(c * CELL, c * CELL + CELL):
                across = x if way == "h" else y
                canvas.put(x, y, black if across % 4 == 0 else (0 if dots(x, y, 13) else blue))
    for (c, r), way in crossing_cells(arena).items():
        for k in range(CELL):
            if way == "h":
                for y in (r * CELL, r * CELL + CELL - 1):
                    if canvas.barrier_at(c * CELL + k, y + (-1 if y == r * CELL else 1)):
                        canvas.put(c * CELL + k, y, red)
            else:
                for x in (c * CELL, c * CELL + CELL - 1):
                    if canvas.barrier_at(x + (-1 if x == c * CELL else 1), r * CELL + k):
                        canvas.put(x, r * CELL + k, red)
    for group in components(arena)[1:]:
        pixels = group_pixels(group)
        left, top_, right, bottom = bounds(group)
        if len(group) == 4 and 12 < left < 19:       # the commandant's tower
            paint_solid(canvas, pixels, lambda x, y, d: black if d == 1 else red if d == 2 else 0,
                        lambda x, v: black if v % 2 else red)
            paint_star(canvas, (left + 1) * CELL, (top_ + 1) * CELL - 1, 6, red, red, black)
            continue
        paint_solid(canvas, pixels, lambda x, y, d: black if d == 1 else (0 if dots(x, y, 13) else blue)
                    if y % 6 else black, lambda x, v: black if v == FACE - 1 else (red if x % 6 == 3 and
                                                                                       v in (1, 2) else black))
        cx = (left + right + 1) * CELL // 2          # a chimney, its smoke drifting east
        cy = top_ * CELL + 4
        canvas.rect(cx, cy, cx + 2, cy + 2, black)
        for k in range(1, 14):
            sx, sy = cx + 1 + k, cy - 1 - k // 3 + int(math.sin(k * 0.8) * 1.5)
            if (sx + sy) % 2 == 0:
                canvas.put(sx, sy, blue)
    paint_edge(canvas, arena, lambda x, y, d: 0 if d == 1 else black if dots(x, y, 8) else blue,
               lambda x, v: black)
    paint_shadows(canvas, blue, 5)


def theme_collective(canvas, arena, seed):
    """The Collective, a collective farm at harvest: wheat in rows, a different way in each field, some cut to
    stubble; the ditches, dark water and green reeds; plank crossings; the barn's red roof; the silo; haystacks; a
    tractor at work"""
    green, red, black = 1, 2, 3
    for y in range(SIZE):                            # the fields: rows of wheat, each field its own way
        for x in range(SIZE):
            if canvas.wall_at(x, y) or canvas.barrier_at(x, y):
                continue
            field = (x // 128) + (y // 84) * 2
            way = (x, y, x + y, x - y, y, x)[field % 6]
            if smooth_noise(x, y, 30.0, seed + field) > 0.66:          # cut: stubble
                if dots(x, y, 2):
                    canvas.put(x, y, black)
            elif way % 6 == 0 and dots(x, y, 7):
                canvas.put(x, y, green if dots(x, y, 4) else black)
            elif noise(x, y, seed) < 0.03:
                canvas.put(x, y, red)                                    # poppies
    # The ditches: dark water, reeds along their banks
    for x, y in barrier_pixels(arena):
        bank = any(not canvas.barrier_at(x + dx, y + dy) and not canvas.wall_at(x + dx, y + dy)
                   for dx, dy in ((2, 0), (-2, 0), (0, 2), (0, -2)))
        if bank:
            canvas.put(x, y, green if noise(x, y, seed + 2) < 0.7 else black)
        else:
            canvas.put(x, y, black if not (dots(x, y, 2) and (x + y) % 7 == 0) else green)
    for (c, r), way in crossing_cells(arena, longest=4).items():     # the crossings: earth, planked
        for y in range(r * CELL, r * CELL + CELL):
            for x in range(c * CELL, c * CELL + CELL):
                across = x if way == "h" else y
                canvas.put(x, y, black if across % 3 == 0 else (red if dots(x, y, 3) else 0))
    for group in components(arena)[1:]:
        pixels = group_pixels(group)
        left, top_, right, bottom = bounds(group)
        if len(group) == 4:                          # haystacks: round, combed, tied
            cx, cy = (left + 1) * CELL, (top_ + 1) * CELL
            for y in range(cy - 9, cy + 9):
                for x in range(cx - 9, cx + 9):
                    d = math.hypot(x - cx + 0.5, (y - cy + 0.5) * 1.1)
                    if d < 8.5:
                        canvas.put(x, y, black if d > 7.5 or (int(math.atan2(y - cy, x - cx) * 6) % 2 and
                                                               dots(x, y, 5)) else 0)
            canvas.rect(cx - 1, cy - 1, cx, cy, red)
        elif right - left == bottom - top_:          # the silo
            cx, cy = (left + right + 1) * CELL / 2, (top_ + bottom + 1) * CELL / 2
            for y in range(top_ * CELL, (bottom + 1) * CELL):
                for x in range(left * CELL, (right + 1) * CELL):
                    d = math.hypot(x - cx + 0.5, y - cy + 0.5)
                    if d < 12:
                        canvas.put(x, y, black if d > 11 or abs(d - 7) < 0.6 else green if
                                   (x - cx) + (y - cy) < -3 else green if dots(x, y, 9) else black)
            paint_star(canvas, cx, cy, 4.5, red, red, red)
        else:                                        # the barn: a red roof, its ridge, the doors on its face
            paint_solid(canvas, pixels, lambda x, y, d: black if d == 1 or y == (top_ * CELL + bottom * CELL + 8)
                        // 2 else (red if (x % 4) else black), lambda x, v: black if v == FACE - 1 or x % 10 in
                        (0, 1) else red, face_height=6)
    # A tractor at the edge of the cut, ploughing
    tx, ty = 200, 196
    canvas.sprite(tx, ty, ("..bb.....", ".brrrrr..", "bbrrrrrbb", "bbrrrrrbb", ".brrrrr..", "..bb....."),
                  {"b": black, "r": red})
    for k in range(1, 20):
        canvas.put(tx - k, ty + 2, black)
        canvas.put(tx - k, ty + 4, black)
    paint_words(canvas, 10, 241, "СЛАВА ТРУДУ", red)
    paint_edge(canvas, arena, lambda x, y, d: black if d == 1 else green if dots(x, y, 10) else 0,
               lambda x, v: black)
    paint_shadows(canvas, black, 4)


def theme_metro(canvas, arena, seed):
    """The Metro, a palace underground: marble floors in a pattern of stars and squares; the track pits, rails on
    sleepers, the platforms' red edges; columns of marble, their capitals red; the escalators' well, its steps going
    down; kiosks; the station's name on its walls"""
    red, blue, black = 1, 2, 3
    for y in range(SIZE):                            # marble: squares, veined, a border round each
        for x in range(SIZE):
            if canvas.wall_at(x, y) or canvas.barrier_at(x, y):
                continue
            u, v = x % 32, y % 32
            if u in (0, 1) or v in (0, 1):
                canvas.put(x, y, blue if (x + y) % 2 else 0)
            elif abs(u - 16) + abs(v - 16) == 8:
                canvas.put(x, y, red)
            elif smooth_noise(x, y, 5.0, seed) > 0.78 and dots(x, y, 4):
                canvas.put(x, y, blue)
    # The track pits: dark, the sleepers, two rails each track; the platforms' edges red, dashed
    pit = barrier_pixels(arena)
    for x, y in pit:
        canvas.put(x, y, black)
    for x, y in pit:
        top = min(yy for xx, yy in pit if xx == x and abs(yy - y) < 24)
        v = y - top
        if v in (6, 17):
            canvas.put(x, y, 0)                      # rails, polished
        elif 4 <= v <= 19 and x % 6 in (0, 1):
            canvas.put(x, y, red if v not in (6, 17) else 0)
        elif v in (0, 23):
            canvas.put(x, y, red if (x // 4) % 2 else 0)
    for group in components(arena)[1:]:
        pixels = group_pixels(group)
        left, top_, right, bottom = bounds(group)
        if len(group) == 16:                         # the escalators' well
            for x, y in pixels:
                d = min(x - left * CELL, (right + 1) * CELL - 1 - x, y - top_ * CELL, (bottom + 1) * CELL - 1 - y)
                canvas.put(x, y, red if d < 2 else black if d < 3 else
                           (0 if (y + x // 10) % 4 == 0 else blue if x % 10 in (0, 9) else black))
        elif top_ in (1, 29):                        # kiosks: red roofs, striped awnings
            paint_solid(canvas, pixels, lambda x, y, d: black if d == 1 else red if (x // 2) % 2 else 0,
                        lambda x, v: black if v == FACE - 1 else blue)
        else:                                        # columns: marble, red capitals
            paint_solid(canvas, pixels, lambda x, y, d: red if d <= 2 else (blue if dots(x, y, 7) else 0),
                        lambda x, v: black if v == FACE - 1 else blue if x % 3 == 0 else 0)
    paint_edge(canvas, arena, lambda x, y, d: red if d == 1 else blue if dots(x, y, 9) else black,
               lambda x, v: black if v == FACE - 1 else red if v == 0 else 0)
    for x0 in (40, 184):                              # the station's name, on the north and south walls
        for y0 in (1, 249):
            canvas.rect(x0 - 2, y0 - 1, x0 + 17, y0 + 5, black)
            paint_words(canvas, x0 + 1, y0, "МИР", 0)
    paint_shadows(canvas, blue, 4)


THEMES = {"moon": theme_moon, "bloc": theme_bloc, "garden": theme_garden, "works": theme_works,
          "gauntlet": theme_gauntlet, "citadel": theme_citadel, "panopticon": theme_panopticon,
          "members": theme_members, "checkpoint": theme_checkpoint, "havana": theme_havana,
          "dmz": theme_dmz, "archipelago": theme_archipelago, "collective": theme_collective, "metro": theme_metro}


def draw(arena, theme, seed):
    canvas = Canvas(arena)
    THEMES[theme](canvas, arena, seed)
    image = Image.new("P", (SIZE, SIZE))
    image.putpalette([value for colour in arena.colours for value in colour] + [0] * (3 * 252))
    image.putdata(canvas.pixels)
    return image


def square(image):
    """A picture of SIZE by SIZE pixels drawn as the screen shows them: twice as wide"""
    return image.resize((SIZE * 2, SIZE * 2), Image.NEAREST)


# Converting

def quantised(picture, arena):
    """The picture squeezed to SIZE by SIZE, as the arena's colours 0 to 3"""
    if picture.mode == "P" and len(picture.getpalette() or []) >= 12 and \
            [tuple(picture.getpalette()[i * 3:i * 3 + 3]) for i in range(4)] == arena.colours and \
            max(picture.getdata()) < 4:
        scaled = picture.resize((SIZE, SIZE), Image.NEAREST)
        return bytes(scaled.getdata())
    scaled = picture.convert("RGB").resize((SIZE, SIZE), Image.LANCZOS)
    out = bytearray()
    for r, g, b in scaled.getdata():
        out.append(min(range(4), key=lambda i: (arena.colours[i][0] - r) ** 2 + (arena.colours[i][1] - g) ** 2
                       + (arena.colours[i][2] - b) ** 2))
    return bytes(out)


def screen_bytes(pixels):
    """The picture's bytes in the screen's order: each text row's 32 cells, 8 bytes down each"""
    memory = bytearray(SIZE * SIZE // 4)
    for y in range(SIZE):
        for column in range(SIZE // 4):
            byte = 0
            for p in range(4):
                colour = pixels[y * SIZE + column * 4 + p]
                byte |= ((colour >> 1) & 1) << (7 - p) | (colour & 1) << (3 - p)
            memory[(y >> 3) * 512 + column * 8 + (y & 7)] = byte
    return bytes(memory)


def run_length(data):
    out = bytearray()
    i = 0
    while i < len(data):
        run = 1
        while i + run < len(data) and data[i + run] == data[i] and run < 127:
            run += 1
        if run >= 3:
            out += bytes([0x80 | run, data[i]])
            i += run
            continue
        start = i
        while i < len(data) and i - start < 127:
            if i + 2 < len(data) and data[i] == data[i + 1] == data[i + 2]:
                break
            i += 1
        out += bytes([i - start]) + data[start:i]
    return bytes(out)


def unrun(data):
    out = bytearray()
    i = 0
    while i < len(data):
        code = data[i]
        if code > 0x80:
            out += bytes([data[i + 1]]) * (code & 0x7F)
            i += 2
        else:
            out += data[i + 1:i + 1 + code]
            i += 1 + code
    return bytes(out)


def preview(pixels, arena):
    """The picture as the screen shows it, at 512 by 512, the wall cells outlined, the barriers' in dashes, and the
    starts marked"""
    image = Image.new("RGB", (SIZE, SIZE))
    image.putdata([arena.colours[p] for p in pixels])
    image = image.resize((SIZE * 2, SIZE * 2), Image.NEAREST).convert("RGBA")
    overlay = Image.new("RGBA", image.size)
    pen = ImageDraw.Draw(overlay)
    unit = 2 * CELL
    for r in range(ROWS):
        for c in range(COLS):
            if arena.wall(c, r):
                for dc, dr, line in ((0, -1, ((0, 0), (1, 0))), (0, 1, ((0, 1), (1, 1))),
                                     (-1, 0, ((0, 0), (0, 1))), (1, 0, ((1, 0), (1, 1)))):
                    if not arena.wall(c + dc, r + dr):
                        (x0, y0), (x1, y1) = line
                        pen.line(((c + x0) * unit, (r + y0) * unit, (c + x1) * unit, (r + y1) * unit),
                                 fill=(255, 255, 255, 220), width=1)
            elif arena.barrier(c, r):
                for dc, dr, line in ((0, -1, ((0, 0), (1, 0))), (0, 1, ((0, 1), (1, 1))),
                                     (-1, 0, ((0, 0), (0, 1))), (1, 0, ((1, 0), (1, 1)))):
                    if not arena.wall(c + dc, r + dr) and not arena.barrier(c + dc, r + dr):
                        (x0, y0), (x1, y1) = line
                        for i in range(0, unit, 4):
                            a = ((c + x0) * unit + (x1 - x0) * i, (r + y0) * unit + (y1 - y0) * i)
                            b = (a[0] + (x1 - x0) * 2, a[1] + (y1 - y0) * 2)
                            pen.line((*a, *b), fill=(0, 255, 255, 230), width=1)
    for n, (x, y) in arena.starts.items():
        pen.ellipse((x * 2 - 16, y * 2 - 16, x * 2 + 16, y * 2 + 16), outline=(255, 255, 255, 200))
        pen.text((x * 2 - 3, y * 2 - 6), str(n), fill=(255, 255, 255, 255))
    return Image.alpha_composite(image, overlay).convert("RGB")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    drawing = commands.add_parser("draw", help="paint a picture from an arena's walls")
    drawing.add_argument("arena")
    drawing.add_argument("theme", choices=sorted(THEMES))
    drawing.add_argument("--out", help="the picture, by default art/arenas/NAME.png")
    drawing.add_argument("--seed", type=int, default=1)
    converting = commands.add_parser("convert", help="make an arena's picture file from a picture")
    converting.add_argument("arena")
    converting.add_argument("picture", nargs="?", help="by default art/arenas/NAME.png")
    converting.add_argument("--preview", help="the picture as the screen shows it, with the walls outlined")
    arguments = parser.parse_args()
    arena = Arena(arguments.arena)
    stem = arena.filepath.stem
    if arguments.command == "draw":
        out_filepath = Path(arguments.out or GAME_DIRPATH / "art" / "arenas" / f"{stem}.png")
        out_filepath.parent.mkdir(parents=True, exist_ok=True)
        square(draw(arena, arguments.theme, arguments.seed)).save(out_filepath)
        print(f"make-arena: {out_filepath}")
        return
    picture_filepath = Path(arguments.picture or GAME_DIRPATH / "art" / "arenas" / f"{stem}.png")
    pixels = quantised(Image.open(picture_filepath), arena)
    data = run_length(screen_bytes(pixels))
    assert unrun(data) == screen_bytes(pixels)
    arena.picture_filepath().write_bytes(data)
    print(f"make-arena: {arena.picture_filepath()}, {len(data)} bytes")
    if arguments.preview:
        preview(pixels, arena).save(arguments.preview)


if __name__ == "__main__":
    main()
