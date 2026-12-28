#!/usr/bin/env python3
"""Make an arena's music: its score compiled, with the player, into a sideways RAM bank's image for the Music 5000.

    uv run python tools/make-music.py NAME [NAME ...]

reads art/music/NAME.m5, the arena's score, with art/music/orchestra.m5, the waves and instruments every arena's
music shares (or art/music/NAME-orchestra.m5, if the arena has its own), and writes arenas/NAME.mus beside the
arena's file: the whole bank, from &8000, which the game writes to a free sideways RAM bank before a round in the
arena, if the host has one, and plays from there through the round. An arena without a .mus is silent but for the
tanks. The notation, the player (host/music/music5000.asm) and its toolchain (tools/m5) are adapted from
Stratagem's, under its MIT licence: see tools/m5/score.py for the notation.

The bank's entries, besides the player's own at &8000 to &801B (tools/m5/bank.py):
    &801C  the vertical sync's: a tick, if a piece is playing (panos-beeb-host's bh_vsync_first calls it)
    &801F  the board cleared, the waves written, the piece started
    &8022  every channel silent, and no more ticks
It needs beebasm.
"""

import argparse
import sys
from pathlib import Path

GAME_DIRPATH = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(GAME_DIRPATH / "tools"))

from m5 import bank, score     # noqa: E402

MUSIC_DIRPATH = GAME_DIRPATH / "art" / "music"
ENTRIES = {"m5_vsync": 0x801C, "m5_begin": 0x801F, "m5_stop": 0x8022}
BANK_SIZE = 0x4000


def make(name):
    orchestra_filepath = MUSIC_DIRPATH / f"{name}-orchestra.m5"
    if not orchestra_filepath.exists():
        orchestra_filepath = MUSIC_DIRPATH / "orchestra.m5"
    compiled = score.compile_piece(name, orchestra_filepath)
    binary = bank.build(GAME_DIRPATH / "build" / "music" / name, [compiled])
    data = binary.data
    for label, address in ENTRIES.items():           # each entry a JMP to its routine
        at = address - 0x8000
        assert data[at] == 0x4C and data[at + 1] | data[at + 2] << 8 == binary.symbols[label], label
    assert len(data) <= BANK_SIZE
    out_filepath = GAME_DIRPATH / "arenas" / f"{name}.mus"
    out_filepath.write_bytes(data)
    print(f"make-music: {out_filepath}, {len(data)} bytes, {len(compiled.voice_names)} voices")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("names", nargs="+", metavar="NAME", help="an arena's name, as arenas/NAME.arn")
    arguments = parser.parse_args()
    for name in arguments.names:
        try:
            make(name)
        except score.ScoreError as e:
            sys.exit(f"make-music: {name}: {e}")


if __name__ == "__main__":
    main()
