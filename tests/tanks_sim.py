#!/usr/bin/env python3
"""Check host/sprites.asm in a 6502 simulator: tanks drawn exactly as tools/tank-shapes.py paints them, moving and
turning, with bullets, and the screen put back exactly when they are hidden. Counts the host's cycles too.

    uv run --with py65 python tests/tanks_sim.py

The simulated host has the B+'s two memories at &3000-&7FFF: code at &A000-&AFFF reads and writes the shadow screen,
other code main memory, where the shapes are. Timer 2 of the User VIA counts down at 1 MHz, a CPU cycle being half a
microsecond, and field is called every 40,000 cycles, as by vertical sync.
"""

import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path

from py65.devices.mpu6502 import MPU

ROOT_DIRPATH = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("tank_shapes", ROOT_DIRPATH / "tools" / "tank-shapes.py")
shapes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shapes)

BASE = 0x8000
CALL_INIT, CALL_TANK, CALL_FORGET, CALL_CHECKSUM, CALL_TARGETS, CALL_FIELD = (BASE + 3 * i for i in range(6))
CALL_RATE, CALL_FIRE, CALL_AREA, CALL_SCORES, CALL_CLOCK = BASE + 21, BASE + 24, BASE + 27, BASE + 30, BASE + 33
CALL_PICTURE = BASE + 36
CALL_SOUND = BASE + 39
CALL_TEXT = BASE + 42
BLOCK = 0x0600
STUB = 0x0700
FIELD_CYCLES = 40000
COLOUR_BYTES = (0x00, 0x0F, 0xF0, 0xFF)
DESIGNS = list(shapes.DESIGNS.values())


class Memory:
    """The host's memory: shadow RAM at &3000-&7FFF for code at &A000-&AFFF, and the User VIA's timer 2"""

    def __init__(self):
        self.main = bytearray(0x10000)
        self.shadow = bytearray(0x5000)
        self.chip = []                  # the bytes written to the sound chip: the slow bus's, as its enable goes low
        self.mpu = None
        self.timer_start = 0

    def is_shadow(self, address):
        return 0x3000 <= address < 0x8000 and 0xA000 <= self.mpu.pc < 0xB000

    def timer(self):
        return (0xFFFF - (self.mpu.processorCycles - self.timer_start) // 2) & 0xFFFF

    def __getitem__(self, address):
        if isinstance(address, slice):
            return [self[a] for a in range(*address.indices(0x10000))]
        if address == 0xFE68:
            return self.timer() & 0xFF
        if address == 0xFE69:
            return self.timer() >> 8
        if self.is_shadow(address):
            return self.shadow[address - 0x3000]
        return self.main[address]

    def __setitem__(self, address, value):
        if isinstance(address, slice):
            for a, v in zip(range(*address.indices(0x10000)), value):
                self[a] = v
            return
        if address == 0xFE69:
            self.timer_start = self.mpu.processorCycles
        if address == 0xFE40 and value == 0:
            self.chip.append(self.main[0xFE4F])
        if self.is_shadow(address):
            self.shadow[address - 0x3000] = value
        else:
            self.main[address] = value


def assemble():
    """The code, and its labels' addresses from the listing"""
    with tempfile.TemporaryDirectory() as work_dirname:
        result = subprocess.run(["beebasm", "-v", "-i", str(ROOT_DIRPATH / "host" / "sprites.asm")],
                                cwd=work_dirname, check=True, capture_output=True, text=True)
        labels = {}
        listing = result.stdout.split("\n")
        for i, text in enumerate(listing):
            if text.startswith(".") and i + 1 < len(listing):
                words = listing[i + 1].split()
                if words and len(words[0]) == 4 and all(ch in "0123456789ABCDEF" for ch in words[0]):
                    labels[text[1:].split()[0]] = int(words[0], 16)
        return (Path(work_dirname) / "sprites.bin").read_bytes(), labels


class Host:
    def __init__(self):
        self.memory = Memory()
        self.mpu = MPU(memory=self.memory)
        self.memory.mpu = self.mpu
        code, self.labels = assemble()
        self.memory.main[BASE:BASE + len(code)] = code
        data = shapes.build()
        self.memory.main[shapes.SHAPES_BASE:shapes.SHAPES_BASE + len(data)] = data
        for y in range(256):
            address = 0x3000 + (y >> 3) * 640 + (y & 7)
            self.memory.main[0x9E00 + y] = address & 0xFF
            self.memory.main[0x9F00 + y] = address >> 8
        self.memory.main[0x70] = BLOCK & 0xFF
        self.memory.main[0x71] = BLOCK >> 8
        self.memory.main[0xFFF1] = 0x60         # OSWORD and OSBYTE: RTS, each call recorded in os_calls
        self.memory.main[0xFFF4] = 0x60
        self.os_calls = []
        self.next_field = 0

    def call(self, address, parameters=()):
        for i, value in enumerate(parameters):
            self.memory.main[BLOCK + 5 + i] = value
        self.memory.main[STUB:STUB + 3] = bytes([0x20, address & 0xFF, address >> 8])
        self.mpu.pc = STUB
        self.mpu.sp = 0xFF
        start = self.mpu.processorCycles
        while self.mpu.pc != STUB + 3:
            if self.mpu.pc in (0xFFF1, 0xFFF4):
                block = self.mpu.x | self.mpu.y << 8
                self.os_calls.append(("OSWORD" if self.mpu.pc == 0xFFF1 else "OSBYTE", self.mpu.a,
                                      bytes(self.memory.main[block:block + 14]) if self.mpu.pc == 0xFFF1 else None))
            self.mpu.step()
        return self.mpu.processorCycles - start

    def field(self):
        """A vertical sync: field, at the next field's time"""
        if self.mpu.processorCycles < self.next_field:
            self.mpu.processorCycles = self.next_field
        self.next_field = self.mpu.processorCycles + FIELD_CYCLES
        return self.call(CALL_FIELD)

    def byte(self, label):
        return self.memory.main[self.labels[label]]

    def targets(self, entries, tick=False, bullets=False, bank=False):
        block = [len(entries) | (0x80 if tick else 0) | (0x40 if bullets else 0) | (0x20 if bank else 0)]
        for sprite, x, y, hull, turret, fields, flags in entries:
            block += [sprite | (0x80 if x & 0x100 else 0) | flags, x & 0xFF, y, hull, turret, fields]
        self.call(CALL_TARGETS, block)


def expected_screen(background, tanks):
    """The shadow screen with TANKS, each (x, y, design, hull, turret, ink, contrast), drawn over BACKGROUND"""
    screen = bytearray(background)
    for x, y, design, hull, turret, ink, contrast in tanks:
        grid = shapes.render(shapes.full_angle(DESIGNS[design]["turret"], turret),
                             shapes.render(shapes.full_angle(DESIGNS[design]["hull"], hull)))
        for gy in range(16):
            for gx in range(16):
                tone = grid[gy][gx]
                if tone is None:
                    continue
                colour = ink if tone == "ink" else contrast
                px, py = x + gx, y + gy
                at = (py >> 3) * 640 + (py & 7) + (px >> 2) * 8
                k = px & 3
                bits = 0x88 >> k
                value = ((colour & 1) << (3 - k)) | ((colour >> 1) << (7 - k))
                screen[at] = (screen[at] & ~bits) | value
    return screen


def main():
    host = Host()
    failures = 0

    def check(good, what):
        nonlocal failures
        print(("ok   " if good else "FAIL ") + what)
        failures += not good

    # A background of stripes of the four colours, with a pattern
    background = bytearray((i * 37 + (i >> 9)) & 0xFF if (i // 640) % 4 == 0 else COLOUR_BYTES[(i // 2560) % 4]
                           for i in range(0x5000))
    host.memory.shadow[:] = background
    host.call(CALL_INIT)
    tanks = {}
    for t in range(6):
        ink, contrast = 1 + t % 3, 0
        host.call(CALL_TANK, [t, t // 3, COLOUR_BYTES[ink], COLOUR_BYTES[contrast]])
        tanks[t] = [30 + t * 40, 60 + (t % 2) * 100, t // 3, (t * 11) % 64, (t * 23 + 5) % 64, ink, contrast]

    def send(tick, fields=0, flags=0):
        host.targets([(t, s[0], s[1], s[3], s[4], fields, flags) for t, s in tanks.items()], tick=tick)

    def screen_as_expected(what):
        expected = expected_screen(background, [tuple(s) for s in tanks.values()])
        got = bytes(host.memory.shadow)
        wrong = sum(a != b for a, b in zip(got, expected))
        check(wrong == 0, f"{what}: the screen is as drawn by tools/tank-shapes.py ({wrong} bytes differ)")

    send(True, 1, 0x20)
    for _ in range(4):
        host.field()
    screen_as_expected("six tanks put down")

    # Moving and turning, a tick every 5 fields, each target 5 fields away; turning both ways, through 0
    frame_cycles = []
    for tick in range(40):
        for t, s in tanks.items():
            s[0] += -1 if t % 2 else 1
            s[1] += 1 if t < 3 else -1
            s[3] = (s[3] + (3 if t % 2 else -5)) % 64
            s[4] = (s[4] + (7 if t % 3 else -2)) % 64
        send(True, 5)
        for _ in range(5):
            frame_cycles.append(host.field())
    for _ in range(4):
        host.field()
    screen_as_expected("after 40 ticks of moving and turning")
    busy = [c for c in frame_cycles if c > 2000]
    print(f"     frames with redraws: {len(busy)}, cycles mean {sum(busy) // len(busy)}, most {max(busy)}; "
          f"redraws deferred {host.byte('deferred')}")

    # Bullets fired across the tanks, then everything hidden: the screen as it was
    shots = []
    for b in range(12):
        x, y = 20 + b * 20, 10 + b * 15
        dx, dy = 24 if b % 2 else -24, 8
        shots += [b | (0x80 if x & 0x100 else 0), x & 0xFF, y, 1 + b % 3, dx & 0xFF, (dx >> 8) & 0xFF, dy & 0xFF,
                  (dy >> 8) & 0xFF]
    host.call(CALL_FIRE, [12] + shots)
    host.field()                    # a frame every two fields
    host.field()
    main_memory, labels = host.memory.main, host.labels

    def word(low, high, b):
        return main_memory[labels[low] + 6 + b] | main_memory[labels[high] + 6 + b] << 8

    far = 0
    for b in range(12):
        x, y = 20 + b * 20, 10 + b * 15
        far = max(far, abs(word("x16_lo", "x16_hi", b) - x * 16), abs(word("y16_lo", "y16_hi", b) - y * 16))
    check(far <= 6 * 24, f"bullets fired: each where it was fired from, flying on ({far} sixteenths away at most)")
    drawn = sum(main_memory[labels["b_drawn"] + b] != 0 for b in range(12))
    check(drawn == 12, f"bullets fired: all drawn ({drawn} of 12)")
    for tick in range(10):
        for t, s in tanks.items():
            s[3] = (s[3] + 1) % 64
        send(True, 5)
        for _ in range(5):
            host.field()
    host.targets([(b, 0, 0, 0, 0, 0, 0x40) for b in range(12)], bullets=True)
    send(True, 1, 0x40)
    for _ in range(4):
        host.field()
    got = bytes(host.memory.shadow)
    wrong = sum(a != b for a, b in zip(got, background))
    check(wrong == 0, f"everything hidden: the screen as it was ({wrong} bytes differ)")

    # The scores: health bars, an x for a tank that is out, and the clock, MMmSSs, counted down by the fields, 50 a
    # second, and drawn at each tick, in a made-up font in place of the MOS's at &C000
    font = bytes((c * 37 + r * 11) & 0xFF for c in range(96) for r in range(8))
    host.memory.main[0xC000:0xC000 + len(font)] = font

    def line_address(y):
        return 0x3000 + (y >> 3) * 640 + (y & 7)

    def hud_expected(screen, health, seconds):
        for t, h in enumerate(health):
            ink = COLOUR_BYTES[1 + t % 3]
            pixels = (h * 48 + 99) // 100
            for y in range((5 + 4 * t) * 8 + 1, (5 + 4 * t) * 8 + 6):
                for b in range(12):
                    k = max(0, min(4, pixels - 4 * b))
                    screen[line_address(y) + 34 * 16 + 8 * b - 0x3000] = (0, 0x88, 0xCC, 0xEE, 0xFF)[k] & ink
            if h == 0:
                put_char(screen, 39, 4 + 4 * t, ord("x"), ink)
        for i, ch in enumerate("%2dm%02ds" % divmod(seconds, 60)):
            put_char(screen, 33 + i, 30, ord(ch), 0xFF)

    def put_char(screen, column, row, code, colour):
        for r in range(8):
            g = font[(code - 32) * 8 + r]
            address = line_address(row * 8 + r) + 16 * column - 0x3000
            screen[address] = ((g & 0xF0) | (g >> 4)) & colour
            screen[address + 8] = (((g & 0x0F) << 4) | (g & 0x0F)) & colour

    def hud_as_expected(health, tick, what):
        expected = bytearray(host.memory.shadow)
        hud_expected(expected, health, tick)
        wrong = sum(a != b for a, b in zip(host.memory.shadow, expected))
        check(wrong == 0, f"{what}: the scores as drawn by the model ({wrong} bytes differ)")

    def clock(seconds):
        return host.call(CALL_CLOCK, [int("%d" % (seconds // 60), 16), int("%d" % (seconds % 60), 16)])

    def fields(n):
        for i in range(n):
            host.field()

    health = [100, 73, 50, 1, 0, 100]
    host.call(CALL_SCORES, [6] + health)
    clock(3 * 60)
    hud_as_expected(health, 180, "scores and a clock")
    fields(49)
    send(True, 1, 0x40)
    hud_as_expected(health, 180, "49 fields on: the clock as it was")
    fields(1)
    send(True, 1, 0x40)
    hud_as_expected(health, 179, "50 fields on: a second less")
    fields(50 * 59)
    hud_as_expected(health, 179, "a minute on, with no tick: the clock as drawn")
    send(True, 1, 0x40)
    hud_as_expected(health, 120, "then a tick: the clock drawn as it is, past the minute")
    health[1] = 0
    cycles = host.call(CALL_SCORES, [6] + health)
    hud_as_expected(health, 120, "a tank out")
    print(f"     scores with a bar and an x to draw: {cycles} cycles")

    # Text in the panel: in its colour, from its column, and nothing past column 39
    for column, row, colour, words in ((32, 27, 3, "MINISTRY"), (33, 28, 1, "Sniper"), (36, 29, 2, "BOMBING!")):
        before = bytearray(host.memory.shadow)
        cycles = host.call(CALL_TEXT, [column, row, colour, len(words)] + [ord(ch) for ch in words])
        expected = bytearray(before)
        for i, ch in enumerate(words[:40 - column]):
            put_char(expected, column + i, row, ord(ch), COLOUR_BYTES[colour])
        wrong = sum(a != b for a, b in zip(host.memory.shadow, expected))
        check(wrong == 0, f"text {words!r} at column {column}, row {row}, colour {colour}: as the model draws it "
              f"({wrong} bytes differ; {cycles} cycles)")
    clock(99 * 60 + 59)
    hud_as_expected(health, 99 * 60 + 59, "99m59s")
    clock(2)
    fields(50 * 5)
    send(True, 1, 0x40)
    hud_as_expected(health, 0, "the clock run out: 0m00s")
    host.call(CALL_CLOCK, [0xFF, 0xFF])
    clock_running = host.memory.main[host.labels["hud_on"]]
    check(clock_running == 0, "the clock stopped")

    # An arena's picture: operations packed into calls as src/beebsprites.c's bs_picture packs them, a row of 512
    # bytes at a time, into the shadow screen; the main memory under it untouched
    import random
    chooser = random.Random(5)
    picture = bytearray()
    while len(picture) < 32 * 512:
        if chooser.random() < 0.5:
            picture += bytes([chooser.randrange(4) * 0x55]) * chooser.randrange(1, 300)
        else:
            picture += bytes(chooser.randrange(256) for _ in range(chooser.randrange(1, 200)))
    picture = picture[:32 * 512]
    operations = bytearray()
    i = 0
    while i < len(picture):
        run = 1
        while i + run < len(picture) and picture[i + run] == picture[i] and run < 127:
            run += 1
        if run >= 3:
            operations += bytes([0x80 | run, picture[i]])
            i += run
        else:
            start = i
            while i < len(picture) and i - start < 127 and not (
                    i + 2 < len(picture) and picture[i] == picture[i + 1] == picture[i + 2]):
                i += 1
            operations += bytes([i - start]) + picture[start:i]

    def put_picture(operations):
        calls = []
        block = []
        def flush():
            if block:
                calls.append(block + [0])
            block.clear()
        def room(n):
            if len(block) + n + 1 > 123:
                flush()
        def at(offset):
            address = 0x3000 + (offset // 512) * 640 + offset % 512
            room(3)
            block.extend([0x80, address & 0xFF, address >> 8])
        offset, i = 0, 0
        at(0)
        while i < len(operations):
            code = operations[i]; i += 1
            n, fill = code & 0x7F, code > 0x80
            while n:
                k = min(n, 512 - offset % 512)
                if fill:
                    room(2)
                    block.extend([0x80 | k, operations[i]])
                else:
                    room(2)
                    k = min(k, 123 - 2 - len(block))
                    block.append(k)
                    block.extend(operations[i:i + k])
                    i += k
                n -= k
                offset += k
                if offset % 512 == 0 and offset < 32 * 512:
                    at(offset)
            if fill:
                i += 1
        flush()
        for call in calls:
            host.call(CALL_PICTURE, call)
        return len(calls)

    # Sounds: the effects' scripts on the noise channel, a step a field or more; a weightier one not cut short; all
    # sound off and on; and the engines of moving tanks on the tone channels
    chip = host.memory.chip

    def noise(writes):
        return [byte for byte in writes if byte & 0xE0 == 0xE0]

    def script(label):
        start = host.labels[label]
        out = []
        while host.memory.main[start] != 0xFF:
            out.append(host.memory.main[start])
            start += 1
        return out

    def expected_noise(steps):
        out, control = [], None
        for step in steps:
            if step >> 4 != control:
                control = step >> 4
                out.append(0xE0 | control)
            out.append(0xF0 | step & 15)
        return out + [0xFF]

    chip.clear()
    host.call(CALL_INIT)
    check({0xFF, 0x9F, 0xBF, 0xDF} <= set(chip), "init silences the chip")
    for sound, label, speed in ((0, "fx_shot", 1), (1, "fx_hit", 2), (2, "fx_boom", 3)):
        chip.clear()
        host.call(CALL_SOUND, [sound])
        fields(len(script(label)) * speed + 2)
        check(noise(chip) == expected_noise(script(label)), f"sound {sound}: its script, a step each {speed} fields: {[hex(b) for b in noise(chip)]} {[hex(b) for b in expected_noise(script(label))]}")
    chip.clear()
    host.call(CALL_SOUND, [2])
    fields(6)
    host.call(CALL_SOUND, [0])
    fields(len(script("fx_boom")) * 3)
    check(noise(chip) == expected_noise(script("fx_boom")), "a shot doesn't cut an explosion short")
    chip.clear()
    host.call(CALL_SOUND, [4])
    host.call(CALL_SOUND, [0])
    fields(10)
    check(chip and set(chip) <= {0xFF, 0x9F, 0xBF, 0xDF}, "sound off: silent, and a shot plays nothing")
    host.call(CALL_SOUND, [5])
    chip.clear()
    host.call(CALL_SOUND, [0])
    fields(10)
    check(noise(chip) == expected_noise(script("fx_shot")), "and on again, it plays")

    # The wreck: white noise clocked by channel 2 (&E7), loud at first, channel 2 silent and its period growing to
    # the longest, the noise fading, and the end silent; a shot meanwhile cuts nothing short
    chip.clear()
    host.call(CALL_SOUND, [8])
    fields(10)
    host.call(CALL_SOUND, [0])
    fields(130)
    writes = list(chip)
    check(0xE7 in writes and 0xDF in writes and writes.index(0xDF) < writes.index(0xE7),
          f"the wreck: channel 2 silenced, white noise at its rate: {[hex(b) for b in writes[:8]]}")
    check(noise(writes)[:1] == [0xE7], f"and a shot meanwhile doesn't cut it short: {[hex(b) for b in noise(writes)[:4]]}")
    periods, low = [], None
    for byte in writes:
        if byte & 0xF0 == 0xC0:
            low = byte & 15
        elif low is not None and not byte & 0x80:
            periods.append(low | byte << 4)
            low = None
    check(len(periods) > 100 and periods == sorted(periods) and periods[0] == 24 and periods[-1] == 1023,
          f"its pitch falling to the lowest: {periods[:4]} ... {periods[-2:]}")
    levels = [byte & 15 for byte in writes if byte & 0xF0 == 0xF0]
    check(levels[0] == 0 and levels[-1] == 15 and max(levels[:40]) < 8, f"loud, then fading away: {levels[:12]} ...")
    check(writes[-1] == 0xFF or 0xFF in writes[-40:], "and silent at the end")

    # Engines: tank 0 driving gets a channel at its pitch, and chugs; arrived, with no target since (the 32016 slow),
    # it runs on; stopped by a target where it is, it fades, and the channel is freed
    host.targets([(0, 40, 40, 0, 0, 1, 0)])
    fields(4)
    chip.clear()
    host.targets([(0, 140, 40, 0, 0, 60, 0)], tick=True)
    fields(20)
    period = 1016
    check(chip[:2] == [0x80 | period & 15, period >> 4], f"a moving tank's engine: its pitch on channel 0: {[hex(b) for b in chip[:12]]}")
    volumes = [byte & 15 for byte in chip if byte & 0xF0 == 0x90]
    check(len(set(volumes)) >= 2 and min(volumes) == 8, f"and its volume, chugging: {volumes[:8]}")
    fields(80)                                              # there, with no target since: a stall
    chip.clear()
    fields(40)
    volumes = [byte & 15 for byte in chip if byte & 0xF0 == 0x90]
    check(volumes and min(volumes) == 8 and 15 not in volumes,
          f"arrived, and no target since: the engine runs on: {volumes[:8]}")
    chip.clear()
    host.targets([(0, 140, 40, 0, 0, 10, 0)], tick=True)    # a target where it is: stopped
    fields(80)
    volumes = [byte & 15 for byte in chip if byte & 0xF0 == 0x90]
    fading = volumes[:volumes.index(15)] if 15 in volumes else volumes
    check(volumes and volumes[-1] == 15 and fading[-1] > 8,
          f"stopped, it fades to silence: {volumes[-10:]}")
    # The siren: channel 0 taken from its engine; pips on it, each sooner than the last and higher, every other a
    # fourth up; the engines on the other channels; then channel 0 silent, and an engine's again
    host.targets([(t, 40 + 40 * t, 120, 0, 0, 1, 0) for t in range(3)])
    fields(4)
    host.targets([(t, 40 + 40 * t, 200, 0, 0, 200, 0) for t in range(3)], tick=True)
    fields(10)
    chip.clear()
    host.call(CALL_SOUND, [6])
    pips, everything = [], []                   # (field, period) of each pip
    for field in range(500):
        chip.clear()
        fields(1)
        everything += chip
        for k, byte in enumerate(chip):
            if byte & 0xF0 == 0x80 and k + 1 < len(chip) and not chip[k + 1] & 0x80:
                pips.append((field, (byte & 15) | chip[k + 1] << 4))
    gaps = [b[0] - a[0] for a, b in zip(pips, pips[1:])]
    check(len(pips) > 25 and gaps[0] >= 36 and gaps[-1] <= 10 and all(b <= a for a, b in zip(gaps, gaps[1:])),
          f"the siren: pips, coming sooner: {len(pips)}, gaps {gaps[:4]} ... {gaps[-3:]} fields")
    low = [p for _, p in pips[0::2]]
    high = [p for _, p in pips[1::2]]
    check(low[0] == 246 and low == sorted(low, reverse=True) and min(low) >= 126
          and all(0.7 <= h / l <= 0.8 for l, h in zip(low, high)),
          f"and higher, every other a fourth up: {[p for _, p in pips[:4]]} ... {[p for _, p in pips[-2:]]}")
    zero = {byte for byte in everything if byte & 0xF0 == 0x90}
    check(zero <= {0x92, 0x93, 0x95, 0x98, 0x9F} and 0x92 in zero,
          f"channel 0 the pips' alone meanwhile: {sorted(hex(b) for b in zero)}")
    others = [byte for byte in everything if byte & 0xF0 in (0xB0, 0xD0)]
    check(len(set(others)) > 2, "the engines on channels 1 and 2 meanwhile")
    chip.clear()
    host.call(CALL_SOUND, [7])
    fields(20)
    check(chip[:1] == [0x9F] and any(byte & 0xF0 == 0x80 for byte in chip[1:]),
          f"siren off: channel 0 silent, then an engine's pitch: {[hex(b) for b in chip[:6]]}")
    host.targets([(t, 40 + 40 * t, 200, 0, 0, 2, 0) for t in range(3)], tick=True)
    fields(40)
    host.call(CALL_SOUND, [6])
    chip.clear()
    host.call(CALL_SOUND, [3])
    fields(20)
    check(set(chip) <= {0xFF, 0x9F, 0xBF, 0xDF}, "quiet stops the siren")

    # The time up: a buzzer on channels 0 and 1, which the engines and the siren give up; channel 2 an engine's still;
    # loud, then fading; then the round winding down: two notes a fifth apart falling to the lowest, fading; and at
    # the end, channels 0 and 1 silent, and the engines' again
    def pitches(writes, command):
        out, low = [], None
        for byte in writes:
            if byte & 0xF0 == command:
                low = byte & 15
            elif low is not None and not byte & 0x80:
                out.append(low | byte << 4)
                low = None
            elif byte & 0x80:
                low = None
        return out

    host.targets([(t, 40 + 40 * t, 120, 0, 0, 1, 0) for t in range(3)])
    fields(4)
    host.targets([(t, 40 + 40 * t, 200, 0, 0, 250, 0) for t in range(3)], tick=True)
    host.call(CALL_SOUND, [6])
    fields(30)
    chip.clear()
    host.call(CALL_SOUND, [9])
    fields(59)                                  # to its last field
    writes = list(chip)
    check(pitches(writes, 0x80) == [956] and pitches(writes, 0xA0) == [902],
          f"the time up: a buzzer, 956 and 902 on channels 0 and 1, the siren's pips gone: "
          f"{pitches(writes, 0x80)} {pitches(writes, 0xA0)}")
    levels = [byte & 15 for byte in writes if byte & 0xF0 == 0x90]
    check(levels[0] == 1 and levels.count(1) > 40 and levels[-1] == 14 and levels == sorted(levels),
          f"loud, then fading: {levels[:3]} ... {levels[-5:]}")
    check(any(byte & 0xF0 == 0xD0 for byte in writes), "and an engine on channel 2 meanwhile")
    check(host.byte("siren") == 0, "the siren stopped")
    chip.clear()
    fields(20)
    check(chip[:2] == [0x9F, 0xBF], f"at the end, channels 0 and 1 silent: {[hex(b) for b in chip[:2]]}")
    engines = list(host.memory.main[host.labels["eng_tank"]:host.labels["eng_tank"] + 3])
    check(engines[0] < 0x80 and engines[1] < 0x80, f"after it, the engines have channels 0 and 1 again: {engines}")
    chip.clear()
    host.call(CALL_SOUND, [10])
    fields(129)                                 # to its last field
    writes = list(chip)
    upper = pitches(writes, 0x80)
    lower = pitches(writes, 0xA0)
    check(len(upper) > 100 and upper[0] == 88 and upper == sorted(upper) and upper[-1] == 1023,
          f"the winding down: falling to the lowest: {upper[:4]} ... {upper[-2:]}")
    check(lower[0] == 132 and all(b == min(1023, a + a // 2) for a, b in zip(upper, lower)),
          f"with a fifth below: {lower[:4]}")
    levels = [byte & 15 for byte in writes if byte & 0xF0 == 0xB0]
    check(levels[0] == 2 and levels[-1] == 14 and levels == sorted(levels), f"fading: {levels[:3]} ... {levels[-3:]}")
    host.call(CALL_SOUND, [9])
    chip.clear()
    host.call(CALL_SOUND, [3])
    fields(10)
    check(set(chip) <= {0xFF, 0x9F, 0xBF, 0xDF}, "quiet stops the buzzer")

    # Engines for the three tanks that moved most recently
    host.targets([(t, 40 + 40 * t, 120, 0, 0, 1, 0) for t in range(4)])
    fields(30)
    host.targets([(0, 40, 140, 0, 0, 6, 0)], tick=True)     # tank 0 moves a little
    fields(4)
    for t in (1, 2):
        host.targets([(t, 40 + 40 * t, 200, 0, 0, 60, 0)], tick=True)
        fields(2)
    engines = list(host.memory.main[host.labels["eng_tank"]:host.labels["eng_tank"] + 3])
    check(sorted(engines) == [0, 1, 2], f"three tanks moving: an engine each: {engines}")
    host.targets([(0, 40, 140, 0, 0, 2, 0)], tick=True)     # and stops
    fields(20)
    host.targets([(3, 160, 200, 0, 0, 60, 0)], tick=True)
    fields(4)
    engines = list(host.memory.main[host.labels["eng_tank"]:host.labels["eng_tank"] + 3])
    check(sorted(engines) == [1, 2, 3], f"a fourth starts: it takes the engine of the one that stopped: {engines}")
    host.targets([(0, 40, 200, 0, 0, 60, 0)], tick=True)
    fields(4)
    engines = list(host.memory.main[host.labels["eng_tank"]:host.labels["eng_tank"] + 3])
    check(sorted(engines) == [1, 2, 3], f"with three moving, tank 0 moving again waits: the engines not swapped: {engines}")
    host.targets([(0, 40, 200, 0, 0, 2, 0)], tick=True)
    fields(60)
    chip.clear()
    host.call(CALL_SOUND, [3])
    check(set(chip) == {0xFF, 0x9F, 0xBF, 0xDF}, "quiet silences the chip")
    fields(20)
    check(set(chip) == {0xFF, 0x9F, 0xBF, 0xDF}, f"and they stay silent, though their last targets moved them: {[hex(b) for b in chip]}")
    host.targets([(1, 80, 200, 0, 0, 2, 1 << 6)], tick=True)
    host.targets([(2, 120, 200, 0, 0, 2, 0)], tick=True)
    host.targets([(2, 140, 200, 0, 0, 10, 0)], tick=True)
    fields(4)
    engines = list(host.memory.main[host.labels["eng_tank"]:host.labels["eng_tank"] + 3])
    check(engines == [2, 255, 255], f"moving again, an engine; hidden, none: {engines}")
    host.targets([(2, 140, 200, 0, 0, 2, 1 << 6)], tick=True)
    fields(40)
    engines = list(host.memory.main[host.labels["eng_tank"]:host.labels["eng_tank"] + 3])
    check(engines == [255, 255, 255], f"and a moving tank hidden (destroyed) loses its engine: {engines}")

    # The bullets from 32, the Ministry's crosshairs, through the bank flag: each where it was sent, and only it
    screen_before = bytes(host.memory.shadow)
    objects = host.labels["placed"]
    first = 6 + 32
    host.targets([(k, 100 + 3 * k, 60 + 2 * k, 3, 0, 1, 0x20) for k in range(12)], bullets=True, bank=True)
    fields(4)
    x16 = host.labels["x16_lo"]
    placed = [host.memory.main[objects + first + k] for k in range(12)]
    xs = [host.memory.main[x16 + first + k] | host.memory.main[host.labels["x16_hi"] + first + k] << 8
          for k in range(12)]
    check(all(placed) and xs == [(100 + 3 * k) * 16 for k in range(12)] and not host.memory.main[objects + 6 + 8],
          f"bullets 32 to 43 by the bank flag: each placed where sent, bullet 8 not: {[x // 16 for x in xs]}")
    check(bytes(host.memory.shadow) != screen_before, "and drawn")
    host.targets([(k, 0, 0, 0, 0, 0, 0x40) for k in range(12)], bullets=True, bank=True)
    fields(4)
    check(bytes(host.memory.shadow) == screen_before, "hidden: the screen as it was")

    main_before = bytes(host.memory.main[0x3000:0x8000])
    count = put_picture(operations)
    wrong = sum(host.memory.shadow[r * 640 + c] != picture[r * 512 + c] for r in range(32) for c in range(512))
    check(wrong == 0, f"a picture of {len(operations)} bytes of operations, in {count} calls: in the shadow screen "
          f"({wrong} bytes differ)")
    check(bytes(host.memory.main[0x3000:0x8000]) == main_before, "and the main memory under it untouched")
    print(f"{'FAIL' if failures else 'ok'}: {failures} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
