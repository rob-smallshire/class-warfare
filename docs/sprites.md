# Sprites

The game's tanks are drawn by the BBC Micro itself, a B+, a Master 128 or a Model B with the Integra-B, so that the
32016 only says, a few times a second, where each should be next and which way its hull and turret should face.
Four parts:

| | Runs on | |
|---|---|---|
| `tools/tank-shapes.py` | the build machine | the tanks' designs, as polygons and circles, painted at 17 angles a quarter turn for the hull and the turret apart, and the tables that spread them into MODE 1's bytes: written as `src/tank_shapes.c` |
| `host/sprites.asm` | the host's 6502: on the B+ in its private RAM at &8000-&AFFF, on the Master and the Integra-B in a sideways RAM bank | draws up to six tanks of 16 by 16 pixels, and bullets of 2 by 2, on the shadow MODE 1 screen, with the screen saved under each; at each vertical sync, through [panos-beeb-host](https://github.com/rob-smallshire/panos-beeb-host)'s `bh_vsync_start`, moves each towards the place it was last given, turning hull and turret the short way round, so that the display runs at 25 frames a second however seldom the 32016 sends |
| `include/beebsprites.h`, `src/beebsprites.c` | the 32016 | the C library: puts the 6502 code and the shapes in the host and sends it tanks, moves and shots, through panos-beeb-host |
| `cmodules/sprites` | the 32016 | the `sprites` module for MicroPython, on the C library |

The host draws the scores too: each tank's health bar, an x once it is out, and the time left, as MMmSSs, which it
counts down itself, a second each 50 fields, from the time `bs_clock` gives. The 32016 sends the health only when it
changes, through `bs_scores`, and draws the title, names and icons once, with VDU codes; nothing goes through the
MOS's VDU drivers while the battle runs. The engine counts the same fields, so the battle ends as the clock reaches
0m00s.

The engine, `cmodules/cwengine`, calls the C library itself each tick, which is quicker than going through Python;
the game's Python (`cwscreen.py`, mostly) uses the `sprites` module to set things up.

## How a tank is drawn

A design is a hull and a turret, each a few polygons and circles in ink, the turret's ringed in a contrast colour
(black in the game) so that it stands out from the hull. `tools/tank-shapes.py` paints each at 17 angles, 0 to 16
64ths of a turn, one bit a pixel; the host gets the other 47 by flipping those across and down. The pictures and
tables, about 5.6 KB, go in the host's memory at &3000, free while the shadow screen is shown. How the code
reaches them, and the screen, which the 6502 also sees at &3000-&7FFF, depends on the machine:

| | The code | The screen | The shapes |
|---|---|---|---|
| B+ | in the private RAM | code at &A000-&AFFF sees it | code below &A000 sees them |
| Master 128 | in a sideways RAM bank | while ACCCON's X bit is set | while it is clear |
| Integra-B | in a sideways RAM bank | while ROMSEL's MEMSEL bit is set | while it is clear |

On the B+ the hardware decides by the address of the code, so nothing needs switching: everything that touches the
screen is at &A000. On the others `init`, told the machine, puts in the routines that switch: each call turns the
screen on for itself, and off while the tanks are rendered from their shapes, and each puts back what it found, so
that a call the vertical sync interrupts is left as it was. The Integra-B shows main memory as the screen and gives
programs the shadow memory in its place, the other way round from the others; IBOS's private RAM is its own, so
the game doesn't use it. The Master's MOS keeps its font in its Terminal ROM, not at &C000, so the C library copies
it into the code's bank for the scores and the clock. `bs_model` (`sprites.model()`) says which machine it is:
IBOS's ROM makes it an Integra-B, MOS 3 a Master, and private RAM a B+.

When a tank's angles, or its x modulo 4, change, the host composes its turret over its hull into a 16-line buffer and
spreads that, through tables, into the tank's tile: a mask and a colour select for each of 5 byte columns of MODE 1.
That happens before the field's drawing starts, so the part that races the beam is only putting back the screen
under each moved tank and drawing it again from its tile: screen = screen EOR ((screen EOR colour) AND mask), where
colour = contrast EOR ((contrast EOR ink) AND select). Bytes a tank doesn't touch are skipped.

`tests/tanks_sim.py` runs the host code in a 6502 simulator, with the two memories as each machine reaches them,
and checks on each every tank it draws against the Python painting, that hiding them all puts the screen back
exactly, and that every call leaves the screen switched as it found it:

    uv run --with py65 python tests/tanks_sim.py

## Building

After a change to the designs, make `src/tank_shapes.c` again (`--preview tanks.png` draws every angle of each):

    python3 tools/tank-shapes.py

The 6502 code is carried as C, in `src/sprites_code.c`, made by panos-beeb-host's assembler tool after any change
to `host/sprites.asm`:

    uv run --project ~/Code/panos-beeb-host python ~/Code/panos-beeb-host/tools/assemble-host.py --project .

and the test, `tests/glide.c`, runs in emulation with its runner:

    uv run --project ~/Code/panos-beeb-host python ~/Code/panos-beeb-host/tools/panos-run.py --project . \
        tests/glide.c

## The sprites module

It works on a B+, a Master 128 or a Model B with the Integra-B, in the shadow MODE 1 (`beeb.mode(129)`), and is built
into MicroPython only for Panos. Angles are 64ths of a turn, anticlockwise from east (0) through north (16).

| Function | Does |
|---|---|
| `sprites.open()` | puts the drawing code and the shapes in the host |
| `sprites.model()` | the host: `"B+"`, `"Master 128"` or `"Integra-B"` |
| `sprites.tank(n, design, ink, contrast)` | tank `n`, 0 to 5: its design, 0 or 1, and its colours, 0 to 3 |
| `sprites.start()`, `sprites.stop()` | the host moving and drawing them at each vertical sync, and not |
| `sprites.rate(fields)` | a frame every 1, 2 (the default) or 3 fields |
| `sprites.target(moves, tick=False)` | each move `(tank, x, y, hull, turret[, fields[, flags]])`, x and y the top left of its 16-pixel window: be there in that many fields, or in the number the host predicts from the gaps between ticks; flags `HIDDEN`, `JUMP`, `VANISH` |
| `sprites.bullets(moves)` | for bullets, 0 to 23: each move `(bullet, x, y, colour[, fields[, flags]])` |
| `sprites.fire(shots)` | each shot `(bullet, x, y, colour, dx, dy)`, in sixteenths of a pixel a field: it flies on by itself |
| `sprites.area(left, top, right, bottom)` | where bullets may fly before they vanish |
| `sprites.status()` | `(fields, skipped, late, predicted, last_interval, frame_time, longest, deferred, clock)` |
| `sprites.screen()`, `sprites.forget()` | after the screen moves, or is cleared |

At 25 frames a second the host has time for six tanks moving and turning, and 44 bullets. The game uses 24 for
its shells, which it sends a target each tick, as it does the tanks, so that a shell is drawn where it was a tick
before, as the tanks are, and vanishes where it hit; 8 for the sparks of a hit, which fly out from where the
shell hit and vanish; and 12 for the dots of the Ministry of Engagement's crosshairs, which a tank's destruction
borrows, while the Ministry has no operation to show, to throw 20 sparks, further. (An entry carries a bullet's
number in 5 bits, so a flag in a targets call's first byte says that its bullets are numbered from 32.)

`sprites.text(column, row, colour, words)` draws up to 8 characters in the panel, as the host draws the scores, and
`sprites.sound` passes the host the sounds it makes itself, the siren among them (`include/beebsprites.h`).

`examples/sprites_demo.py` has six tanks circling and firing.
