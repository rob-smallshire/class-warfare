#!/usr/bin/env python3
"""Make an arena's picture, the background the game puts into the screen before a round.

    uv run --with pillow python tools/make-arena.py draw ARENA THEME [--out PICTURE.png] [--seed N]
    uv run --with pillow python tools/make-arena.py convert ARENA [PICTURE.png] [--preview PREVIEW.png]

ARENA is an arena's file, such as arenas/pillars.arn (classwar.py's Arena says what is in one). An arena's picture is
256 by 256 pixels in MODE 1, text columns 0 to 31, in the arena's four colours. The screen shows its pixels twice as
wide as they are tall, so a picture drawn square, at any size, is squeezed to 256 by 256 as it is converted.

draw paints a picture from the arena's walls in a theme (see THEMES): the walls as blocks seen from above and a
little to the south, their tops textured and their south faces showing, shadows, and things on the floor; the floor
mostly black, so the tanks show on it. It writes PICTURE.png, by default art/arenas/NAME.png, square, at 512 by 512.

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
GRID = "#. 123456"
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


def components(arena):
    """The walls as groups of joined cells, each a set of (c, r), the edge's group first"""
    seen, groups = set(), []
    for r in range(ROWS):
        for c in range(COLS):
            if arena.wall(c, r) and (c, r) not in seen:
                group, todo = set(), [(c, r)]
                seen.add((c, r))
                while todo:
                    cc, rr = todo.pop()
                    group.add((cc, rr))
                    for nc, nr in ((cc + 1, rr), (cc - 1, rr), (cc, rr + 1), (cc, rr - 1)):
                        if 0 <= nc < COLS and 0 <= nr < ROWS and arena.wall(nc, nr) and (nc, nr) not in seen:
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


THEMES = {"moon": theme_moon, "bloc": theme_bloc, "garden": theme_garden, "works": theme_works}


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
    """The picture as the screen shows it, at 512 by 512, the wall cells outlined and the starts marked"""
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
