#!/usr/bin/env python3
"""Make the panel's logo: art/logo.txt, a pixel map, as art/logo.dat, the cells the game draws.

    uv run --with pillow python tools/make-logo.py [--preview build/logo.png]

art/logo.txt is the top of the panel, text columns 32 to 39 and rows 0 to 3: 64 by 32 MODE 1 pixels at most, a
character a pixel: c for CLASS's ink, w for WARFARE's and its stripe's, anything else none. Edit it by hand.

art/logo.dat is records of 11 bytes: a role (0 CLASS, 1 WARFARE, 2 the shadow, a pixel right and below every inked
one), a cell's column (0 to 7, from column 32) and row, and its 8 lines of pixels, as VDU 23 takes them. The game
plots each role's cells as a character in that role's colour at the graphics cursor (VDU 5), the shadow first, so
the arena's floor shows through, and picks the colours from the arena's palette (classwar.py, Screen.draw_logo).
--preview draws it as the game would in some of the arenas' palettes.
"""

import argparse
from pathlib import Path

GAME_DIRPATH = Path(__file__).resolve().parent.parent
COLUMNS, ROWS = 8, 4
ROLES = ("c", "w", "s")
BBC_RGB = [(0, 0, 0), (255, 0, 0), (0, 255, 0), (255, 255, 0), (0, 0, 255), (255, 0, 255), (0, 255, 255),
           (255, 255, 255)]


def read_map(filepath):
    lines = filepath.read_text().splitlines()
    width, height = COLUMNS * 8, ROWS * 8
    if len(lines) > height or any(len(line) > width for line in lines):
        raise SystemExit(f"make-logo: {filepath} is more than {width} by {height}")
    grid = [[line[x] if x < len(line) else "." for x in range(width)] for line in lines]
    grid += [["."] * width for _ in range(height - len(grid))]
    for y in range(height):                     # the shadow: under every inked pixel, a pixel right and below
        for x in range(width):
            if grid[y][x] in "cw" and y + 1 < height and x + 1 < width and grid[y + 1][x + 1] not in "cw":
                grid[y + 1][x + 1] = "s"
    return grid


def records(grid):
    out = bytearray()
    for role, mark in enumerate(("s", "c", "w")):
        for row in range(ROWS):
            for column in range(COLUMNS):
                lines = []
                for y in range(8):
                    byte = 0
                    for x in range(8):
                        if grid[row * 8 + y][column * 8 + x] == mark or mark == "s" and grid[row * 8 + y][column * 8 + x] in "cw":
                            byte |= 0x80 >> x
                    lines.append(byte)
                if any(lines):
                    out += bytes([(2, 0, 1)[role], column, row, *lines])
    return bytes(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--preview", type=Path)
    arguments = parser.parse_args()
    grid = read_map(GAME_DIRPATH / "art" / "logo.txt")
    data = records(grid)
    (GAME_DIRPATH / "art" / "logo.dat").write_bytes(data)
    print(f"make-logo: art/logo.dat, {len(data) // 11} cells")
    if arguments.preview:
        from PIL import Image
        palettes = {"garden": (0, 1, 2, 3), "citadel": (4, 0, 6, 7), "gauntlet": (1, 0, 3, 7), "works": (0, 5, 6, 3)}
        image = Image.new("RGB", (64 * len(palettes) + 8 * (len(palettes) - 1), 32), (40, 40, 40))
        for i, palette in enumerate(palettes.values()):
            inks = logo_inks(palette)
            for y in range(32):
                for x in range(64):
                    mark = grid[y][x]
                    logical = 0
                    if mark == "s" and inks[2] is not None:
                        logical = inks[2]
                    elif mark in "cw":
                        logical = inks["cw".index(mark)]
                    image.putpixel((i * 72 + x, y), BBC_RGB[palette[logical]])
        arguments.preview.parent.mkdir(parents=True, exist_ok=True)
        image.resize((image.width * 8, image.height * 8), Image.NEAREST).save(arguments.preview)
        print(f"make-logo: {arguments.preview}")


def logo_inks(palette):
    """The logical colours for CLASS, WARFARE and the shadow (None for none) in an arena's PALETTE: classwar.py's"""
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


if __name__ == "__main__":
    main()
