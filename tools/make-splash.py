#!/usr/bin/env python3
"""Make the splash screen: a picture as a MODE 1 screen in black, cyan, magenta and yellow.

    uv run --with pillow python tools/make-splash.py [PICTURE] [--out FILE] [--preview FILE.png] [--dither MODE]

The picture (default art/splash.png) is scaled to MODE 1's 320 by 256 pixels, which the monitor shows at 4:3, and
each pixel is given the nearest of the four colours, which suits flat colour such as the cover art (--dither floyd
dithers instead). The cover's subheading, too small to survive the scaling, is then redrawn in a pixel font made for
the size (see SUBHEADING; --keep-subheading leaves it as scaled). The file is the screen's memory, &3000 to &7FFF, 20480 bytes, to be loaded there whole (as *LOAD would), with
the palette set by VDU 19 to logical 0 black, 1 cyan, 2 magenta, 3 yellow (SETUP_VDU, which classwar.cmd sends). It is
written to build/splash/splash-scr, and with --preview the picture as the screen shows it, at 640 by 512.
"""

import argparse
from pathlib import Path

from PIL import Image

GAME_DIRPATH = Path(__file__).resolve().parent.parent
WIDTH, HEIGHT = 320, 256
# Logical colours 0 to 3, and the physical colours the palette gives them: black, cyan, magenta, yellow
COLOURS = ((0, 0, 0), (0, 255, 255), (255, 0, 255), (255, 255, 0))
PHYSICAL = (0, 6, 5, 3)
# What classwar.cmd sends before loading the screen: MODE 1, the palette, no cursor, and the VDU drivers off (VDU 21),
# so that nothing Panos prints writes over the picture until the game turns them on again (VDU 6)
SETUP_VDU = bytes([22, 1, 23, 1, 0, 0, 0, 0, 0, 0, 0, 0]
                  + [code for logical, physical in enumerate(PHYSICAL) for code in (19, logical, physical, 0, 0, 0)]
                  + [21])


def quantised(picture, dither):
    """The picture at 320 by 256, as logical colours 0 to 3."""
    scaled = picture.convert("RGB").resize((WIDTH, HEIGHT), Image.LANCZOS)
    palette = Image.new("P", (1, 1))
    flat = [value for colour in COLOURS for value in colour]
    palette.putpalette(flat + flat[:3] * (256 - len(COLOURS)))
    method = Image.Dither.FLOYDSTEINBERG if dither == "floyd" else Image.Dither.NONE
    return scaled.quantize(palette=palette, dither=method)


# The subheading: its words, and where they go: a line rising to the right as the cover's does, from its left end's
# baseline to its right end's, between LEFT and RIGHT, a little wider than the cover's so that the words have room;
# the yellow there, in pieces that stay within TOP and BOTTOM, is
# the scaled lettering, cleared before the words are drawn again
SUBHEADING = "Exercise your right to override inherited property."
SUBHEADING_LEFT, SUBHEADING_RIGHT = 26, 293
SUBHEADING_BASELINES = (80, 71)
SUBHEADING_TOP, SUBHEADING_BOTTOM = 60, 82
YELLOW = 3

# A bold italic pixel font: each letter's rows from the cap height down, 7 rows to the baseline and 2 below it for
# descenders; lowercase letters start 2 rows down. Bold is made by drawing each letter twice, a pixel apart; italic
# by moving the rows above the x-height's middle a pixel to the right.
FONT = {
    "E": ("####", "#...", "#...", "###.", "#...", "#...", "####"),
    "c": ("", "", ".##", "#..", "#..", "#..", ".##"),
    "d": ("...#", "...#", ".###", "#..#", "#..#", "#..#", ".###"),
    "e": ("", "", ".##.", "#..#", "####", "#...", ".###"),
    "g": ("", "", ".###", "#..#", "#..#", "#..#", ".###", "...#", "###."),
    "h": ("#...", "#...", "###.", "#..#", "#..#", "#..#", "#..#"),
    "i": ("#", "", "#", "#", "#", "#", "#"),
    "n": ("", "", "###.", "#..#", "#..#", "#..#", "#..#"),
    "o": ("", "", ".##.", "#..#", "#..#", "#..#", ".##."),
    "p": ("", "", "###.", "#..#", "#..#", "#..#", "###.", "#...", "#..."),
    "r": ("", "", "#.#", "##.", "#..", "#..", "#.."),
    "s": ("", "", ".###", "#...", ".##.", "...#", "###."),
    "t": ("", "#..", "###", "#..", "#..", "#..", ".##"),
    "u": ("", "", "#..#", "#..#", "#..#", "#..#", ".###"),
    "v": ("", "", "#...#", "#...#", ".#.#.", ".#.#.", "..#.."),
    "x": ("", "", "#...#", ".#.#.", "..#..", ".#.#.", "#...#"),
    "y": ("", "", "#..#", "#..#", "#..#", "#..#", ".###", "...#", "###."),
    ".": ("", "", "", "", "", "", "#"),
}


def glyph_width(ch):
    return max(len(row) for row in FONT[ch]) + 1          # one more for the bold


def paint_subheading(image):
    """Clear the scaled subheading from IMAGE (at 320 by 256, colours 0 to 3) and draw it again, black edged"""
    pixels = image.load()
    seen = set()
    for y0 in range(SUBHEADING_TOP, SUBHEADING_BOTTOM + 1):
        for x0 in range(SUBHEADING_LEFT - 6, SUBHEADING_RIGHT + 6):
            if pixels[x0, y0] != YELLOW or (x0, y0) in seen:
                continue
            piece, todo = [], [(x0, y0)]
            seen.add((x0, y0))
            while todo:
                x, y = todo.pop()
                piece.append((x, y))
                for p in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= p[0] < WIDTH and 0 <= p[1] < HEIGHT and p not in seen and pixels[p] == YELLOW:
                        seen.add(p)
                        todo.append(p)
            if all(SUBHEADING_TOP <= y <= SUBHEADING_BOTTOM and SUBHEADING_LEFT - 6 <= x < SUBHEADING_RIGHT + 6
                   for x, y in piece):
                for p in piece:
                    pixels[p] = 0
    words = SUBHEADING.split()
    inked = sum(glyph_width(ch) + 1 for word in words for ch in word) - len(words)
    space = (SUBHEADING_RIGHT - SUBHEADING_LEFT - inked) / (len(words) - 1)
    (left_base, right_base), dots = SUBHEADING_BASELINES, set()
    x = SUBHEADING_LEFT
    for word in words:
        # Each word on its own baseline, where the line is at its middle, so that the letters stay level
        width = sum(glyph_width(ch) + 1 for ch in word) - 1
        middle = x + width / 2
        base = round(left_base + (right_base - left_base) * (middle - SUBHEADING_LEFT)
                     / (SUBHEADING_RIGHT - SUBHEADING_LEFT))
        for ch in word:
            for row, line in enumerate(FONT[ch]):
                slant = 1 if row < 4 else 0
                for column, bit in enumerate(line):
                    if bit == "#":
                        for bold in (0, 1):
                            dots.add((round(x) + column + slant + bold, base - 6 + row))
            x += glyph_width(ch) + 1
        x += space
    for x, y in dots:                                     # a black edge, then the letters
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if (x + dx, y + dy) not in dots:
                    pixels[x + dx, y + dy] = 0
    for p in dots:
        pixels[p] = YELLOW


def cover(picture, dither="none", keep_subheading=False):
    """The picture as the screen has it: quantised, its subheading redrawn"""
    image = quantised(picture, dither)
    if not keep_subheading:
        paint_subheading(image)
    return image


def screen_bytes(image):
    """MODE 1's screen memory for the picture: 32 rows of 80 character cells, each 8 bytes down; a byte holds 4
    pixels, the left in bits 7 and 3, colour = bit 7 * 2 + bit 3."""
    pixels = image.load()
    memory = bytearray(WIDTH * HEIGHT // 4)
    for y in range(HEIGHT):
        for column in range(WIDTH // 4):
            byte = 0
            for p in range(4):
                colour = pixels[column * 4 + p, y]
                byte |= ((colour >> 1) & 1) << (7 - p) | (colour & 1) << (3 - p)
            memory[(y >> 3) * 640 + column * 8 + (y & 7)] = byte
    return bytes(memory)


def preview(image):
    rgb = Image.new("RGB", (WIDTH, HEIGHT))
    pixels, out = image.load(), rgb.load()
    for y in range(HEIGHT):
        for x in range(WIDTH):
            out[x, y] = COLOURS[pixels[x, y]]
    return rgb.resize((640, 512), Image.NEAREST)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("picture", nargs="?", type=Path, default=GAME_DIRPATH / "art" / "splash.png")
    parser.add_argument("--out", type=Path, default=GAME_DIRPATH / "build" / "splash" / "splash-scr")
    parser.add_argument("--preview", type=Path)
    parser.add_argument("--dither", choices=("floyd", "none"), default="none")
    parser.add_argument("--keep-subheading", action="store_true", help="leave the subheading as it is scaled")
    arguments = parser.parse_args()
    image = cover(Image.open(arguments.picture), arguments.dither, arguments.keep_subheading)
    arguments.out.parent.mkdir(parents=True, exist_ok=True)
    arguments.out.write_bytes(screen_bytes(image))
    if arguments.preview:
        preview(image).save(arguments.preview)
    print(f"make-splash: {arguments.out}, {WIDTH * HEIGHT // 4} bytes")


if __name__ == "__main__":
    main()
