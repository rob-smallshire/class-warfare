/* Class Warfare's tanks: the 32016's side, on panos-beeb-host's library. See include/beebsprites.h, and host/sprites.asm
 * for the host's. */

#include <stdlib.h>
#include <string.h>

#include "beebsprites.h"
#include "sprites_code.h"
#include "tank_shapes.h"

#define CODE SPRITES_CODE_BASE
#define CALL_INIT (CODE + 0)
#define CALL_TANK (CODE + 3)
#define CALL_FORGET (CODE + 6)
#define CALL_CHECKSUM (CODE + 9)
#define CALL_TARGETS (CODE + 12)
#define CALL_FIELD (CODE + 15)     /* called at each vertical sync */
#define CALL_STATUS (CODE + 18)
#define CALL_RATE (CODE + 21)
#define CALL_FIRE (CODE + 24)
#define CALL_AREA (CODE + 27)
#define CALL_SCORES (CODE + 30)
#define CALL_CLOCK (CODE + 33)
#define CALL_PICTURE (CODE + 36)
#define CALL_SOUND (CODE + 39)
#define CALL_TEXT (CODE + 42)
#define CALL_VDU (CODE + 50)
#define TABLES 45           /* where in the code the line tables' addresses are */
#define FIRE_ENTRIES 15

#define TARGET_ENTRIES 20   /* the most entries a targets call carries */
#define TARGET_BYTES 6
#define TARGETS_TICK 0x80
#define TARGETS_BULLETS 0x40
#define TARGETS_BANK 0x20   /* bullets 32 and up, sent as their numbers less 32 */
#define BANK 32

#define SCREEN_START 0x0350 /* the MOS's VDU variable: the screen's top left */
#define SCREEN_LOW 0x3000   /* MODE 1's screen, &3000-&7FFF */
#define SCREEN_HIGH 0x8000

static int open_now;
static int started;
static int music_bank = -2;                    /* -2 not looked for yet; -1 none */
static int music_loaded, music_playing;
static unsigned line_lo_address, line_hi_address;

static const unsigned char colour_bytes[4] = { 0x00, 0x0f, 0xf0, 0xff };

static unsigned table(int offset) {
    return sprites_code[offset] | sprites_code[offset + 1] << 8;
}

int bs_open(void) {
    long banks;
    int status;
    unsigned char none[1];

    if (open_now) {
        return 0;
    }
    banks = bh_ram_banks();
    if (banks < 0) {
        return (int)banks;
    }
    if (!(banks & BH_PRIVATE_RAM)) {
        return BS_ENOPRIVATE;
    }
    line_lo_address = table(TABLES);
    line_hi_address = table(TABLES + 2);
    status = bh_write_bank(BH_BANK_PRIVATE, CODE, sprites_code, SPRITES_CODE_LENGTH);
    if (status == 0) {
        status = bh_write(TANK_SHAPES_BASE, tank_shapes, TANK_SHAPES_LENGTH);
    }
    if (status == 0) {
        status = bh_call_bank(BH_BANK_PRIVATE, CALL_INIT, none, 0, 0);
    }
    if (status == 0) {
        open_now = 1;
        status = bs_screen();
    }
    return status;
}

int bs_screen(void) {
    unsigned char low[256], high[256];
    unsigned start, address;
    int y, status;

    start = bh_peek(SCREEN_START) | bh_peek(SCREEN_START + 1) << 8;
    for (y = 0; y < 256; y++) {
        address = start + (y >> 3) * 640 + (y & 7);
        if (address >= SCREEN_HIGH) {
            address -= SCREEN_HIGH - SCREEN_LOW;
        }
        low[y] = address & 0xff;
        high[y] = address >> 8;
    }
    status = bh_write_bank(BH_BANK_PRIVATE, line_lo_address, low, 256);
    if (status == 0) {
        status = bh_write_bank(BH_BANK_PRIVATE, line_hi_address, high, 256);
    }
    if (status == 0) {
        status = bs_forget();
    }
    return status;
}

int bs_forget(void) {
    unsigned char none[1];
    return bh_call_bank(BH_BANK_PRIVATE, CALL_FORGET, none, 0, 0);
}

int bs_tank(int tank, int design, int ink, int contrast) {
    unsigned char p[4];
    if (tank < 0 || tank >= BS_SPRITES || design < 0 || design >= BS_DESIGNS || ink < 0 || ink > 3 || contrast < 0
        || contrast > 3) {
        return BS_ERANGE;
    }
    p[0] = tank;
    p[1] = design;
    p[2] = colour_bytes[ink];
    p[3] = colour_bytes[contrast];
    return bh_call_bank(BH_BANK_PRIVATE, CALL_TANK, p, 4, 0);
}

long bs_checksum(unsigned first, unsigned end) {
    unsigned char p[2];
    int status;
    if (first < SCREEN_LOW || end > SCREEN_HIGH || first >= end) {
        return BS_ERANGE;
    }
    p[0] = first >> 8;
    p[1] = end >> 8;
    status = bh_call_bank(BH_BANK_PRIVATE, CALL_CHECKSUM, p, 2, 2);
    if (status < 0) {
        return status;
    }
    return p[0] | (long)p[1] << 8;
}

int bs_start(void) {
    int status;

    if (started) {
        return 0;
    }
    status = bs_open();
    if (status == 0) {
        status = bh_vsync_start(BH_BANK_PRIVATE, CALL_FIELD);   /* which also stops at exit */
    }
    if (status < 0) {
        return status;
    }
    started = 1;
    return 0;
}

void bs_stop(void) {
    if (!started) {
        return;
    }
    bs_music_stop();
    started = 0;
    bh_vsync_stop();
    bs_sound(BS_SOUND_QUIET);   /* whatever is still sounding, silent */
}

/* Send targets for tanks, or for bullets */
static int send_targets(const struct bs_target *targets, int count, int flags, int bullets) {
    const struct bs_target *target;
    unsigned char p[1 + TARGET_ENTRIES * TARGET_BYTES];
    unsigned char *entry;
    int i, j, n, status, first;

    for (i = 0; i < count; i++) {
        target = &targets[i];
        if (target->sprite < 0 || target->sprite >= (bullets ? BS_BULLETS : BS_SPRITES) || target->fields < 0
            || target->fields > 255
            || (bullets ? target->colour < 0 || target->colour > 3
                        : target->hull < 0 || target->hull >= BS_ANGLES || target->turret < 0
                          || target->turret >= BS_ANGLES)
            || (!target->hidden && (target->x < 0 || target->x > (bullets ? BS_BULLET_MAX_X : BS_MAX_X)
                                    || target->y < 0 || target->y > (bullets ? BS_BULLET_MAX_Y : BS_MAX_Y)))) {
            return BS_ERANGE;
        }
    }
    first = 1;
    for (i = 0; i < count || first; i += n) {
        /* A call's entries all from one bank of bullets: a run of them, below BANK or from it */
        int bank = i < count && bullets && targets[i].sprite >= BANK;
        n = count - i < TARGET_ENTRIES ? count - i : TARGET_ENTRIES;
        for (j = 1; j < n; j++) {
            if (bullets && (targets[i + j].sprite >= BANK) != bank) {
                n = j;
                break;
            }
        }
        p[0] = n | ((flags & BS_TICK) && first ? TARGETS_TICK : 0) | (bullets ? TARGETS_BULLETS : 0)
            | (bank ? TARGETS_BANK : 0);
        for (j = 0; j < n; j++) {
            target = &targets[i + j];
            entry = p + 1 + j * TARGET_BYTES;
            entry[0] = (target->sprite & (BANK - 1)) | (target->x & 0x100 ? 0x80 : 0) | (target->hidden ? 0x40 : 0)
                | (target->jump ? 0x20 : 0);
            entry[1] = target->x & 0xff;
            entry[2] = target->y;
            entry[3] = (bullets ? target->colour : target->hull) | (target->vanish ? 0x80 : 0);
            entry[4] = bullets ? 0 : target->turret;
            entry[5] = target->fields;
        }
        status = bh_call_bank(BH_BANK_PRIVATE, CALL_TARGETS, p, 1 + n * TARGET_BYTES, 0);
        if (status < 0) {
            return status;
        }
        first = 0;
    }
    return 0;
}

int bs_target(const struct bs_target *targets, int count, int flags) {
    return send_targets(targets, count, flags, 0);
}

int bs_bullets(const struct bs_target *bullets, int count, int flags) {
    return send_targets(bullets, count, flags, 1);
}

int bs_fire(const struct bs_shot *shots, int count) {
    const struct bs_shot *shot;
    unsigned char p[1 + FIRE_ENTRIES * 8];
    int i, j, n, status;

    for (i = 0; i < count; i++) {
        shot = &shots[i];
        if (shot->bullet < 0 || shot->bullet >= BS_BULLETS || shot->colour < 0 || shot->colour > 3
            || shot->x < 0 || shot->x > BS_BULLET_MAX_X || shot->y < 0 || shot->y > BS_BULLET_MAX_Y
            || shot->dx < -32768L || shot->dx > 32767L || shot->dy < -32768L || shot->dy > 32767L) {
            return BS_ERANGE;
        }
    }
    for (i = 0; i < count; i += n) {
        n = count - i < FIRE_ENTRIES ? count - i : FIRE_ENTRIES;
        p[0] = n;
        for (j = 0; j < n; j++) {
            shot = &shots[i + j];
            p[1 + j * 8] = shot->bullet | (shot->x & 0x100 ? 0x80 : 0);
            p[2 + j * 8] = shot->x & 0xff;
            p[3 + j * 8] = shot->y;
            p[4 + j * 8] = shot->colour;
            p[5 + j * 8] = shot->dx & 0xff;
            p[6 + j * 8] = (shot->dx >> 8) & 0xff;
            p[7 + j * 8] = shot->dy & 0xff;
            p[8 + j * 8] = (shot->dy >> 8) & 0xff;
        }
        status = bh_call_bank(BH_BANK_PRIVATE, CALL_FIRE, p, 1 + n * 8, 0);
        if (status < 0) {
            return status;
        }
    }
    return 0;
}

int bs_area(int left, int top, int right, int bottom) {
    unsigned char p[8];
    long edge[4];
    int i;
    if (left < 0 || right > BS_BULLET_MAX_X || left > right || top < 0 || bottom > BS_BULLET_MAX_Y || top > bottom) {
        return BS_ERANGE;
    }
    edge[0] = left * 16L;
    edge[1] = top * 16L;
    edge[2] = right * 16L;
    edge[3] = bottom * 16L;
    for (i = 0; i < 4; i++) {
        p[i * 2] = edge[i] & 0xff;
        p[i * 2 + 1] = (edge[i] >> 8) & 0xff;
    }
    return bh_call_bank(BH_BANK_PRIVATE, CALL_AREA, p, 8, 0);
}

int bs_scores(const int *health, int count) {
    unsigned char p[1 + BS_SPRITES];
    int i;
    if (count < 0 || count > BS_SPRITES) {
        return BS_ERANGE;
    }
    p[0] = count;
    for (i = 0; i < count; i++) {
        if (health[i] < 0 || health[i] > 100) {
            return BS_ERANGE;
        }
        p[1 + i] = health[i];
    }
    return bh_call_bank(BH_BANK_PRIVATE, CALL_SCORES, p, 1 + count, 0);
}

static int bcd(int n) {
    return (n / 10) << 4 | n % 10;
}

int bs_clock(int seconds) {
    unsigned char p[2];
    if (seconds < 0) {
        p[0] = p[1] = 0xff;
    } else if (seconds > BS_CLOCK_MAX) {
        return BS_ERANGE;
    } else {
        p[0] = bcd(seconds / 60);
        p[1] = bcd(seconds % 60);
    }
    return bh_call_bank(BH_BANK_PRIVATE, CALL_CLOCK, p, 2, 0);
}

/* The arena's picture: operations (see beebsprites.h), in pieces, packed into calls of the host's picture, each at most
 * BH_CALL_MAX bytes and starting at the address it writes; an operation is split where it would cross the end of a
 * text row's 512 bytes, as the next row is 640 bytes on in the screen, and where a piece ends. */
static unsigned char picture_block[BH_CALL_MAX];
static int picture_length;
static unsigned picture_offset, picture_n;     /* bytes of the picture done; and left of the operation */
static int picture_state;                      /* 0 an operation next, 1 a fill's byte, 2 a copy's bytes */

static int picture_flush(void) {
    int status = 0;
    if (picture_length > 0) {
        picture_block[picture_length++] = 0;
        status = bh_call_bank(BH_BANK_PRIVATE, CALL_PICTURE, picture_block, picture_length, 0);
    }
    picture_length = 0;
    return status;
}

static void picture_address(void) {
    unsigned offset = picture_offset;
    unsigned address = BS_SCREEN + (offset / BS_PICTURE_ROW) * BS_SCREEN_ROW + offset % BS_PICTURE_ROW;
    picture_block[picture_length++] = 0x80;
    picture_block[picture_length++] = address & 0xff;
    picture_block[picture_length++] = address >> 8;
}

/* Room for N more bytes of operations, and the 0 that ends them: a new call if need be, which starts at the address */
static int picture_room(int n) {
    int status = 0;
    if (picture_length > 0 && picture_length + n + 1 > BH_CALL_MAX) {
        status = picture_flush();
    }
    if (picture_length == 0) {
        picture_address();
    }
    return status;
}

/* After K more bytes: at the start of a text row, the address again, in this call or (as it starts) the next */
static int picture_advance(unsigned k) {
    picture_offset += k;
    picture_n -= k;
    if (picture_offset % BS_PICTURE_ROW == 0 && picture_offset < BS_PICTURE_BYTES && picture_length > 0) {
        if (picture_length + 3 + 1 > BH_CALL_MAX) {
            return picture_flush();
        }
        picture_address();
    }
    return 0;
}

int bs_picture_part(const unsigned char *operations, unsigned length, int more) {
    unsigned i = 0;
    int status = 0;
    if (!more) {
        picture_offset = picture_n = 0;
        picture_state = 0;
        picture_length = 0;
    }
    while (status == 0 && i < length) {
        if (picture_state == 0) {
            unsigned code = operations[i++];
            picture_n = code & 0x7f;
            if (picture_n == 0 || picture_offset + picture_n > BS_PICTURE_BYTES) {
                return BS_ERANGE;
            }
            picture_state = code > 0x80 ? 1 : 2;
        } else if (picture_state == 1) {
            unsigned char byte = operations[i++];
            while (status == 0 && picture_n > 0) {
                unsigned room = BS_PICTURE_ROW - picture_offset % BS_PICTURE_ROW;
                unsigned k = picture_n < room ? picture_n : room;
                status = picture_room(2);
                picture_block[picture_length++] = 0x80 | k;
                picture_block[picture_length++] = byte;
                if (status == 0) {
                    status = picture_advance(k);
                }
            }
            picture_state = 0;
        } else {
            unsigned room = BS_PICTURE_ROW - picture_offset % BS_PICTURE_ROW;
            unsigned k = picture_n < room ? picture_n : room, space;
            k = k < length - i ? k : length - i;
            status = picture_room(2);
            space = BH_CALL_MAX - 2 - picture_length;
            k = k < space ? k : space;
            picture_block[picture_length++] = k;
            memcpy(picture_block + picture_length, operations + i, k);
            picture_length += k;
            i += k;
            if (status == 0) {
                status = picture_advance(k);
            }
            if (picture_n == 0) {
                picture_state = 0;
            }
        }
    }
    if (status == 0) {
        status = picture_flush();
    }
    return status;
}

int bs_sound(int sound) {
    unsigned char block[1];
    if (sound < 0 || sound > BS_SOUND_WIND_DOWN) {
        return BS_ERANGE;
    }
    block[0] = sound;
    return bh_call_bank(BH_BANK_PRIVATE, CALL_SOUND, block, 1, 0);
}

int bs_text(int column, int row, int colour, const char *words, int length) {
    unsigned char block[4 + BS_TEXT_MAX];
    int i;
    if (column < 32 || column > 39 || row < 0 || row > 31 || colour < 0 || colour > 3 || length < 0
        || length > BS_TEXT_MAX) {
        return BS_ERANGE;
    }
    block[0] = column;
    block[1] = row;
    block[2] = colour;
    block[3] = length;
    for (i = 0; i < length; i++) {
        block[4 + i] = words[i];
    }
    return bh_call_bank(BH_BANK_PRIVATE, CALL_TEXT, block, 4 + length, 0);
}

int bs_vdu(const unsigned char *codes, unsigned length) {
    unsigned char block[BH_CALL_MAX];
    while (length > 0) {
        unsigned n = length < BH_CALL_MAX - 1 ? length : BH_CALL_MAX - 1;
        int status;
        block[0] = n;
        memcpy(block + 1, codes, n);
        status = bh_call_bank(BH_BANK_PRIVATE, CALL_VDU, block, n + 1, 0);
        if (status) {
            return status;
        }
        codes += n;
        length -= n;
    }
    return 0;
}

int bs_picture(const unsigned char *operations, unsigned length) {
    return bs_picture_part(operations, length, 0);
}

int bs_rate(int fields) {
    unsigned char p[1];
    if (fields < 1 || fields > 3) {
        return BS_ERANGE;
    }
    p[0] = fields;
    return bh_call_bank(BH_BANK_PRIVATE, CALL_RATE, p, 1, 0);
}

int bs_status(struct bs_status *status) {
    unsigned char p[15];
    int result = bh_call_bank(BH_BANK_PRIVATE, CALL_STATUS, p, 0, 15);
    if (result < 0) {
        return result;
    }
    status->fields = p[0] | p[1] << 8;
    status->skipped = p[2];
    status->overruns = p[3];
    status->predicted = p[4] | p[5] << 8;
    status->last_interval = p[6];
    status->field_time = p[7];
    status->field_longest = p[8];
    status->deferred = p[9];
    status->clock = p[10] | (long)p[11] << 8 | (long)p[12] << 16 | (long)p[13] << 24;
    return 0;
}

/* Music: tools/make-music.py's bank, its entries */
#define MUSIC_VSYNC 0x801C
#define MUSIC_BEGIN 0x801F
#define MUSIC_STOP 0x8022
#define MUSIC_BANK_SIZE 0x4000

int bs_music_bank(void) {
    long banks;
    int bank;

    if (music_bank == -2) {
        music_bank = -1;
        banks = bh_ram_banks();
        if (banks < 0) {
            music_bank = -2;
            return (int)banks;
        }
        for (bank = 15; bank >= 0; bank--) {
            if ((banks & (1L << bank)) && bh_bank_has_rom(bank) == 0) {
                music_bank = bank;
                break;
            }
        }
    }
    return music_bank >= 0 ? music_bank : BS_ENOBANK;
}

int bs_music_load(const unsigned char *data, unsigned length, unsigned offset) {
    int status;

    if (offset > MUSIC_BANK_SIZE || length > MUSIC_BANK_SIZE - offset) {
        return BS_ERANGE;
    }
    status = bs_music_bank();
    if (status < 0) {
        return status;
    }
    status = offset == 0 ? bs_music_stop() : 0;
    if (status == 0) {
        music_loaded = 0;
        status = bh_write_bank(music_bank, 0x8000 + offset, data, length);
    }
    if (status == 0) {
        music_loaded = 1;
    }
    return status;
}

int bs_music_play(void) {
    unsigned char none[1];
    int status;

    if (!music_loaded || !started) {
        return 0;
    }
    status = bh_call_bank(music_bank, MUSIC_BEGIN, none, 0, 0);
    if (status == 0) {
        status = bh_vsync_first(music_bank, MUSIC_VSYNC);
    }
    if (status == 0) {
        music_playing = 1;
    }
    return status;
}

int bs_music_stop(void) {
    unsigned char none[1];
    int status = 0;

    if (!music_playing) {
        return 0;
    }
    music_playing = 0;
    if (started) {
        status = bh_vsync_first(BH_BANK_NONE, 0);
    }
    if (status == 0) {
        status = bh_call_bank(music_bank, MUSIC_STOP, none, 0, 0);
    }
    return status;
}
