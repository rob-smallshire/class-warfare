# sprites: six tanks circling, turrets pointing outwards, firing as they go, moved, turned and drawn by the host's
# 6502 at 25 frames a second while this program only says, a few times a second, where each should be next. Needs a
# B+ (for its private RAM) and MicroPython built with Class Warfare's modules (see the README).

import beeb
import sprites

# 24 * cos and 24 * sin of a sixteenth of a turn, from east, anticlockwise
COS = [24, 22, 17, 9, 0, -9, -17, -22, -24, -22, -17, -9, 0, 9, 17, 22]
SIN = [0, 9, 17, 22, 24, 22, 17, 9, 0, -9, -17, -22, -24, -22, -17, -9]

ARENA_LINES = 224    # above a text window of the bottom 4 rows
TICK = 6             # fields between ticks of the "simulation"


def arena():
    beeb.mode(129)
    beeb.vdu(28, 0, 31, 39, 28)      # text window: the bottom 4 rows
    for i, colour in enumerate((0, 1, 2, 3)):
        beeb.gcol(0, colour)
        x0, x1 = i * 320, i * 320 + 316
        beeb.move(x0, 1023)
        beeb.move(x1, 1023)
        beeb.plot(85, x0, 1024 - ARENA_LINES * 4)
        beeb.plot(85, x1, 1024 - ARENA_LINES * 4)


def wait_until(field):
    while (sprites.status()[0] - field) & 0xFFFF > 0x8000:
        pass


def main():
    arena()
    sprites.open()
    for robot in range(6):           # both designs, in the three colours, ringed in black
        sprites.tank(robot, robot // 3, 1 + robot % 3, 0)
    sprites.area(0, 0, 318, ARENA_LINES - 2)
    sprites.start()

    phase = [robot * 5 for robot in range(6)]
    shots = 0
    field = sprites.status()[0]
    for tick in range(60):
        moves = []
        fire = []
        for robot in range(6):
            phase[robot] = (phase[robot] + 1) % 16
            k = phase[robot]
            cx, cy = 48 + 96 * (robot % 3), 56 + 112 * (robot // 3)
            x, y = cx - 8 + COS[k], cy - 8 - SIN[k]
            hull = (4 * k + 16) % 64                 # 64ths of a turn: the way it goes, a quarter on from where it is
            turret = 4 * k                           # outwards
            moves.append((robot, x, y, hull, turret))
            if (tick + robot) % 8 == 0:              # fire outwards, from the gun's muzzle
                dx, dy = COS[k] * 2, -SIN[k] * 2     # sixteenths of a pixel a field: 3 pixels a field
                mx, my = cx + COS[k] * 3 // 8, cy - SIN[k] * 3 // 8
                fire.append((shots % sprites.BULLETS, mx + COS[k] - 1, my - SIN[k] - 1, 3 - robot % 3, dx, dy))
                shots += 1
        sprites.target(moves, tick=True)
        if fire:
            sprites.fire(fire)
        field += TICK
        wait_until(field)

    status = sprites.status()
    print("fields", status[0], "late", status[2], "deferred", status[7])
    print("predicted %d.%02d fields a tick" % (status[3] // 16, status[3] % 16 * 100 // 16))
    print("shots", shots)
    sprites.stop()


main()
