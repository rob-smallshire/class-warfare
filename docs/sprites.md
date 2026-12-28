# Sprites

The game's sprites are drawn by the BBC Micro itself, a B+, so that the 32016 only says, a few times a second, where
each should be next. Three layers:

| | Runs on | |
|---|---|---|
| `host/sprites.asm` | the B+'s 6502, in its private RAM at &8000-&AFFF | draws 12 by 12 pixel sprites, and bullets of 2 by 2, on the shadow MODE 1 screen, with the screen saved under each; at each vertical sync, through [panos-beeb-host](https://github.com/rob-smallshire/panos-beeb-host)'s `bh_vsync_start`, moves each towards the place it was last given, so that the display runs at 25 frames a second however seldom the 32016 sends |
| `include/beebsprites.h`, `src/beebsprites.c` | the 32016 | the C library: puts the 6502 code in the host and sends it pictures, moves and shots, through panos-beeb-host |
| `cmodules/sprites` | the 32016 | the `sprites` module for MicroPython, on the C library |

The engine, `cmodules/cwengine`, calls the C library itself each tick, which is quicker than going through Python;
`classwar.py` uses the `sprites` module to set things up.

The 6502 code is carried as C, in `src/sprites_code.c`, made by panos-beeb-host's assembler tool after any change
to `host/sprites.asm`:

    uv run --project ~/Code/panos-beeb-host python ~/Code/panos-beeb-host/tools/assemble-host.py --project .

and the tests, `tests/sprites.c` and `tests/glide.c`, run in emulation with its runner:

    uv run --project ~/Code/panos-beeb-host python ~/Code/panos-beeb-host/tools/panos-run.py --project . \
        tests/sprites.c tests/glide.c

## The sprites module

It works only on a B+, in the shadow MODE 1 (`beeb.mode(129)`), and is built into MicroPython only for Panos.

| Function | Does |
|---|---|
| `sprites.open()` | puts the drawing code in the host |
| `sprites.picture(n, rows)` | picture `n`, 0 to 15, from 12 strings of 12 characters: `.` clear, `p` the sprite's ink, `o` its contrast |
| `sprites.turn(rows)` | the picture turned a quarter anticlockwise |
| `sprites.colours(sprite, ink, contrast)` | a sprite's two colours |
| `sprites.start()`, `sprites.stop()` | the host moving and drawing them at each vertical sync, and not |
| `sprites.rate(fields)` | a frame every 1, 2 (the default) or 3 fields |
| `sprites.target(moves, tick=False)` | each move `(sprite, x, y, picture[, fields[, flags]])`: be there in that many fields, or in the number the host predicts from the gaps between ticks; flags `HIDDEN`, `JUMP`, `VANISH` |
| `sprites.bullets(moves)` | the same for bullets, 0 to 23, with the colour as the picture |
| `sprites.fire(shots)` | each shot `(bullet, x, y, colour, dx, dy)`, in sixteenths of a pixel a field: it flies on by itself |
| `sprites.area(left, top, right, bottom)` | where bullets may fly before they vanish |
| `sprites.status()` | `(fields, skipped, late, predicted, last_interval, frame_time, longest, deferred, clock)` |
| `sprites.screen()`, `sprites.forget()` | after the screen moves, or is cleared |

At 25 frames a second the host has time for about 8 moving sprites and 24 fired bullets. `examples/sprites_demo.py`
has eight robots circling and firing.
