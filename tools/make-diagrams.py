#!/usr/bin/env python3
"""The diagrams of where things are, and which way, for docs/robots.md and docs/tutorial.md.

    python3 tools/make-diagrams.py

writes docs/images/arena-xy.svg, headings.svg, turret.svg, bearing.svg and bump-hit.svg. Angles are the robots': in
256ths of a turn, anticlockwise from east; drawn on the page, where y grows downwards, as on the arena.
"""

import math
from pathlib import Path

GAME_DIRPATH = Path(__file__).resolve().parent.parent
IMAGES_DIRPATH = GAME_DIRPATH / "docs" / "images"

INK = "#222"
FAINT = "#bbb"
HULL = "#c8d8f0"
TURRET = "#3060c0"
ARENA = "#e8603c"           # what is measured on the arena
FROM_HULL = "#2a9d4a"       # from the hull
FROM_TURRET = "#9b4dca"     # from the turret
WALL = "#9aa3ad"
FONT = 'font-family="Helvetica, Arial, sans-serif"'
CODE = 'font-family="Menlo, Consolas, monospace"'


def radians(a):
    return a * math.pi / 128


def at(cx, cy, r, a):
    """The point R from (cx, cy) the way A, in 256ths of a turn, faces on the page"""
    return cx + r * math.cos(radians(a)), cy - r * math.sin(radians(a))


def svg(width, height, body):
    markers = "".join(
        f'<marker id="arrow-{name}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{colour}"/></marker>'
        for name, colour in (("ink", INK), ("arena", ARENA), ("hull", FROM_HULL), ("turret", FROM_TURRET)))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}">\n<defs>{markers}</defs>\n'
            f'<rect width="{width}" height="{height}" fill="white"/>\n{body}</svg>\n')


def line(x1, y1, x2, y2, colour=INK, width=1.5, arrow=None, dash=None):
    extra = f' marker-end="url(#arrow-{arrow})"' if arrow else ""
    extra += f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{colour}" '
            f'stroke-width="{width}"{extra}/>\n')


def text(x, y, words, colour=INK, size=14, anchor="middle", code=False, weight="normal"):
    return (f'<text x="{x:.1f}" y="{y:.1f}" fill="{colour}" font-size="{size}" text-anchor="{anchor}" '
            f'font-weight="{weight}" {CODE if code else FONT}>{words}</text>\n')


def arc(cx, cy, r, a1, a2, colour, arrow):
    """From the way A1 round to A2, anticlockwise if A2 > A1, with an arrowhead at A2"""
    x1, y1 = at(cx, cy, r, a1)
    x2, y2 = at(cx, cy, r, a2)
    large = 1 if abs(a2 - a1) > 128 else 0
    sweep = 0 if a2 > a1 else 1         # on the page, y down: 0 is anticlockwise
    return (f'<path d="M{x1:.1f},{y1:.1f} A{r},{r} 0 {large} {sweep} {x2:.1f},{y2:.1f}" fill="none" '
            f'stroke="{colour}" stroke-width="2" marker-end="url(#arrow-{arrow})"/>\n')


def tank(cx, cy, heading, turret, scale=1.0):
    """A tank from above, its hull facing HEADING on the page and its turret TURRET from the hull"""
    s = scale
    hull = (f'<g transform="translate({cx:.1f},{cy:.1f}) rotate({-heading * 360 / 256:.2f})">'
            f'<rect x="{-26 * s}" y="{-18 * s}" width="{52 * s}" height="{36 * s}" rx="{4 * s}" fill="{HULL}" '
            f'stroke="{INK}" stroke-width="1.5"/>'
            f'<rect x="{-26 * s}" y="{-22 * s}" width="{52 * s}" height="{6 * s}" fill="{WALL}"/>'
            f'<rect x="{-26 * s}" y="{16 * s}" width="{52 * s}" height="{6 * s}" fill="{WALL}"/>'
            f'<path d="M{18 * s},{-8 * s} L{26 * s},0 L{18 * s},{8 * s}" fill="none" stroke="{INK}" '
            f'stroke-width="1.5"/>'
            f'<g transform="rotate({-turret * 360 / 256:.2f})">'
            f'<rect x="0" y="{-3 * s}" width="{34 * s}" height="{6 * s}" fill="{TURRET}"/>'
            f'<circle r="{11 * s}" fill="{TURRET}"/></g></g>\n')
    return hull


def arena_xy():
    """The arena's pixels: x across from the left, y down from the top, in cells of 8"""
    scale, left, top = 1.5, 50, 40
    size = 256 * scale
    body = ""
    # The edge's cells are wall
    cell = 8 * scale
    body += f'<rect x="{left}" y="{top}" width="{size}" height="{size}" fill="{WALL}"/>\n'
    body += (f'<rect x="{left + cell}" y="{top + cell}" width="{size - 2 * cell}" height="{size - 2 * cell}" '
             f'fill="white"/>\n')
    for i in range(33):
        p = i * cell
        body += line(left + p, top, left + p, top + size, FAINT, 0.5)
        body += line(left, top + p, left + size, top + p, FAINT, 0.5)
    # Axes
    body += line(left, top - 18, left + size + 10, top - 18, INK, 1.5, "ink")
    body += text(left + size + 22, top - 13, "x", weight="bold")
    body += line(left - 18, top, left - 18, top + size + 10, INK, 1.5, "ink")
    body += text(left - 18, top + size + 28, "y", weight="bold")
    for value in (0, 64, 128, 192, 255):
        p = value * scale
        body += text(left + p, top - 24, str(value), size=11)
        body += text(left - 24, top + p + 4, str(value), size=11, anchor="end")
    # A tank, and where it is
    x, y = 176, 96
    px, py = left + x * scale, top + y * scale
    body += line(px, top, px, py, ARENA, 1.2, dash="4 3")
    body += line(left, py, px, py, ARENA, 1.2, dash="4 3")
    body += tank(px, py, 32, 0, 0.6)
    body += text(px + 10, py + 40, "(self.x, self.y) = (176, 96)", ARENA, 13, "end", code=True)
    body += text(left + 20, top + size - 22, "cells of 8 by 8 pixels, 32 by 32; the edge is wall", INK, 12,
                 "start")
    return svg(left + size + 40, top + size + 40, body)


def headings():
    """The way a hull faces on the arena: 0 east, anticlockwise"""
    cx, cy, r = 210, 190, 120
    body = f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{FAINT}" stroke-width="1.5"/>\n'
    for a in range(0, 256, 16):
        x1, y1 = at(cx, cy, r - (10 if a % 64 == 0 else 5), a)
        x2, y2 = at(cx, cy, r, a)
        body += line(x1, y1, x2, y2, INK, 1.2)
    for a, where in ((0, "east"), (64, "north"), (128, "west"), (192, "south")):
        x, y = at(cx, cy, r + 30, a)
        body += text(x, y + 2, str(a), weight="bold", size=16)
        body += text(x, y + 17, where, size=11)
    for a in (32, 96, 160, 224):
        x, y = at(cx, cy, r + 20, a)
        body += text(x, y + 5, str(a), size=12)
    body += tank(cx, cy, 32, 0, 0.9)
    x, y = at(cx, cy, r - 14, 32)
    body += line(cx, cy, x, y, ARENA, 2.5, "arena")
    body += arc(cx, cy, 70, 0, 32, ARENA, "arena")
    x, y = at(cx, cy, 84, 14)
    body += text(x + 4, y + 4, "heading = 32", ARENA, 13, "start", code=True)
    body += line(cx, cy, cx + r - 14, cy, ARENA, 1, dash="4 3")
    body += text(cx, cy + r + 76, "heading: the way the hull faces, on the arena, 0 to 255", INK, 13)
    body += text(cx, cy + r + 94, "anticlockwise is positive: turn_rate = 8 turns to the left", INK, 13)
    return svg(2 * cx, cy + r + 110, body)


def turret_on_hull():
    """The turret, from the way the hull faces"""
    cx, cy = 200, 170
    heading, turret = 24, 40
    body = tank(cx, cy, heading, turret, 1.4)
    x, y = at(cx, cy, 150, heading)
    body += line(cx, cy, x, y, FROM_HULL, 1.5, dash="5 4")
    body += text(x + 6, y + 4, "the hull's way: turret 0", FROM_HULL, 12, "start")
    x, y = at(cx, cy, 150, heading + turret)
    body += line(cx, cy, x, y, TURRET, 1.5, dash="5 4")
    body += text(x, y - 8, "the gun", TURRET, 12)
    body += arc(cx, cy, 95, heading, heading + turret, FROM_HULL, "hull")
    x, y = at(cx, cy, 112, heading + turret / 2)
    body += text(x + 4, y, "turret = 40", FROM_HULL, 13, "start", code=True)
    body += line(cx, cy, cx + 150, cy, ARENA, 1, dash="2 4")
    body += text(cx + 154, cy + 4, "east", ARENA, 12, "start")
    body += arc(cx, cy, 60, 0, heading, ARENA, "arena")
    body += text(cx + 66, cy - 6, "heading = 24", ARENA, 12, "start", code=True)
    body += text(cx + 30, 320, "turret: from the hull, -128 to 127, positive to the left", INK, 13)
    body += text(cx + 30, 338, "the gun on the arena: heading + turret = 64", INK, 13)
    return svg(2 * cx + 60, 352, body)


def bearing():
    """The radar, on the turret, and a target's bearing from it"""
    cx, cy = 110, 300
    gun = 40                            # the hull facing east, the turret 40 from it
    body = ""
    # The radar's wedge, 16 either side of the gun
    reach = 250
    x1, y1 = at(cx, cy, reach, gun - 16)
    x2, y2 = at(cx, cy, reach, gun + 16)
    body += (f'<path d="M{cx},{cy} L{x1:.1f},{y1:.1f} A{reach},{reach} 0 0 0 {x2:.1f},{y2:.1f} z" '
             f'fill="{FROM_TURRET}" fill-opacity="0.08" stroke="{FROM_TURRET}" stroke-width="1" '
             f'stroke-dasharray="4 3"/>\n')
    body += tank(cx, cy, 0, gun, 1.2)
    x, y = at(cx, cy, reach, gun)
    body += line(cx, cy, x, y, TURRET, 1.5, dash="5 4")
    body += text(x + 6, y + 4, "the gun: bearing 0", TURRET, 12, "start")
    target = gun + 11
    tx, ty = at(cx, cy, 200, target)
    body += tank(tx, ty, 200, 0, 0.6)
    body += line(cx, cy, *at(cx, cy, 178, target), FROM_TURRET, 2, "turret")
    body += arc(cx, cy, 150, gun, target, FROM_TURRET, "turret")
    x, y = at(cx, cy, 165, gun + 5)
    body += text(x - 6, y - 6, "bearing = 11", FROM_TURRET, 13, "end", code=True)
    x, y = at(cx, cy, 120, target)
    body += text(x - 10, y, "distance", FROM_TURRET, 12, "end")
    x, y = at(cx, cy, reach, gun - 16)
    body += text(x + 8, y + 4, "16 to the right", FROM_TURRET, 11, "start")
    x, y = at(cx, cy, reach, gun + 16)
    body += text(x - 8, y + 4, "16 to the left", FROM_TURRET, 11, "end")
    body += text(210, 360, "self.targets: (distance, bearing), nearest first", INK, 13)
    body += text(210, 378, "bearing: from the turret, -16 to 16, positive to the left", INK, 13)
    body += text(210, 396, "the target on the arena: heading + turret + bearing", INK, 13)
    return svg(420, 410, body)


def bump_hit():
    """Where a bump or a hit came from, from the way the hull faces"""
    cx, cy = 210, 190
    heading = 0
    body = ""
    # A wall above, run into with the left front corner
    body += f'<rect x="{cx - 120}" y="{cy - 110}" width="260" height="22" fill="{WALL}"/>\n'
    body += text(cx + 150, cy - 94, "wall", INK, 12, "start")
    body += tank(cx, cy - 58, 20, 0, 1.2)
    # Its own frame: the hull's way, and what came from where
    hx, hy = cx, cy - 58
    x, y = at(hx, hy, 150, 20)
    body += line(hx, hy, x, y, FROM_HULL, 1.5, dash="5 4")
    body += text(x + 6, y + 4, "the hull's way: 0", FROM_HULL, 12, "start")
    x, y = at(hx, hy, 78, 64)
    body += line(hx, hy, x, y, FROM_HULL, 2, "hull")
    body += arc(hx, hy, 50, 20, 64, FROM_HULL, "hull")
    body += text(x - 8, y + 4, "bumped = 44", FROM_HULL, 13, "end", code=True)
    # A bullet coming in from behind on the right
    source = 20 - 100
    sx, sy = at(hx, hy, 150, source)
    ex, ey = at(hx, hy, 34, source)
    body += line(sx, sy, ex, ey, ARENA, 2, "arena", dash="7 4")
    body += f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="4" fill="{ARENA}"/>\n'
    body += text(sx - 8, sy + 18, "a bullet", ARENA, 12, "end")
    body += arc(hx, hy, 100, 20, source, FROM_HULL, "hull")
    x, y = at(hx, hy, 118, -20)
    body += text(x + 6, y + 6, "hit = -100", FROM_HULL, 13, "start", code=True)
    body += text(cx, cy + 160, "bumped, hit: where they came from, from the hull, -128 to 127,", INK, 13)
    body += text(cx, cy + 178, "positive to the left; or None if nothing since the last turn", INK, 13)
    return svg(2 * cx + 50, cy + 194, body)


def main():
    IMAGES_DIRPATH.mkdir(parents=True, exist_ok=True)
    for name, make in (("arena-xy", arena_xy), ("headings", headings), ("turret", turret_on_hull),
                       ("bearing", bearing), ("bump-hit", bump_hit)):
        filepath = IMAGES_DIRPATH / f"{name}.svg"
        filepath.write_text(make())
        print(f"make-diagrams: {filepath.relative_to(GAME_DIRPATH)}")


if __name__ == "__main__":
    main()
