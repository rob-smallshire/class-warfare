// cwengine: Class Warfare's engine, in C because MicroPython on the 32016 is too slow for it. The game (classwar.py
// and its modules) keeps the robots, their turns and the screen's furniture; this keeps the arena, the robots' bodies and the
// bullets, moves them, works out what a robot senses, and, when the game is drawn, tells the host's sprite code
// (src/beebsprites.c) where everything is each tick.
//
//   cwengine.reset(walls, seed=1, ministry=True)   a new battle: walls, 1024 bytes, a row of 32 cells at a time, 1 for
//                                         a wall, 2 for a barrier (water, wire: a tank can't cross it, but shells and
//                                         the radar pass over it), 0 open; seed for the Ministry's random choices; and
//                                         whether it intervenes
//   cwengine.add(x, y, heading, colour) -> n   a robot, its middle at (x, y) pixels, its turret facing as its hull;
//                                         colour for its bullets
//   cwengine.sense(n) -> (x, y, heading, turret, health, gun, bumped, hit, ahead, seen, warning)
//                                         what robot n knows, as docs/robots.md has it; bumped and hit start
//                                         again from None
//   cwengine.orders(n, speed, turn_rate, turret_turn_rate)   its standing orders, brought into range
//   cwengine.sin(a), cos(a), atan2(north, east), angle(a)    the robots' trigonometry, in 256ths of a turn
//   cwengine.fault_line(e, filename)       the line of the file an exception came from, or None
//   cwengine.parse_arena(text) -> (name, palette, walls, starts)   an arena's file read (see parse_arena below):
//                                         ValueError, saying why, if it isn't one
//   cwengine.fire(n) -> bool              a bullet from robot n's turret, if its gun is ready
//   cwengine.step()                       a tick: every robot moves by its orders, every bullet flies
//   cwengine.state(n) -> (alive, health, shots, hits, kills, bombed)   bombed: by the Ministry, times hit
//   cwengine.ministry() -> operations * 256 + phase * 16 + robot   the Ministry's operations done; the one going on:
//                                         phase 0 none, 1 warning, 2 bombing; and the robot it is against
//   cwengine.alive() -> count
//   cwengine.halt()                       the time up: every robot stopped, its orders and shots refused from now on,
//                                         the Ministry stood down (its siren and crosshairs gone); the bullets flying
//                                         fly on. On the screen, the host's time-up sound
//   cwengine.flying() -> count            bullets in flight, and hits not yet shown
//   cwengine.wind_down()                  on the screen, the host's sound of the round winding down
//   cwengine.display(on, seconds=0)       whether to send moves to the host (built with the sprites module only),
//                                         and the time the battle may last, which the host's clock shows
//   cwengine.arena_vdu(first_code, colour) -> bytes   VDU codes that draw the walls in text columns and rows 0 to 31,
//                                         in colour, each wall cell a character from first_code up, defined as
//                                         it is first needed (see arena_vdu below)
//   cwengine.thumbnail_vdu(walls, left, top, size, wall_colour, barrier_colour) -> bytes   VDU codes that draw
//                                         an arena's map small, in MOS graphics (see thumbnail_vdu below)
//   cwengine.show()                       after a step: the robots' and bullets' places to the host, as a tick,
//                                         after at least MIN_FIELDS fields since the last; False once the time
//                                         given to display is up
//
// The host draws the robots and bullets gliding to the places sent at each tick, so that what is drawn is where the
// engine had them a tick before. A bullet that hits something is sent to where it hit, to vanish there, and the
// sparks of the hit, and the robot's going if it was its last, are sent a tick later, when the bullet gets there.
// With each tick's moves the host is asked for the weightiest of its sounds: a shot, a hit, a robot destroyed.
//
// The Ministry of Engagement. A robot that stays within ZONE pixels of one place for its idle limit of ticks, landing
// no hit, is warned: the Ministry marks the zone it kept to, a circle ZONE pixels round the place, for WARNING_TICKS,
// with a siren and crosshairs hovering over it. Then the crosshairs fire, BOMBS times: each time they hold still for
// AIM_TICKS, flashing for the last AIM_FLASH, and strike what is under them, taking BOMB_DAMAGE from every robot
// within BOMB_REACH of their middle; first on the zone's middle, then anywhere within CROSS_RANGE of it. A robot that
// leaves the zone escapes; the crosshairs fire on the zone all the same. One operation at a time; a robot's idle limit shortens
// each time it stays to be hit. Every robot is told of the warning (sense's warning: (x, y, radius,
// ticks to the bombs), or None, radius ZONE + BOMB_REACH: how far from (x, y) a bomb may reach).
//
// All in integers, with the same tables everywhere, so that a battle goes the same on the host as on Panos.

#include <stdlib.h>
#include <string.h>

#include "py/runtime.h"
#include "py/obj.h"

#if MICROPY_PY_SPRITES
#include "beebsprites.h"

// A sprites call that failed, raised as OSError with its status
static void check(int status) {
    if (status < 0) {
        mp_raise_OSError(-status);
    }
}
#endif

#define COLS 32
#define ROWS 32
#define CELL 8              // pixels a side of a wall cell: the arena is 256 pixels square
#define CELL_SHIFT 7        // a cell in sixteenths of a pixel, as a shift
#define MAX_BODIES 6
#define MAX_BULLETS 24
#define HEALTH 100
#define DAMAGE 10
#define RELOAD 8
#define BULLET_SPEED 4
#define MAX_SPEED 3
#define MIN_SPEED -1
#define MAX_TURN 8
#define MAX_TURRET_TURN 16
#define RADAR_HALF 16
#define RADAR_RANGE 240
#define AHEAD_RANGE 160
#define REACH 7
#define CLOSE 16            // robots' middles keep this far apart, in x or in y: a tank, gun and all, reaches 8 pixels
                            // from its middle, so that tanks never overlap, which the host can't draw
#define HIT 7
#define MIN_FIELDS 3
#define NOWHERE -1          // no bump or hit since the robot's last turn

// The Ministry of Engagement
#define ZONE 24             // a zone's radius, in pixels
static const int idle_limits[] = { 300, 200, 120 };    // ticks idle before a warning: bombed (hit) never, once, more
#define WARNING_TICKS 60
#define BOMBS 4
#define AIM_TICKS 6
#define AIM_FLASH 3
#define BOMB_REACH 16
#define BOMB_DAMAGE 20
#define CROSS_STEP 5        // the crosshairs hover, at most this far in x and y a tick...
#define CROSS_RANGE 16      // ...within this far of the zone's middle
#define CROSS_DOTS 12
#if MICROPY_PY_SPRITES
static const signed char cross_dots[CROSS_DOTS][2] = {      // the crosshairs' dots' middles, from theirs
    { -7, 0 }, { -4, 0 }, { 4, 0 }, { 7, 0 }, { 0, -7 }, { 0, -4 }, { 0, 4 }, { 0, 7 },
    { -5, -5 }, { 5, -5 }, { -5, 5 }, { 5, 5 },
};
#endif
enum { MINISTRY_NONE, MINISTRY_WARNING, MINISTRY_BOMBING };

// 16 sin(i pi / 128) for a quarter turn, rounded; and 128 atan(r / 64) / pi
static const signed char sin16_quarter[65] = {
    0, 0, 1, 1, 2, 2, 2, 3, 3, 4, 4, 4, 5, 5, 5, 6, 6, 6, 7, 7, 8, 8, 8, 9, 9, 9, 10, 10, 10, 10, 11, 11, 11,
    12, 12, 12, 12, 13, 13, 13, 13, 14, 14, 14, 14, 14, 14, 15, 15, 15, 15, 15, 15, 15, 16, 16, 16, 16, 16, 16,
    16, 16, 16, 16, 16,
};
static const unsigned char atan_table[65] = {
    0, 1, 1, 2, 3, 3, 4, 4, 5, 6, 6, 7, 8, 8, 9, 9, 10, 11, 11, 12, 12, 13, 13, 14, 15, 15, 16, 16, 17, 17, 18,
    18, 19, 19, 20, 20, 21, 21, 22, 22, 23, 23, 24, 24, 25, 25, 25, 26, 26, 27, 27, 27, 28, 28, 29, 29, 29, 30,
    30, 30, 31, 31, 31, 32, 32,
};

typedef struct {
    int x16, y16;           // its middle, in sixteenths of a pixel
    int heading;            // the hull's, 0 to 255, 0 east, 64 north
    int turret;             // the turret's, gun and radar, the same way
    int health, gun, speed, turning, turret_turning;
    int bumped, hit, alive;     // where the last bump and hit came from, as headings, or NOWHERE
    int shots, hits, kills;
    int colour;
    int ax16, ay16;         // where it has kept near, for the Ministry
    int idle;               // ticks it has kept near there, landing no hit
    int landed;             // landed a hit this tick
    int bombed;             // the Ministry's operations against it that hit it
    int visible;            // drawn: alive, as of a tick before
    int shown_health;       // health as of a tick before, for the scores
} body_t;

typedef struct {
    int x16, y16, dx16, dy16;
    int owner;              // -1: the slot is free
    int sx16, sy16;         // where it was fired from
    int colour;
    int fresh;              // fired since the last show: put it where it was fired from first
    int ended;              // stopped since the last show, at x16 and y16: to vanish there
} bullet_t;

#define SPARKS 8            // the host's bullets after the game's, for the sparks of hits
#define BLASTS 4            // hits a tick that make sparks
#define BLAST_HIT 0         // a shell's hit
#define BLAST_BOMB 1        // the Ministry's
#define BLAST_WRECK 2       // a tank destroyed by a shell

typedef struct {
    int x, y;               // where, in pixels
    int big;                // BLAST_HIT, BLAST_BOMB or BLAST_WRECK
} blast_t;

static unsigned char walls[COLS * ROWS];      // WALL, BARRIER or 0
#define WALL 1
#define BARRIER 2
static body_t bodies[MAX_BODIES];
static int body_count;
static bullet_t bullets[MAX_BULLETS];
static int displaying;
static int halted;          // the time up: no robot moves or fires, and the Ministry has stood down
static int next_slot;       // where to look for a free bullet first: slots are used in turn
static blast_t blasts[BLASTS];
static int blast_count;
static struct {
    int on;                 // the Ministry intervenes at all
    int phase;
    int target;             // the robot it is against
    int x, y;               // the zone's middle, in pixels
    int ticks;              // to the firing, warning; to the next shot, firing
    int bombs;              // left to drop
    int cx, cy;             // the crosshairs' middle
    int hit;                // a bomb has hit the robot it is against
    int operations;         // done, this battle
    unsigned long random;
} ministry;
#if MICROPY_PY_SPRITES
static blast_t due_blasts[BLASTS];
static int due_count;
static long fields_left;    // of the time the battle may last, as the host's clock counts it
static int sent_health[MAX_BODIES];
static unsigned last_field;
static int next_spark;
static int shown_phase;     // the Ministry's phase, as the host was last told
static int flash;
#endif

static int sin16(int heading) {
    heading &= 255;
    if (heading < 64) {
        return sin16_quarter[heading];
    } else if (heading < 128) {
        return sin16_quarter[128 - heading];
    } else if (heading < 192) {
        return -sin16_quarter[heading - 128];
    }
    return -sin16_quarter[256 - heading];
}

static int cos16(int heading) {
    return sin16(heading + 64);
}

// The heading, 0 to 255, of a vector with north positive
static int atan2_256(int north, int east) {
    int an = north < 0 ? -north : north;
    int ae = east < 0 ? -east : east;
    int a;
    if (an == 0 && ae == 0) {
        return 0;
    }
    if (ae >= an) {
        a = atan_table[an * 64 / ae];
    } else {
        a = 64 - atan_table[ae * 64 / an];
    }
    if (east < 0) {
        a = 128 - a;
    }
    if (north < 0) {
        a = 256 - a;
    }
    return a & 255;
}

// HEADING from FROM, -128 to 127, positive anticlockwise
static int relative(int heading, int from) {
    return ((heading - from + 128) & 255) - 128;
}

// The robots' trigonometry, in 256ths of a turn, anticlockwise from east: sin and cos times 256, rounded; atan2 of a
// vector with north positive, as the engine's own
static const short sin256_quarter[65] = {
    0, 6, 13, 19, 25, 31, 38, 44, 50, 56, 62, 68, 74,
    80, 86, 92, 98, 104, 109, 115, 121, 126, 132, 137, 142, 147,
    152, 157, 162, 167, 172, 177, 181, 185, 190, 194, 198, 202, 206,
    209, 213, 216, 220, 223, 226, 229, 231, 234, 237, 239, 241, 243,
    245, 247, 248, 250, 251, 252, 253, 254, 255, 255, 256, 256, 256,
};

static int sin256(int a) {
    a &= 255;
    if (a <= 64) {
        return sin256_quarter[a];
    }
    if (a <= 128) {
        return sin256_quarter[128 - a];
    }
    if (a <= 192) {
        return -sin256_quarter[a - 128];
    }
    return -sin256_quarter[256 - a];
}

static mp_obj_t cw_sin(mp_obj_t a_in) {
    return MP_OBJ_NEW_SMALL_INT(sin256(mp_obj_get_int(a_in)));
}
static MP_DEFINE_CONST_FUN_OBJ_1(cw_sin_obj, cw_sin);

static mp_obj_t cw_cos(mp_obj_t a_in) {
    return MP_OBJ_NEW_SMALL_INT(sin256(mp_obj_get_int(a_in) + 64));
}
static MP_DEFINE_CONST_FUN_OBJ_1(cw_cos_obj, cw_cos);

static mp_obj_t cw_atan2(mp_obj_t north_in, mp_obj_t east_in) {
    mp_int_t north = mp_obj_get_int(north_in), east = mp_obj_get_int(east_in);
    while (north > 0x7FFFFF || north < -0x7FFFFF || east > 0x7FFFFF || east < -0x7FFFFF) {
        north /= 2;             // within what atan2_256's tables can take, the direction the same
        east /= 2;
    }
    return MP_OBJ_NEW_SMALL_INT(atan2_256(north, east));
}
static MP_DEFINE_CONST_FUN_OBJ_2(cw_atan2_obj, cw_atan2);

static mp_obj_t cw_angle(mp_obj_t a_in) {
    return MP_OBJ_NEW_SMALL_INT(relative(mp_obj_get_int(a_in), 0));
}
static MP_DEFINE_CONST_FUN_OBJ_1(cw_angle_obj, cw_angle);

// The line of the file FILENAME that the exception E came from, the last of it in the traceback, so the deepest; or
// None. The traceback is kept as (file, line, function) for each place, the file as a qstr
static mp_obj_t cw_fault_line(mp_obj_t e_in, mp_obj_t filename_in) {
    size_t n, *values, i;
    qstr filename = mp_obj_str_get_qstr(filename_in);
    mp_obj_t line = mp_const_none;
    if (!mp_obj_is_exception_instance(e_in)) {
        return mp_const_none;
    }
    mp_obj_exception_get_traceback(e_in, &n, &values);
    for (i = 0; i + 2 < n; i += 3) {
        if (values[i] == filename && values[i + 1] != 0) {
            line = MP_OBJ_NEW_SMALL_INT(values[i + 1]);
        }
    }
    return line;
}
static MP_DEFINE_CONST_FUN_OBJ_2(cw_fault_line_obj, cw_fault_line);

// An arena's file, as cwgame.Arena describes it: its lines are notes, a 'name' line, a 'palette' line, or one of
// the 32 rows of 32 cells, # ~ . space and 1 to 6. Gives the name (the rest of its line, stripped) or None; the
// palette's words, as a string for the game to read, or None; the walls as reset takes them, 1 a wall, 2 a barrier,
// 0 open; and the starts, (x, y) at the middles of the cells 1, 2, ... up to the first missing, the first of each
// digit's cells. In C because in MicroPython on the 32016 a file's strings, split and stripped a line at a time,
// took 6 seconds an arena.
static bool is_space(char c) {
    return c == ' ' || c == '\t' || c == '\r' || c == '\f' || c == '\v';
}

static mp_obj_t rest_of(const char *word_end, const char *end) {
    while (word_end < end && is_space(*word_end)) {
        word_end++;
    }
    while (end > word_end && is_space(end[-1])) {
        end--;
    }
    return mp_obj_new_str(word_end, end - word_end);
}

static mp_obj_t cw_parse_arena(mp_obj_t text_in) {
    size_t length;
    const char *text = mp_obj_str_get_data(text_in, &length);
    const char *end = text + length;
    mp_obj_t name = mp_const_none, palette = mp_const_none;
    char grid[ROWS * COLS];
    int rows = 0;
    for (const char *line = text; line < end;) {
        const char *line_end = memchr(line, '\n', end - line);
        const char *next = line_end ? line_end + 1 : end;
        if (!line_end) {
            line_end = end;
        }
        const char *last = line_end;              // rstrip
        while (last > line && is_space(last[-1])) {
            last--;
        }
        bool row = last - line == COLS;
        for (const char *c = line; row && c < last; c++) {
            row = strchr("#~. 123456", *c) != NULL;
        }
        const char *first = line;                 // the first word
        while (first < last && is_space(*first)) {
            first++;
        }
        const char *word_end = first;
        while (word_end < last && !is_space(*word_end)) {
            word_end++;
        }
        if (row) {
            if (rows < ROWS) {
                memcpy(grid + rows * COLS, line, COLS);
            }
            rows++;
        } else if (word_end - first == 4 && memcmp(first, "name", 4) == 0) {
            name = rest_of(line + 4, last);       // as the game had it: what follows 'name', stripped
        } else if (word_end - first == 7 && memcmp(first, "palette", 7) == 0) {
            palette = rest_of(word_end, last);
        }
        line = next;
    }
    if (rows != ROWS) {
        mp_raise_msg_varg(&mp_type_ValueError, MP_ERROR_TEXT("%d rows of %d cells, not %d"), rows, COLS, ROWS);
    }
    for (int i = 0; i < COLS; i++) {
        if (grid[i] != '#' || grid[(ROWS - 1) * COLS + i] != '#' || grid[i * COLS] != '#'
            || grid[i * COLS + COLS - 1] != '#') {
            mp_raise_ValueError(MP_ERROR_TEXT("the edge isn't all walls"));
        }
    }
    mp_obj_t starts = mp_obj_new_list(0, NULL);
    for (char digit = '1'; digit <= '6'; digit++) {
        const char *at = memchr(grid, digit, sizeof grid);
        if (!at) {
            break;
        }
        int i = at - grid;
        mp_obj_t place[2] = {
            MP_OBJ_NEW_SMALL_INT((i % COLS) * CELL + CELL / 2), MP_OBJ_NEW_SMALL_INT((i / COLS) * CELL + CELL / 2),
        };
        mp_obj_list_append(starts, mp_obj_new_tuple(2, place));
    }
    byte walls[ROWS * COLS];
    for (int i = 0; i < ROWS * COLS; i++) {
        walls[i] = grid[i] == '#' ? 1 : grid[i] == '~' ? 2 : 0;
    }
    mp_obj_t result[4] = { name, palette, mp_obj_new_bytes(walls, sizeof walls), starts };
    return mp_obj_new_tuple(4, result);
}
static MP_DEFINE_CONST_FUN_OBJ_1(cw_parse_arena_obj, cw_parse_arena);

// The Ministry's random numbers, 0 to n - 1: the game's own generator (cwcommon.py's Random), the same everywhere
static int below(int n) {
    ministry.random = (ministry.random * 1103515245UL + 12345UL) & 0x7FFFFFFFUL;
    return (int)((ministry.random >> 8) % (unsigned long)n);
}

static int isqrt(int n) {
    int x = 0, bit = 1 << 30;
    if (n <= 0) {
        return 0;
    }
    while (bit > n) {
        bit >>= 2;
    }
    while (bit) {
        if (n >= x + bit) {
            n -= x + bit;
            x = (x >> 1) + bit;
        } else {
            x >>= 1;
        }
        bit >>= 2;
    }
    return x;
}

// The arena has walls all round, and nothing passes a wall, so anything in it is in the grid. What is at a point: a
// wall or a barrier stops a tank, and only a wall stops a shell or the radar
static int wall_at(int x16, int y16) {
    int c = x16 >> CELL_SHIFT, r = y16 >> CELL_SHIFT;
    if (c < 0 || c >= COLS || r < 0 || r >= ROWS) {
        return WALL;
    }
    return walls[r * COLS + c];
}

static int solid_at(int x16, int y16) {
    return wall_at(x16, y16) == WALL;
}

// What stops robot n at (x16, y16): 0 nothing; 1 + the robot in the way; or, for a wall or a barrier, -1 - the
// heading from the robot to the corners of it that would be in it, or to its front if they are opposite
static int blocked(int n, int x16, int y16) {
    int reach = REACH * 16, close = CLOSE * 16, i, east = 0, north = 0, walled = 0;
    for (i = 0; i < 4; i++) {
        int cx = i & 1 ? reach : -reach, cy = i & 2 ? reach : -reach;
        if (wall_at(x16 + cx, y16 + cy)) {
            east += cx;
            north -= cy;
            walled = 1;
        }
    }
    if (walled) {
        return -1 - (east || north ? atan2_256(north, east) : bodies[n].heading);
    }
    for (i = 0; i < body_count; i++) {
        if (i != n && bodies[i].alive && abs(bodies[i].x16 - x16) < close && abs(bodies[i].y16 - y16) < close) {
            return 1 + i;
        }
    }
    return 0;
}

// Whether the line from (x16, y16), dx and dy pixels long, crosses no wall: looked at every 4 pixels. Barriers don't
// count: the radar sees over them
static int clear_line(int x16, int y16, int dx, int dy, int distance) {
    int steps = distance >> 2, i;
    for (i = 1; i < steps; i++) {
        if (solid_at(x16 + dx * 16 * i / steps, y16 + dy * 16 * i / steps)) {
            return 0;
        }
    }
    return 1;
}

static body_t *get_body(mp_obj_t n_in) {
    int n = mp_obj_get_int(n_in);
    if (n < 0 || n >= body_count) {
        mp_raise_ValueError(MP_ERROR_TEXT("no such robot"));
    }
    return &bodies[n];
}

static mp_obj_t cw_reset(size_t n_args, const mp_obj_t *args) {
    mp_obj_t walls_in = args[0];
    mp_buffer_info_t info;
    int i;
    mp_get_buffer_raise(walls_in, &info, MP_BUFFER_READ);
    if (info.len != COLS * ROWS) {
        mp_raise_ValueError(MP_ERROR_TEXT("walls are 1024 bytes"));
    }
    for (i = 0; i < COLS * ROWS; i++) {
        unsigned char cell = ((unsigned char *)info.buf)[i];
        walls[i] = cell == 0 ? 0 : cell == BARRIER ? BARRIER : WALL;
    }
    body_count = 0;
    for (i = 0; i < MAX_BULLETS; i++) {
        bullets[i].owner = -1;
        bullets[i].fresh = bullets[i].ended = 0;
    }
    next_slot = 0;
    blast_count = 0;
    #if MICROPY_PY_SPRITES
    due_count = 0;
    #endif
    displaying = 0;
    halted = 0;
    ministry.on = n_args > 2 ? mp_obj_is_true(args[2]) : 1;
    ministry.phase = MINISTRY_NONE;
    ministry.operations = 0;
    ministry.random = (unsigned long)(n_args > 1 ? mp_obj_get_int(args[1]) : 1) & 0x7FFFFFFFUL;
    #if MICROPY_PY_SPRITES
    shown_phase = MINISTRY_NONE;
    #endif
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(cw_reset_obj, 1, 3, cw_reset);

static int cell_wall(int c, int r) {
    return c < 0 || c >= COLS || r < 0 || r >= ROWS || walls[r * COLS + c] == WALL;
}

// As in Don't Dither!: each wall cell is a character, drawn with a rim along each side that has no wall beside it,
// and a dot where two such sides meet round a corner, so that joined cells make one outlined shape. A character is
// defined (VDU 23) as each new pattern is met, from first_code up; in C, as in Python on the 32016 this took seconds.
// A barrier's cell is a checker of dots, with no rim: it can be seen and shot across.
static mp_obj_t cw_arena_vdu(mp_obj_t first_in, mp_obj_t colour_in) {
    static unsigned char out[4 + ROWS * 3 + COLS * ROWS + 64 * 10];
    unsigned char patterns[64][8];
    int first = mp_obj_get_int(first_in), kinds = 0, n = 0;
    out[n++] = 17;
    out[n++] = mp_obj_get_int(colour_in);
    out[n++] = 17;
    out[n++] = 128;
    for (int r = 0; r < ROWS; r++) {
        out[n++] = 31;
        out[n++] = 0;
        out[n++] = r;
        for (int c = 0; c < COLS; c++) {
            if (!walls[r * COLS + c]) {
                out[n++] = ' ';
                continue;
            }
            int north = cell_wall(c, r - 1), east = cell_wall(c + 1, r);
            int south = cell_wall(c, r + 1), west = cell_wall(c - 1, r);
            unsigned char rows[8];
            for (int i = 0; i < 8; i++) {
                rows[i] = (west ? 0 : 0x80) | (east ? 0 : 0x01);
            }
            if (walls[r * COLS + c] == BARRIER) {
                for (int i = 0; i < 8; i++) {
                    rows[i] = i & 1 ? 0x22 : 0x88;
                }
            } else {
                if (!north) {
                    rows[0] = 0xff;
                }
                if (!south) {
                    rows[7] = 0xff;
                }
                if (north && west && !cell_wall(c - 1, r - 1)) {
                    rows[0] |= 0x80;
                }
                if (north && east && !cell_wall(c + 1, r - 1)) {
                    rows[0] |= 0x01;
                }
                if (south && west && !cell_wall(c - 1, r + 1)) {
                    rows[7] |= 0x80;
                }
                if (south && east && !cell_wall(c + 1, r + 1)) {
                    rows[7] |= 0x01;
                }
            }
            int kind = 0;
            while (kind < kinds && memcmp(patterns[kind], rows, 8) != 0) {
                kind++;
            }
            if (kind == kinds) {
                if (kinds == 64 || first + kinds > 255) {
                    mp_raise_ValueError(MP_ERROR_TEXT("too many kinds of wall cell"));
                }
                memcpy(patterns[kinds++], rows, 8);
                out[n++] = 23;
                out[n++] = first + kind;
                memcpy(out + n, rows, 8);
                n += 8;
            }
            out[n++] = first + kind;
        }
    }
    return mp_obj_new_bytes(out, n);
}
static MP_DEFINE_CONST_FUN_OBJ_2(cw_arena_vdu_obj, cw_arena_vdu);

// A PLOT (VDU 25) of kind K at graphics (x, y), into out at n; n after it
static int plot(unsigned char *out, int n, int k, int x, int y) {
    out[n++] = 25;
    out[n++] = k;
    out[n++] = x & 255;
    out[n++] = (x >> 8) & 255;
    out[n++] = y & 255;
    out[n++] = (y >> 8) & 255;
    return n;
}

// VDU codes that draw a map of walls (as an Arena's: 32 rows of 32 bytes, 1 a wall, 2 a barrier), its top left at
// graphics (left, top), each cell size graphics units square: the walls filled in wall_colour, the barriers in
// barrier_colour, the open cells left as they are. Each colour's cells go as few rectangles as a greedy search finds,
// each two filled triangles (PLOT 85), as the BBC Micro's own MOS has no rectangle fill. In C: in Python on the
// 32016, going through the cells took seconds.
static mp_obj_t cw_thumbnail_vdu(size_t n_args, const mp_obj_t *args) {
    mp_buffer_info_t map;
    mp_get_buffer_raise(args[0], &map, MP_BUFFER_READ);
    if (map.len != COLS * ROWS) {
        mp_raise_ValueError(MP_ERROR_TEXT("a map is 32 rows of 32 cells"));
    }
    const unsigned char *cells = map.buf;
    int left = mp_obj_get_int(args[1]), top = mp_obj_get_int(args[2]), size = mp_obj_get_int(args[3]);
    int colours[2] = { mp_obj_get_int(args[4]), mp_obj_get_int(args[5]) };
    unsigned char used[ROWS][COLS];
    memset(used, 0, sizeof used);
    // Room for the most there could be, from the heap for the while: kept in the program, it would make it 24 KB
    // larger on the discs
    size_t room = COLS * ROWS * 24 + 16;
    unsigned char *out = m_new(unsigned char, room);
    int n = 0;
    for (int kind = WALL; kind <= BARRIER; kind++) {
        out[n++] = 18;
        out[n++] = 0;
        out[n++] = colours[kind - WALL];
        for (int r = 0; r < ROWS; r++) {
            for (int c = 0; c < COLS; c++) {
                if (cells[r * COLS + c] != kind || used[r][c]) {
                    continue;
                }
                int w = 1, h = 1;
                while (c + w < COLS && cells[r * COLS + c + w] == kind && !used[r][c + w]) {
                    w++;
                }
                for (;;) {
                    int whole = r + h < ROWS;
                    for (int k = 0; whole && k < w; k++) {
                        whole = cells[(r + h) * COLS + c + k] == kind && !used[r + h][c + k];
                    }
                    if (!whole) {
                        break;
                    }
                    h++;
                }
                for (int rr = r; rr < r + h; rr++) {
                    memset(&used[rr][c], 1, w);
                }
                int x0 = left + c * size, x1 = left + (c + w) * size - 1;
                int y0 = top - r * size - 1, y1 = top - (r + h) * size;
                n = plot(out, n, 4, x0, y0);
                n = plot(out, n, 4, x1, y0);
                n = plot(out, n, 85, x0, y1);
                n = plot(out, n, 85, x1, y1);
            }
        }
    }
    mp_obj_t codes = mp_obj_new_bytes(out, n);
    m_del(unsigned char, out, room);
    return codes;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(cw_thumbnail_vdu_obj, 6, 6, cw_thumbnail_vdu);

static mp_obj_t cw_add(size_t n_args, const mp_obj_t *args) {
    body_t *body;
    (void)n_args;
    if (body_count == MAX_BODIES) {
        mp_raise_ValueError(MP_ERROR_TEXT("6 robots at most"));
    }
    body = &bodies[body_count];
    body->x16 = mp_obj_get_int(args[0]) * 16;
    body->y16 = mp_obj_get_int(args[1]) * 16;
    body->heading = mp_obj_get_int(args[2]) & 255;
    body->turret = body->heading;
    body->turret_turning = 0;
    body->colour = mp_obj_get_int(args[3]) & 3;
    body->health = HEALTH;
    body->gun = 0;
    body->speed = 0;
    body->turning = 0;
    body->bumped = NOWHERE;
    body->hit = NOWHERE;
    body->alive = 1;
    body->visible = 1;
    body->shown_health = HEALTH;
    body->shots = 0;
    body->hits = 0;
    body->kills = 0;
    body->ax16 = body->x16;
    body->ay16 = body->y16;
    body->idle = 0;
    body->landed = 0;
    body->bombed = 0;
    return MP_OBJ_NEW_SMALL_INT(body_count++);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(cw_add_obj, 4, 4, cw_add);

static mp_obj_t cw_sense(mp_obj_t n_in) {
    body_t *body = get_body(n_in), *other;
    int n = body - bodies;
    int ahead, x16, y16, sx, sy, i, j, dx, dy, distance, bearing;
    int seen_distance[MAX_BODIES], seen_bearing[MAX_BODIES], seen_count = 0;
    mp_obj_t items[11], pair[2], seen[MAX_BODIES], warning[4];

    // Ahead: how far it could drive straight on, in steps of 4 pixels
    sx = cos16(body->heading) * 4;
    sy = -sin16(body->heading) * 4;
    x16 = body->x16;
    y16 = body->y16;
    for (ahead = 0; ahead < AHEAD_RANGE; ahead += 4) {
        x16 += sx;
        y16 += sy;
        if (wall_at(x16, y16)) {
            break;
        }
    }
    // The radar, on the turret
    for (i = 0; i < body_count; i++) {
        other = &bodies[i];
        if (i == n || !other->alive) {
            continue;
        }
        dx = (other->x16 - body->x16) >> 4;
        dy = (other->y16 - body->y16) >> 4;
        if (abs(dx) > RADAR_RANGE || abs(dy) > RADAR_RANGE) {
            continue;
        }
        distance = isqrt(dx * dx + dy * dy);
        if (distance > RADAR_RANGE) {
            continue;
        }
        bearing = ((atan2_256(-dy, dx) - body->turret + 128) & 255) - 128;
        if (bearing < -RADAR_HALF || bearing > RADAR_HALF || !clear_line(body->x16, body->y16, dx, dy, distance)) {
            continue;
        }
        // Nearest first
        for (j = seen_count; j > 0 && (seen_distance[j - 1] > distance
                                        || (seen_distance[j - 1] == distance && seen_bearing[j - 1] > bearing)); j--) {
            seen_distance[j] = seen_distance[j - 1];
            seen_bearing[j] = seen_bearing[j - 1];
        }
        seen_distance[j] = distance;
        seen_bearing[j] = bearing;
        seen_count++;
    }
    for (i = 0; i < seen_count; i++) {
        pair[0] = MP_OBJ_NEW_SMALL_INT(seen_distance[i]);
        pair[1] = MP_OBJ_NEW_SMALL_INT(seen_bearing[i]);
        seen[i] = mp_obj_new_tuple(2, pair);
    }
    items[0] = MP_OBJ_NEW_SMALL_INT(body->x16 >> 4);
    items[1] = MP_OBJ_NEW_SMALL_INT(body->y16 >> 4);
    items[2] = MP_OBJ_NEW_SMALL_INT(body->heading);
    items[3] = MP_OBJ_NEW_SMALL_INT(relative(body->turret, body->heading));
    items[4] = MP_OBJ_NEW_SMALL_INT(body->health);
    items[5] = MP_OBJ_NEW_SMALL_INT(body->gun);
    items[6] = body->bumped == NOWHERE ? mp_const_none : MP_OBJ_NEW_SMALL_INT(relative(body->bumped, body->heading));
    items[7] = body->hit == NOWHERE ? mp_const_none : MP_OBJ_NEW_SMALL_INT(relative(body->hit, body->heading));
    items[8] = MP_OBJ_NEW_SMALL_INT(ahead);
    items[9] = mp_obj_new_list(seen_count, seen);
    items[10] = mp_const_none;
    if (ministry.phase != MINISTRY_NONE) {
        warning[0] = MP_OBJ_NEW_SMALL_INT(ministry.x);
        warning[1] = MP_OBJ_NEW_SMALL_INT(ministry.y);
        warning[2] = MP_OBJ_NEW_SMALL_INT(ZONE + BOMB_REACH);     // where a bomb may reach
        warning[3] = MP_OBJ_NEW_SMALL_INT(ministry.phase == MINISTRY_WARNING ? ministry.ticks : 0);
        items[10] = mp_obj_new_tuple(4, warning);
    }
    body->bumped = NOWHERE;
    body->hit = NOWHERE;
    return mp_obj_new_tuple(11, items);
}
static MP_DEFINE_CONST_FUN_OBJ_1(cw_sense_obj, cw_sense);

static int clamp(mp_obj_t value_in, int low, int high) {
    mp_int_t value;
    #if MICROPY_PY_BUILTINS_FLOAT
    if (mp_obj_is_float(value_in)) {
        value = (mp_int_t)mp_obj_get_float(value_in);
    } else
    #endif
    value = mp_obj_get_int(value_in);
    return value < low ? low : value > high ? high : (int)value;
}

static mp_obj_t cw_orders(size_t n_args, const mp_obj_t *args) {
    body_t *body = get_body(args[0]);
    (void)n_args;
    if (halted) {
        return mp_const_none;
    }
    body->speed = clamp(args[1], MIN_SPEED, MAX_SPEED);
    body->turning = clamp(args[2], -MAX_TURN, MAX_TURN);
    body->turret_turning = clamp(args[3], -MAX_TURRET_TURN, MAX_TURRET_TURN);
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(cw_orders_obj, 4, 4, cw_orders);

static mp_obj_t cw_fire(mp_obj_t n_in) {
    body_t *body = get_body(n_in);
    bullet_t *bullet;
    int slot, i, c, s;
    if (!body->alive || body->gun || halted) {
        return mp_const_false;
    }
    // The next free slot in turn, so that a slot just freed, whose bullet the host may still be drawing on its way to
    // what it hit, is used last
    for (i = 0; i < MAX_BULLETS; i++) {
        slot = (next_slot + i) % MAX_BULLETS;
        if (bullets[slot].owner < 0 && !bullets[slot].ended) {
            break;
        }
    }
    if (i == MAX_BULLETS) {
        return mp_const_false;
    }
    next_slot = (slot + 1) % MAX_BULLETS;
    c = cos16(body->turret);
    s = sin16(body->turret);
    bullet = &bullets[slot];
    bullet->owner = body - bodies;
    bullet->x16 = body->x16 + c * 9;      // from the gun's muzzle, 7 or 8 pixels out
    bullet->y16 = body->y16 - s * 9;
    bullet->dx16 = c * BULLET_SPEED;
    bullet->dy16 = -s * BULLET_SPEED;
    bullet->sx16 = bullet->x16;
    bullet->sy16 = bullet->y16;
    bullet->colour = body->colour;
    bullet->fresh = displaying;
    body->gun = RELOAD;
    body->shots++;
    return mp_const_true;
}
static MP_DEFINE_CONST_FUN_OBJ_1(cw_fire_obj, cw_fire);

// A point within RADIUS pixels of (x, y), at random, into *px and *py
static void within(int x, int y, int radius, int *px, int *py) {
    int dx, dy;
    do {
        dx = below(2 * radius + 1) - radius;
        dy = below(2 * radius + 1) - radius;
    } while (dx * dx + dy * dy > radius * radius);
    *px = x + dx;
    *py = y + dy;
}

static void bomb(int x, int y) {
    body_t *body;
    int i, dx, dy, killed = 0;
    for (i = 0; i < body_count; i++) {
        body = &bodies[i];
        dx = (body->x16 >> 4) - x;
        dy = (body->y16 >> 4) - y;
        if (body->alive && dx * dx + dy * dy <= BOMB_REACH * BOMB_REACH) {
            body->health -= BOMB_DAMAGE;
            body->hit = atan2_256(dy, -dx);     // towards the bomb's middle, from the robot's
            ministry.hit |= i == ministry.target;
            if (body->health <= 0) {
                body->health = 0;
                body->alive = 0;
                killed = 1;
            }
        }
    }
    if (displaying && blast_count < BLASTS) {
        blasts[blast_count].x = x;
        blasts[blast_count].y = y;
        blasts[blast_count].big = killed ? BLAST_WRECK : BLAST_BOMB;
        blast_count++;
    }
}

// The Ministry's tick: each robot's idleness, and the operation, if there is one, a tick on; or one begun
static void ministry_step(void) {
    body_t *body;
    int i, dx, dy, x, y, limit, worst = -1, worst_over = 0;
    for (i = 0; i < body_count; i++) {
        body = &bodies[i];
        if (!body->alive) {
            continue;
        }
        dx = (body->x16 - body->ax16) >> 4;
        dy = (body->y16 - body->ay16) >> 4;
        if (body->landed || dx * dx + dy * dy > ZONE * ZONE) {
            body->ax16 = body->x16;
            body->ay16 = body->y16;
            body->idle = 0;
            body->landed = 0;
        } else {
            body->idle++;
        }
        limit = idle_limits[body->bombed < 2 ? body->bombed : 2];
        if (body->idle - limit >= worst_over) {
            if (worst < 0 || body->idle - limit > worst_over) {
                worst = i;
                worst_over = body->idle - limit;
            }
        }
    }
    switch (ministry.phase) {
    case MINISTRY_NONE:
        if (worst >= 0) {
            body = &bodies[worst];
            ministry.phase = MINISTRY_WARNING;
            ministry.target = worst;
            ministry.x = ministry.cx = body->ax16 >> 4;
            ministry.y = ministry.cy = body->ay16 >> 4;
            ministry.ticks = WARNING_TICKS;
            ministry.hit = 0;
        }
        break;
    case MINISTRY_WARNING:
        // The crosshairs wander over the zone, then go to its middle to fire
        x = ministry.cx + below(2 * CROSS_STEP + 1) - CROSS_STEP;
        y = ministry.cy + below(2 * CROSS_STEP + 1) - CROSS_STEP;
        dx = x - ministry.x;
        dy = y - ministry.y;
        if (dx * dx + dy * dy <= CROSS_RANGE * CROSS_RANGE) {
            ministry.cx = x;
            ministry.cy = y;
        }
        if (--ministry.ticks == 0) {
            ministry.phase = MINISTRY_BOMBING;
            ministry.bombs = BOMBS;
            ministry.cx = ministry.x;
            ministry.cy = ministry.y;
            ministry.ticks = AIM_TICKS;
        }
        break;
    case MINISTRY_BOMBING:
        if (--ministry.ticks > 0) {
            break;
        }
        bomb(ministry.cx, ministry.cy);
        ministry.ticks = AIM_TICKS;
        within(ministry.x, ministry.y, CROSS_RANGE, &ministry.cx, &ministry.cy);    // the next aim
        if (--ministry.bombs == 0) {
            body = &bodies[ministry.target];
            body->bombed += ministry.hit;
            body->idle = 0;
            body->ax16 = body->x16;
            body->ay16 = body->y16;
            ministry.phase = MINISTRY_NONE;
            ministry.operations++;
        }
        break;
    }
}

static mp_obj_t cw_step(void) {
    int i, j, x16, y16, other, hit = HIT * 16;
    body_t *body;
    bullet_t *bullet;
    for (i = 0; i < body_count; i++) {
        body = &bodies[i];
        if (!body->alive) {
            continue;
        }
        if (body->gun) {
            body->gun--;
        }
        body->heading = (body->heading + body->turning) & 255;
        body->turret = (body->turret + body->turning + body->turret_turning) & 255;     // it turns with the hull
        if (body->speed) {
            x16 = body->x16 + cos16(body->heading) * body->speed;
            y16 = body->y16 - sin16(body->heading) * body->speed;
            other = blocked(i, x16, y16);
            if (other) {
                // Towards the robot it ran into, or the wall
                body->bumped = other > 0 ? atan2_256(-((bodies[other - 1].y16 - body->y16) >> 4),
                                                     (bodies[other - 1].x16 - body->x16) >> 4)
                                         : -1 - other;
            } else {
                body->x16 = x16;
                body->y16 = y16;
            }
        }
    }
    for (i = 0; i < MAX_BULLETS; i++) {
        bullet = &bullets[i];
        if (bullet->owner < 0) {
            continue;
        }
        bullet->x16 += bullet->dx16;
        bullet->y16 += bullet->dy16;
        if (!solid_at(bullet->x16, bullet->y16)) {
            for (j = 0; j < body_count; j++) {
                body = &bodies[j];
                if (body->alive && j != bullet->owner && abs(body->x16 - bullet->x16) < hit
                    && abs(body->y16 - bullet->y16) < hit) {
                    break;
                }
            }
            if (j == body_count) {
                continue;
            }
            body = &bodies[j];          // as the loop left it, which gcc can't see
            body->health -= DAMAGE;
            body->hit = (atan2_256(-bullet->dy16, bullet->dx16) + 128) & 255;      // whence the bullet came
            bodies[bullet->owner].hits++;
            bodies[bullet->owner].landed = 1;
            if (body->health <= 0) {
                body->health = 0;
                body->alive = 0;
                bodies[bullet->owner].kills++;
            }
            if (displaying && blast_count < BLASTS) {
                blasts[blast_count].x = bullet->x16 >> 4;
                blasts[blast_count].y = bullet->y16 >> 4;
                blasts[blast_count].big = body->alive ? BLAST_HIT : BLAST_WRECK;
                blast_count++;
            }
        }
        bullet->owner = -1;
        bullet->ended = displaying;
    }
    if (ministry.on && !halted) {
        ministry_step();
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_0(cw_step_obj, cw_step);

static mp_obj_t cw_halt(void) {
    int i;
    halted = 1;
    for (i = 0; i < body_count; i++) {
        bodies[i].speed = bodies[i].turning = bodies[i].turret_turning = 0;
    }
    // The Ministry stands down: its crosshairs hidden, and its siren stopped, at the next show; its operation, if it
    // had one, neither counted nor finished
    ministry.phase = MINISTRY_NONE;
    #if MICROPY_PY_SPRITES
    if (displaying) {
        check(bs_sound(BS_SOUND_TIME_UP));
    }
    #endif
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_0(cw_halt_obj, cw_halt);

static mp_obj_t cw_flying(void) {
    int i, count = blast_count;
    for (i = 0; i < MAX_BULLETS; i++) {
        count += bullets[i].owner >= 0 || bullets[i].ended;
    }
    #if MICROPY_PY_SPRITES
    count += due_count;
    #endif
    return MP_OBJ_NEW_SMALL_INT(count);
}
static MP_DEFINE_CONST_FUN_OBJ_0(cw_flying_obj, cw_flying);

static mp_obj_t cw_wind_down(void) {
    #if MICROPY_PY_SPRITES
    if (displaying) {
        check(bs_sound(BS_SOUND_WIND_DOWN));
    }
    #endif
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_0(cw_wind_down_obj, cw_wind_down);

static mp_obj_t cw_state(mp_obj_t n_in) {
    body_t *body = get_body(n_in);
    mp_obj_t items[6];
    items[0] = mp_obj_new_bool(body->alive);
    items[1] = MP_OBJ_NEW_SMALL_INT(body->health);
    items[2] = MP_OBJ_NEW_SMALL_INT(body->shots);
    items[3] = MP_OBJ_NEW_SMALL_INT(body->hits);
    items[4] = MP_OBJ_NEW_SMALL_INT(body->kills);
    items[5] = MP_OBJ_NEW_SMALL_INT(body->bombed);
    return mp_obj_new_tuple(6, items);
}
static MP_DEFINE_CONST_FUN_OBJ_1(cw_state_obj, cw_state);

static mp_obj_t cw_ministry(void) {
    return MP_OBJ_NEW_SMALL_INT(ministry.operations * 256 + ministry.phase * 16
                                + (ministry.phase ? ministry.target : 0));
}
static MP_DEFINE_CONST_FUN_OBJ_0(cw_ministry_obj, cw_ministry);

static mp_obj_t cw_alive(void) {
    int i, count = 0;
    for (i = 0; i < body_count; i++) {
        count += bodies[i].alive;
    }
    return MP_OBJ_NEW_SMALL_INT(count);
}
static MP_DEFINE_CONST_FUN_OBJ_0(cw_alive_obj, cw_alive);

#if MICROPY_PY_SPRITES
// Sparks: 8 ways round, turned by a little for each hit, out this many pixels in this many fields. A tank destroyed
// throws more, further: the crosshairs' dots too, while the Ministry has no operation to show with them, in every
// colour
#define SPARK_REACH 12
#define SPARK_FIELDS 24
#define BOMB_SPARK_REACH 24
#define BOMB_SPARK_FIELDS 48
#define WRECK_SPARK_REACH 40
#define WRECK_SPARK_FIELDS 64

static struct bs_target entries[MAX_BULLETS * 2 + BLASTS * (SPARKS + CROSS_DOTS) * 2 + CROSS_DOTS];

static int clamp_int(int value, int low, int high) {
    return value < low ? low : value > high ? high : value;
}

// An entry for bullet SLOT: to (x, y), its top left pixel, in the number of fields predicted, or at once
static struct bs_target *bullet_entry(int *count, int slot, int x, int y, int colour, int fields, int jump,
                                      int vanish) {
    struct bs_target *entry = &entries[(*count)++];
    entry->sprite = slot;
    entry->x = clamp_int(x, 0, BS_BULLET_MAX_X);
    entry->y = clamp_int(y, 0, BS_BULLET_MAX_Y);
    entry->hull = entry->turret = 0;
    entry->colour = colour;
    entry->fields = fields;
    entry->hidden = 0;
    entry->jump = jump;
    entry->vanish = vanish;
    return entry;
}

// The scores, if a robot's health changed, or NOW: as of a tick before, when the shell that changed it gets there,
// unless NOW
static void send_scores(int now) {
    int health[MAX_BODIES], i, changed = 0;
    for (i = 0; i < body_count; i++) {
        health[i] = now ? bodies[i].health : bodies[i].shown_health;
        changed |= health[i] != sent_health[i];
        sent_health[i] = health[i];
        bodies[i].shown_health = bodies[i].health;
    }
    if (changed || now) {
        check(bs_scores(health, body_count));
    }
}

static void send_places(int flags, int jump) {
    struct bs_target targets[BS_SPRITES];
    bullet_t *bullet;
    blast_t *blast;
    int i, k, count, sparks, reach, fields, turn, x, y, wreck, sound = -1;

    // The robots, a dead one shown until the bullet that killed it gets there
    for (i = 0; i < body_count; i++) {
        targets[i].sprite = i;
        targets[i].x = (bodies[i].x16 >> 4) - BS_WINDOW / 2;     // the tank's window, its middle on the body's
        targets[i].y = (bodies[i].y16 >> 4) - BS_WINDOW / 2;
        targets[i].hull = (bodies[i].heading >> 2) & 63;
        targets[i].turret = (bodies[i].turret >> 2) & 63;
        targets[i].colour = 0;
        targets[i].fields = 0;
        targets[i].hidden = !bodies[i].visible;
        targets[i].jump = jump;
        targets[i].vanish = 0;
        bodies[i].visible = bodies[i].alive;
    }
    count = body_count;
    if (jump) {
        // A new round: the tanks of an earlier round with more robots hidden, or the host would go on drawing them
        // where they were
        for (i = body_count; i < BS_SPRITES; i++, count++) {
            targets[count].sprite = i;
            targets[count].x = targets[count].y = 0;
            targets[count].hull = targets[count].turret = 0;
            targets[count].colour = targets[count].fields = 0;
            targets[count].hidden = 1;
            targets[count].jump = 1;
            targets[count].vanish = 0;
        }
    }
    check(bs_target(targets, count, flags));

    // The bullets: one fired goes first to where it was fired from; one that stopped, to where it stopped, to vanish
    count = 0;
    for (i = 0; i < MAX_BULLETS; i++) {
        bullet = &bullets[i];
        if (bullet->fresh) {
            bullet_entry(&count, i, (bullet->sx16 >> 4) - 1, (bullet->sy16 >> 4) - 1, bullet->colour, 1, 1, 0);
            bullet->fresh = 0;
            sound = sound > BS_SOUND_SHOT ? sound : BS_SOUND_SHOT;
        }
        if (bullet->owner >= 0 || bullet->ended) {
            bullet_entry(&count, i, (bullet->x16 >> 4) - 1, (bullet->y16 >> 4) - 1, bullet->colour, 0, 0,
                         bullet->ended);
            bullet->ended = 0;
        }
    }

    // The sparks of last tick's hits, now that their bullets are there: each put at the hit, then flying out to
    // vanish
    for (i = 0; i < due_count; i++) {
        blast = &due_blasts[i];
        wreck = blast->big == BLAST_WRECK;
        sparks = wreck && ministry.phase == MINISTRY_NONE && shown_phase == MINISTRY_NONE
            ? SPARKS + CROSS_DOTS : SPARKS;
        reach = wreck ? WRECK_SPARK_REACH : blast->big ? BOMB_SPARK_REACH : SPARK_REACH;
        fields = wreck ? WRECK_SPARK_FIELDS : blast->big ? BOMB_SPARK_FIELDS : SPARK_FIELDS;
        turn = (blast->x * 7 + blast->y * 13) & 31;
        k = wreck ? BS_SOUND_WRECK : blast->big ? BS_SOUND_BOOM : BS_SOUND_HIT;
        sound = sound > k ? sound : k;
        for (k = 0; k < sparks; k++) {
            int heading = turn + k * 256 / sparks;
            int distance = reach - (k % 3) * reach / 4;
            int colour = wreck ? 1 + k % 3 : k % 2 ? 1 : 2;
            int slot;
            if (k < SPARKS) {
                slot = MAX_BULLETS + next_spark;
                next_spark = (next_spark + 1) % SPARKS;
            } else {
                slot = MAX_BULLETS + SPARKS + k - SPARKS;     // a crosshair's dot
            }
            x = blast->x - 1;
            y = blast->y - 1;
            bullet_entry(&count, slot, x, y, colour, 1, 1, 0);
            bullet_entry(&count, slot, x + cos16(heading) * distance / 16, y - sin16(heading) * distance / 16,
                         colour, k < SPARKS ? fields : fields - (k % 4) * 8, 0, 1);
        }
    }
    // The Ministry's crosshairs: hovering while it warns, in two colours by turns; then still, flashing on and off
    // before each shot; hidden between operations
    if (ministry.phase != MINISTRY_NONE || shown_phase != MINISTRY_NONE) {
        flash = !flash;
        for (k = 0; k < CROSS_DOTS; k++) {
            struct bs_target *entry = bullet_entry(&count, MAX_BULLETS + SPARKS + k,
                                                   ministry.cx + cross_dots[k][0] - 1,
                                                   ministry.cy + cross_dots[k][1] - 1, flash ? 3 : 2, 0,
                                                   shown_phase == MINISTRY_NONE, 0);
            entry->hidden = ministry.phase == MINISTRY_NONE
                || (ministry.phase == MINISTRY_BOMBING && ministry.ticks <= AIM_FLASH && flash);
        }
    }
    if (ministry.phase != shown_phase) {
        if (ministry.phase == MINISTRY_WARNING) {
            check(bs_sound(BS_SOUND_SIREN));
        } else if (shown_phase == MINISTRY_WARNING) {
            check(bs_sound(BS_SOUND_SIREN_OFF));
        }
        shown_phase = ministry.phase;
    }
    for (i = 0; i < blast_count; i++) {
        due_blasts[i] = blasts[i];
    }
    due_count = blast_count;
    blast_count = 0;
    if (count) {
        check(bs_bullets(entries, count, 0));
    }
    // And the tick's weightiest sound: a tank destroyed, a bomb, a hit, or a shot, as they are drawn
    if (sound >= 0) {
        check(bs_sound(sound));
    }
}
#endif

static mp_obj_t cw_display(size_t n_args, const mp_obj_t *args) {
    mp_obj_t on_in = args[0];
    #if MICROPY_PY_SPRITES
    struct bs_status status;
    int i;
    displaying = mp_obj_is_true(on_in);
    if (!displaying) {
        send_scores(1);     // as they are at the end
        check(bs_clock(-1));
    } else {
        for (i = 0; i < body_count; i++) {
            sent_health[i] = -1;
        }
        send_places(0, 1);
        check(bs_status(&status));
        last_field = status.fields;
        i = n_args > 1 ? mp_obj_get_int(args[1]) : 0;
        i = i < 0 ? 0 : i > BS_CLOCK_MAX ? BS_CLOCK_MAX : i;
        fields_left = i * 50L;
        check(bs_clock(i));     // which makes the host forget the scores it drew: a new round
        send_scores(1);
    }
    #else
    if (mp_obj_is_true(on_in)) {
        mp_raise_ValueError(MP_ERROR_TEXT("built without sprites"));
    }
    #endif
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(cw_display_obj, 1, 2, cw_display);

static mp_obj_t cw_show(void) {
    #if MICROPY_PY_SPRITES
    struct bs_status status;
    if (!displaying) {
        return mp_const_true;
    }
    do {
        check(bs_status(&status));
    } while (((status.fields - last_field) & 0xffff) < MIN_FIELDS);
    fields_left -= (status.fields - last_field) & 0xffff;
    last_field = status.fields;
    send_places(BS_TICK, 0);
    send_scores(0);
    return mp_obj_new_bool(fields_left > 0);
    #else
    return mp_const_true;
    #endif
}
static MP_DEFINE_CONST_FUN_OBJ_0(cw_show_obj, cw_show);

static const mp_rom_map_elem_t cwengine_module_globals_table[] = {
    { MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR_cwengine) },
    { MP_ROM_QSTR(MP_QSTR_reset), MP_ROM_PTR(&cw_reset_obj) },
    { MP_ROM_QSTR(MP_QSTR_add), MP_ROM_PTR(&cw_add_obj) },
    { MP_ROM_QSTR(MP_QSTR_sense), MP_ROM_PTR(&cw_sense_obj) },
    { MP_ROM_QSTR(MP_QSTR_fault_line), MP_ROM_PTR(&cw_fault_line_obj) },
    { MP_ROM_QSTR(MP_QSTR_parse_arena), MP_ROM_PTR(&cw_parse_arena_obj) },
    { MP_ROM_QSTR(MP_QSTR_sin), MP_ROM_PTR(&cw_sin_obj) },
    { MP_ROM_QSTR(MP_QSTR_cos), MP_ROM_PTR(&cw_cos_obj) },
    { MP_ROM_QSTR(MP_QSTR_atan2), MP_ROM_PTR(&cw_atan2_obj) },
    { MP_ROM_QSTR(MP_QSTR_angle), MP_ROM_PTR(&cw_angle_obj) },
    { MP_ROM_QSTR(MP_QSTR_orders), MP_ROM_PTR(&cw_orders_obj) },
    { MP_ROM_QSTR(MP_QSTR_fire), MP_ROM_PTR(&cw_fire_obj) },
    { MP_ROM_QSTR(MP_QSTR_step), MP_ROM_PTR(&cw_step_obj) },
    { MP_ROM_QSTR(MP_QSTR_state), MP_ROM_PTR(&cw_state_obj) },
    { MP_ROM_QSTR(MP_QSTR_alive), MP_ROM_PTR(&cw_alive_obj) },
    { MP_ROM_QSTR(MP_QSTR_halt), MP_ROM_PTR(&cw_halt_obj) },
    { MP_ROM_QSTR(MP_QSTR_flying), MP_ROM_PTR(&cw_flying_obj) },
    { MP_ROM_QSTR(MP_QSTR_wind_down), MP_ROM_PTR(&cw_wind_down_obj) },
    { MP_ROM_QSTR(MP_QSTR_ministry), MP_ROM_PTR(&cw_ministry_obj) },
    { MP_ROM_QSTR(MP_QSTR_display), MP_ROM_PTR(&cw_display_obj) },
    { MP_ROM_QSTR(MP_QSTR_show), MP_ROM_PTR(&cw_show_obj) },
    { MP_ROM_QSTR(MP_QSTR_arena_vdu), MP_ROM_PTR(&cw_arena_vdu_obj) },
    { MP_ROM_QSTR(MP_QSTR_thumbnail_vdu), MP_ROM_PTR(&cw_thumbnail_vdu_obj) },
    { MP_ROM_QSTR(MP_QSTR_COLS), MP_ROM_INT(COLS) },
    { MP_ROM_QSTR(MP_QSTR_ROWS), MP_ROM_INT(ROWS) },
    { MP_ROM_QSTR(MP_QSTR_CELL), MP_ROM_INT(CELL) },
};
static MP_DEFINE_CONST_DICT(cwengine_module_globals, cwengine_module_globals_table);

const mp_obj_module_t cwengine_module = {
    .base = { &mp_type_module },
    .globals = (mp_obj_dict_t *)&cwengine_module_globals,
};

MP_REGISTER_MODULE(MP_QSTR_cwengine, cwengine_module);
