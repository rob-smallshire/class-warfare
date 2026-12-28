#!/usr/bin/env python3
"""Make the splash screen: a picture as a MODE 1 screen in black, cyan, magenta and yellow.

    uv run --with pillow python tools/make-splash.py [PICTURE] [--out FILE] [--preview FILE.png] [--dither MODE]

The picture (default art/splash.png) is scaled to MODE 1's 320 by 256 pixels, which the monitor shows at 4:3, and
each pixel is given the nearest of the four colours, which suits flat colour such as the cover art (--dither floyd
dithers instead). The file is the screen's memory, &3000 to &7FFF, 20480 bytes, to be loaded there whole (as *LOAD would), with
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
    arguments = parser.parse_args()
    image = quantised(Image.open(arguments.picture), arguments.dither)
    arguments.out.parent.mkdir(parents=True, exist_ok=True)
    arguments.out.write_bytes(screen_bytes(image))
    if arguments.preview:
        preview(image).save(arguments.preview)
    print(f"make-splash: {arguments.out}, {WIDTH * HEIGHT // 4} bytes")


if __name__ == "__main__":
    main()
