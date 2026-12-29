# Arenas

An arena is where a round is fought: its walls, where the robots start, its colours, its picture, and its
music.

An arena is a text file in `arenas`, which can be edited in the Panos editor: notes; `name` and the words shown under
the scores; `palette` and its four colours (VDU 19's 0 to 7, the floor's first: the tanks take the other three); and
32 rows of 32 cells, each 8 pixels square, `#` a wall, `~` a barrier, `.` open, and `1` to `6` where the robots start. A round uses
the first starts, as many as it has robots, and gives them out at random. Some arenas are fair, their starts in pairs
a half turn apart (`1` and `2`, `3` and `4`, `5` and `6`); the newer four are not, their first starts the privileged
ones, inside the walls or already processed, and the luck of the draw decides who is born there. The cells round the
edge are walls.

Every arena but the Lunar Plain has some. A barrier is water, a ditch, wire, railings, a conveyor or a track pit: a
tank can't drive across it, so `ahead`, `wall()` and `bumped` count it as they count a wall, but shells fly over it
and the radar sees across it. Robots find each other sooner, and the Ministry has less to do.

[The gallery](gallery.md) shows them all. The standard eight: Eastern Bloc, Walled Garden, The Works, Lunar Plain;
The Gauntlet, a queue snaking down to the processing hall; The Citadel, the Ministry's headquarters by night, walls
within walls; Panopticon, a watchtower over a yard and the wings off it; and Members Only, a golf club, the members
in their grounds and everyone else on the course. The six extras: Checkpoint, a divided city;
Havana, the town round its bay; The DMZ, fought across the line; Archipelago, islands joined by bridges; The
Collective, fields cut by ditches; and The Metro, a palace underground.

Its picture, NAME.art beside it, is what the screen shows: any picture at all, painted or drawn, as long as its
walls are about where the cells are. A tank stops at a wall cell, wherever the picture puts its edge, so a tree's
crown can spill over or fall short of its cells. Without a picture the walls are drawn as outlines. The host puts the
picture into the screen before the round, and the tanks are drawn over it and keep it.

    uv run --with pillow python tools/make-arena.py draw arenas/garden.arn garden     paint art/arenas/garden.png
    uv run --with pillow python tools/make-arena.py convert arenas/garden.arn \
        --preview build/garden-check.png                                            make arenas/garden.art from it

`draw` paints a picture from the walls in a theme (bloc, garden, moon, works, gauntlet, citadel, panopticon or
members, and the extras' checkpoint, havana, dmz, archipelago for islands.arn, collective or metro). `convert` turns
any picture, at any size, drawn square as the screen shows it, into the arena's colours; its preview outlines the
wall cells and marks the starts. A 256 by 256 picture is about 9 KB, coded by runs; it takes the game a few seconds to put on the screen, at 6 MHz.

An arena may have music too, NAME.mus beside it, for a Music 5000. It plays through the round if the host has a
sideways RAM bank free (a B+ 128K, say, or a Master 128 or an Integra-B, which keep another for the drawing); without
one, or without the board, the arena is as it was. Every arena has its own, each original and played on the board's
16 channels at most, to the arena's theme:

| Arena | Its music |
|---|---|
| Eastern Bloc | a May Day parade march in D minor: trumpets and horns, the tuba, the snare, a choir and a piccolo |
| Walled Garden | a light orchestra's swing: piano, glockenspiel, strings, brass and a whistler, quite unsuited to combat |
| The Works | the machines: a pumping bass, anvil, press and steam, a cold riff, a conveyor belt and the factory whistle |
| Lunar Plain | the space age as 1960s films heard it: a theremin over vibraphone, a satellite beeping, the static |
| The Gauntlet | the queue's muzak: a bland bossa nova, the clock ticking, the chime, a semitone higher each time round |
| The Citadel | the Ministry by night, 12/8: an organ's drone, an ostinato, a heartbeat, the bell, horns and timpani |
| Panopticon | the watchtower, in 5/4: a searchlight sliding, a ticking pulse, a cold motif and the alarm |
| Members Only | the golf club's minuet, for string quartet and harpsichord, a ball struck at the end of each part |
| Checkpoint | a stakeout, Cold War jazz in D minor: a muted trumpet, a walking bass, vibes, a ride and brushes |
| Havana | a son in 3-2 clave: the piano's montuno, the bass's tumbao, a trumpet; then the mambo and the cowbell |
| The DMZ | two bugles, one each side of the line, calling and answering over strings and drums that won't agree |
| Archipelago | a lament in E minor on a balalaika in tremolo, a men's choir humming; the wind, a camp's bell |
| The Collective | a harvest polka in G for accordions, the tuba's oom and a snare; the trio in C |
| The Metro | a grand waltz in D: violins in octaves, the pah-pah, a harp; the trio in G, the horns singing |

Q turns the music off and on with the rest of the sound. Each score uses art/music/NAME-orchestra.m5 for its
instruments, or art/music/orchestra.m5 if it has none:

    uv run python tools/make-music.py garden          art/music/garden.m5, with art/music/orchestra.m5, as arenas/garden.mus

The score's notation is in `tools/m5/score.py`. The music needs beebasm, as the tanks' host code does.
