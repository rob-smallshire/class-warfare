#!/usr/bin/env python3
"""The tanks' shapes: two designs, hull and turret turning apart, as pictures at 64 angles for host/sprites.asm.

    uv run python tools/tank-shapes.py [--check] [--preview PNG]

Each design is a hull, a solid silhouette in the tank's ink, and a turret: a ring in the tank's contrast (black),
then the turret and gun in its ink, so that the gun reads where it crosses the hull. Each is drawn in a 16 by 16 pixel
window, turning about the window's middle, the corner where pixels 7 and 8 meet both ways. A pixel is filled when its
middle is inside a polygon.

A shape that is the same either side of the way it faces needs only a quarter turn of its 64 angles, 0 to 16: the
others are the same pixels flipped, left for right (angle 32 - a) or top for bottom (64 - a), or both (a - 32). The
host does the flipping. So each design keeps 17 hull pictures and 17 turret pictures, at a bit a pixel, each as its
first row and its number of rows, then those rows: a hull's 2 bytes each, the pixels it covers; a turret's 4, the
pixels it covers and those of them in contrast.

Before them, at SHAPES_BASE, go the tables the host spreads a row into MODE 1 with (see expand_tables), and per
design 17 hull pointers then 17 turret pointers. SHAPES_BASE is in the host's main memory, free while the screen is
the shadow one, where the host's drawing code below &A000 reads it. Writes src/tank_shapes.c and src/tank_shapes.h,
for the 32016 to load; --check fails if they are out of date. --preview draws both designs at every hull angle,
magnified.
"""

import argparse
import math
import sys
from pathlib import Path

ROOT_DIRPATH = Path(__file__).resolve().parent.parent
WINDOW = 16
CENTRE = 8.0
ANGLES = 64
STORED = ANGLES // 4 + 1
SHAPES_BASE = 0x3000
POINTERS = SHAPES_BASE + 13 * 256    # after the tables: see host/sprites.asm


def rectangle(x0, x1, y0, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def polygon_circle(radius, sides, x=0.0, phase=0.5):
    return [(x + radius * math.cos(2 * math.pi * (i + phase) / sides),
             radius * math.sin(2 * math.pi * (i + phase) / sides)) for i in range(sides)]


# Shapes facing east, x ahead and y to the left, in pixels about the middle. Each layer is (tone, [polygons]).
DESIGNS = {
    # Long and narrow, pointed at the front, with a small round turret and a long thin gun
    "lancer": {
        "hull": [
            ("ink", [[(-7.0, -3.5), (4.0, -3.5), (7.0, -1.0), (7.0, 1.0), (4.0, 3.5), (-7.0, 3.5)]]),
        ],
        "turret": [
            ("contrast", [polygon_circle(3.3, 8, -1.0), rectangle(0.0, 7.9, -1.4, 1.4)]),
            ("ink", [polygon_circle(2.2, 8, -1.0), rectangle(0.0, 7.6, -0.6, 0.6)]),
        ],
    },
    # Short and wide, wider than it is long, with a big square turret and a short thick gun
    "brick": {
        "hull": [
            ("ink", [rectangle(-4.5, 4.5, -5.5, 5.5)]),
        ],
        "turret": [
            ("contrast", [rectangle(-3.3, 3.3, -3.3, 3.3), rectangle(0.0, 7.0, -2.0, 2.0)]),
            ("ink", [rectangle(-2.3, 2.3, -2.3, 2.3), rectangle(0.0, 6.7, -0.9, 0.9)]),
        ],
    },
}


def turned(points, angle):
    """POINTS turned anticlockwise by ANGLE 64ths of a turn, in the window's pixels: y down from its top"""
    c = math.cos(2 * math.pi * angle / ANGLES)
    s = math.sin(2 * math.pi * angle / ANGLES)
    return [(CENTRE + x * c - y * s, CENTRE - (x * s + y * c)) for x, y in points]


def row_span(points, y):
    """The x range where the horizontal line at Y crosses the convex polygon, or None"""
    xs = []
    for i in range(len(points)):
        (x0, y0), (x1, y1) = points[i], points[(i + 1) % len(points)]
        if (y0 <= y < y1) or (y1 <= y < y0):
            xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
    if len(xs) < 2:
        return None
    return min(xs), max(xs)


def pixels(points):
    """{row: (first, last)}: the pixels whose middles are inside the convex polygon"""
    rows = {}
    for row in range(WINDOW):
        span = row_span(points, row + 0.5)
        if span is None:
            continue
        first = math.ceil(span[0] - 0.5)
        last = math.floor(span[1] - 0.5)
        first, last = max(first, 0), min(last, WINDOW - 1)
        if first <= last:
            rows[row] = (first, last)
    return rows


def layer_parts(tone, polygons, angle):
    """A layer's parts: its polygons' pixels, merged row by row where they meet in a single run"""
    filled = [set() for _ in range(WINDOW)]
    for polygon in polygons:
        for row, (first, last) in pixels(turned(polygon, angle)).items():
            filled[row].update(range(first, last + 1))
    # Each row's runs. While the number of runs stays the same, each run goes on its part; when it changes, every
    # run starts a new part.
    parts = []
    open_parts = []
    for row in range(WINDOW):
        runs = []
        for x in sorted(filled[row]):
            if runs and runs[-1][1] == x - 1:
                runs[-1][1] = x
            else:
                runs.append([x, x])
        if len(runs) != len(open_parts):
            open_parts = []
            for run in runs:
                part = {"tone": tone, "first": row, "spans": []}
                parts.append(part)
                open_parts.append(part)
        for part, run in zip(open_parts, runs):
            part["spans"].append(tuple(run))
    return parts


def picture(layers, angle):
    parts = []
    for tone, polygons in layers:
        parts += layer_parts(tone, polygons, angle)
    return parts


def render(parts, image=None):
    """A 16 by 16 grid of None, 'ink' or 'contrast', painting PARTS in order over IMAGE"""
    image = image or [[None] * WINDOW for _ in range(WINDOW)]
    for part in parts:
        for i, (first, last) in enumerate(part["spans"]):
            for x in range(first, last + 1):
                image[part["first"] + i][x] = part["tone"]
    return image


def expand_tables():
    """A, B and C for each shift s, a page each, then REV: for a byte of 8 pixels at 1 bit a pixel, the MODE 1 bytes
    it makes, shifted right s pixels: A its first byte column, B its second, C the third it spills into; REV the byte
    with its pixels the other way round"""
    tables = {}
    for name, column in (("A", 0), ("B", 1), ("C", 2)):
        for shift in range(4):
            page = bytearray(256)
            for b in range(256):
                out = 0
                for q in range(4):
                    pixel = 4 * column + q - shift
                    if 0 <= pixel < 8 and b & (0x80 >> pixel):
                        out |= 0x88 >> q
                page[b] = out
            tables[name, shift] = page
    rev = bytearray(int(f"{b:08b}"[::-1], 2) for b in range(256))
    data = bytearray()
    for name in "ABC":
        for shift in range(4):
            data += tables[name, shift]
    return data + rev


def row_bytes(grid, row, tone):
    """The row's pixels, 2 bytes at 1 bit a pixel: those with TONE, or any tone if TONE is None"""
    bits = 0
    for x in range(WINDOW):
        cell = grid[row][x]
        if cell is not None and (tone is None or cell == tone):
            bits |= 0x8000 >> x
    return [bits >> 8, bits & 0xFF]


def encode(layers, angle, kind):
    """A hull's or a turret's picture: +0 its first row, +1 how many rows; then each row's pixels, and for a turret
    those of them in contrast"""
    grid = render(picture(layers, angle))
    used = [row for row in range(WINDOW) if any(grid[row])]
    out = [used[0], used[-1] - used[0] + 1]
    for row in range(used[0], used[-1] + 1):
        out += row_bytes(grid, row, None)
        if kind == "turret":
            out += row_bytes(grid, row, "contrast")
    return out


def build():
    """The bytes at SHAPES_BASE: the expansion tables (13 pages), then per design 17 hull pointers and 17 turret
    pointers, then the pictures"""
    data = expand_tables()
    pictures = []
    for design in DESIGNS.values():
        assert all(tone == "ink" for tone, _ in design["hull"]), "a hull is all ink"
        pictures += [encode(design["hull"], angle, "hull") for angle in range(STORED)]
        pictures += [encode(design["turret"], angle, "turret") for angle in range(STORED)]
    assert SHAPES_BASE + len(data) == POINTERS
    pointers = bytearray()
    body = bytearray()
    at = SHAPES_BASE + len(data) + 2 * len(pictures)
    for encoded in pictures:
        pointers += bytes([(at + len(body)) & 0xFF, (at + len(body)) >> 8])
        body += bytes(encoded)
    return data + pointers + body


def as_c(data):
    """src/tank_shapes.c and src/tank_shapes.h"""
    header = "\n".join([
        "/* Made by tools/tank-shapes.py: don't edit. The tanks' shapes, for host/sprites.asm, to be loaded at",
        " * TANK_SHAPES_BASE in the host's main memory. */",
        "",
        "#ifndef TANK_SHAPES_H",
        "#define TANK_SHAPES_H",
        "",
        f"#define TANK_SHAPES_BASE 0x{SHAPES_BASE:04x}",
        f"#define TANK_SHAPES_LENGTH {len(data)}",
        f"#define TANK_DESIGNS {len(DESIGNS)}",
        "",
        f"extern const unsigned char tank_shapes[{len(data)}];",
        "",
        "#endif",
        ""])
    lines = ["/* Made by tools/tank-shapes.py: don't edit. */", "", '#include "tank_shapes.h"', "",
             f"const unsigned char tank_shapes[{len(data)}] = {{"]
    for i in range(0, len(data), 12):
        lines.append("    " + " ".join(f"0x{b:02x}," for b in data[i:i + 12]))
    lines.append("};")
    return "\n".join(lines) + "\n", header


def full_angle(layers, angle):
    """The picture at any of the 64 angles, by flipping one of the stored 17, as the host does"""
    a = angle % ANGLES
    if a <= 16:
        stored, hflip, vflip = a, False, False
    elif a <= 32:
        stored, hflip, vflip = 32 - a, True, False
    elif a <= 48:
        stored, hflip, vflip = a - 32, True, True
    else:
        stored, hflip, vflip = 64 - a, False, True
    parts = []
    for part in picture(layers, stored):
        spans = part["spans"]
        if hflip:
            spans = [(15 - last, 15 - first) for first, last in spans]
        first = part["first"]
        if vflip:
            first = 15 - (first + len(spans) - 1)
            spans = spans[::-1]
        parts.append({"tone": part["tone"], "first": first, "spans": spans})
    return parts


def preview(png_filepath):
    from PIL import Image
    colours = {"ink": (255, 255, 0), "contrast": (0, 0, 0), None: (70, 70, 110)}
    scale = 6
    cell = WINDOW + 2
    image = Image.new("RGB", (16 * cell * scale, 2 * len(DESIGNS) * 4 * cell * scale // 2), (40, 40, 40))
    for d, design in enumerate(DESIGNS.values()):
        for angle in range(ANGLES):
            turret = (angle * 3 + 8) % ANGLES if angle % 2 else angle
            grid = render(full_angle(design["turret"], turret), render(full_angle(design["hull"], angle)))
            ox = (angle % 16) * cell
            oy = (d * 4 + angle // 16) * cell
            for y in range(WINDOW):
                for x in range(WINDOW):
                    colour = colours[grid[y][x]]
                    for i in range(scale):
                        for j in range(scale):
                            image.putpixel(((ox + x) * scale + i, (oy + y) * scale + j), colour)
    image.save(png_filepath)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail if src/tank_shapes.c or .h is out of date")
    parser.add_argument("--preview", help="a PNG of both designs at all 64 hull angles")
    arguments = parser.parse_args()
    data = build()
    source, header = as_c(data)
    outputs = {ROOT_DIRPATH / "src" / "tank_shapes.c": source, ROOT_DIRPATH / "src" / "tank_shapes.h": header}
    if arguments.check:
        stale = [path.name for path, text in outputs.items() if not path.is_file() or path.read_text() != text]
        if stale:
            sys.exit("tank-shapes: out of date: " + ", ".join(stale))
    else:
        for path, text in outputs.items():
            path.write_text(text)
        print(f"tank-shapes: {len(data)} bytes, &{SHAPES_BASE:04X} to &{SHAPES_BASE + len(data):04X}")
    if arguments.preview:
        preview(arguments.preview)


if __name__ == "__main__":
    main()
