// sprites: tanks and bullets drawn by the host's 6502, from Class Warfare's library (src/beebsprites.c,
// host/sprites.asm), as a MicroPython user C module, built only for Panos. It needs a B+, for its private RAM, in the
// shadow MODE 1 (beeb.mode(129)).
//
//   sprites.open()                              put the drawing code and the tanks' shapes in the host
//   sprites.screen()                            after anything that moves the screen: a mode change, or scrolling
//   sprites.tank(n, design, ink, contrast)      tank n, 0 to 5: its design, 0 or 1, and its colours, 0 to 3
//   sprites.start(), sprites.stop()             the host moving and drawing them at each vertical sync, and not
//   sprites.rate(fields)                        a frame every 1, 2 (the default) or 3 fields
//   sprites.target(moves, tick=False)           moves: (tank, x, y, hull, turret[, fields[, flags]]) each: x and y
//                                               the top left of its 16-pixel window, hull and turret its angles,
//                                               0 to 63 anticlockwise from east; fields 0 (the default) for the
//                                               number predicted; tick if these begin a tick of the simulation
//   sprites.bullets(moves)                      for bullets 0 to 23: (bullet, x, y, colour[, fields[, flags]]) each
//   sprites.fire(shots)                         shots: (bullet, x, y, colour, dx, dy) each, dx and dy in sixteenths
//                                               of a pixel a field; the bullet flies on until stopped or it leaves
//   sprites.area(left, top, right, bottom)      where bullets may fly
//   sprites.sound(on)                           all sound on or off: shots, hits, explosions and the engines,
//                                               which the host plays by itself (on to begin with)
//   sprites.picture(data, more=False)           an arena's picture into text columns 0 to 31, while stopped: data
//                                               as the picture files of tools/make-arena.py, run-length coded, in
//                                               pieces split anywhere, more True for each after the first
//   sprites.text(column, row, colour, words)    words, up to 8 characters, in the panel at the right, columns 32 to 39,
//                                               drawn by the host as it draws the scores
//   sprites.vdu(codes)                          VDU codes, bytes, through the host's own OSWRCH: faster than beeb.vdu
//   sprites.music(data, offset=0)               music for the Music 5000, a bank's image (tools/make-music.py), into
//                                               a free sideways RAM bank, in pieces if need be, data at offset in it,
//                                               the first (offset 0) stopping any playing: False if there is no bank
//                                               free, and nothing done
//   sprites.music_play(on)                      its piece played from the beginning, while started, or stopped
//   sprites.status() -> (fields, skipped, late, predicted, last_interval, frame_time, longest, deferred, clock)
//   sprites.forget()                            after clearing the screen: nothing is drawn now, or moving
//   sprites.HIDDEN, sprites.JUMP, sprites.VANISH   flags for a move: take it off, put it there at once, take it
//                                               off when it gets there
//
// A sequence of moves is sent to the host in one call: give a tick's moves together. Range errors raise
// ValueError; failures to reach the host, OSError.

#include "py/runtime.h"
#include "py/objstr.h"

#include <string.h>

#if defined(__panos__) && MICROPY_PY_SPRITES

#include "beebsprites.h"

#define FLAG_HIDDEN 1
#define FLAG_JUMP 2
#define FLAG_VANISH 4

static void check(int status) {
    if (status == BS_ERANGE) {
        mp_raise_ValueError(MP_ERROR_TEXT("out of range"));
    }
    if (status == BS_ENOBANK) {
        mp_raise_msg(&mp_type_OSError, MP_ERROR_TEXT("no sideways RAM bank free"));
    }
    if (status == BS_ENOSHADOW) {
        mp_raise_msg(&mp_type_OSError, MP_ERROR_TEXT("needs a B+, a Master 128, or a B with the Integra-B"));
    }
    if (status == BS_ENOROOM) {
        mp_raise_msg(&mp_type_OSError, MP_ERROR_TEXT("no sideways RAM bank free for the tanks"));
    }
    if (status == BS_ENOFONT) {
        mp_raise_msg(&mp_type_OSError, MP_ERROR_TEXT("the Master's font not found"));
    }
    if (status < 0) {
        mp_raise_OSError(-status);
    }
}

static mp_obj_t sprites_open(void) {
    check(bh_open());
    check(bs_open());
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_0(sprites_open_obj, sprites_open);

/* The host: "B+", "Master 128" or "Integra-B" */
static mp_obj_t sprites_model(void) {
    static const char *const names[] = { "B+", "Master 128", "Integra-B" };
    int model;
    check(bh_open());
    model = bs_model();
    check(model);
    return mp_obj_new_str(names[model], strlen(names[model]));
}
static MP_DEFINE_CONST_FUN_OBJ_0(sprites_model_obj, sprites_model);

static mp_obj_t sprites_screen(void) {
    check(bs_screen());
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_0(sprites_screen_obj, sprites_screen);

static mp_obj_t sprites_forget(void) {
    check(bs_forget());
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_0(sprites_forget_obj, sprites_forget);

static mp_obj_t sprites_tank(size_t n_args, const mp_obj_t *args) {
    (void)n_args;
    check(bs_tank(mp_obj_get_int(args[0]), mp_obj_get_int(args[1]), mp_obj_get_int(args[2]),
                  mp_obj_get_int(args[3])));
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(sprites_tank_obj, 4, 4, sprites_tank);

static mp_obj_t sprites_start(void) {
    check(bs_start());
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_0(sprites_start_obj, sprites_start);

static mp_obj_t sprites_stop(void) {
    bs_stop();
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_0(sprites_stop_obj, sprites_stop);

static mp_obj_t sprites_rate(mp_obj_t fields_in) {
    check(bs_rate(mp_obj_get_int(fields_in)));
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_1(sprites_rate_obj, sprites_rate);

// Moves from a sequence of tuples, sent in batches as large as the library takes at once: a tank's (tank, x, y,
// hull, turret[, fields[, flags]]), a bullet's (bullet, x, y, colour[, fields[, flags]])
#define BATCH BS_BULLETS
static int send_moves(mp_obj_t moves_in, int flags, int bullets) {
    static struct bs_target batch[BATCH];
    mp_obj_t iterable = mp_getiter(moves_in, NULL);
    mp_obj_t item;
    size_t n;
    mp_obj_t *fields;
    int count = 0, first = 1, move_flags, at;
    struct bs_target *target;
    while ((item = mp_iternext(iterable)) != MP_OBJ_STOP_ITERATION) {
        mp_obj_get_array(item, &n, &fields);
        at = bullets ? 4 : 5;
        if (n < (size_t)at || n > (size_t)at + 2) {
            mp_raise_ValueError(bullets ? MP_ERROR_TEXT("a bullet's move is (bullet, x, y, colour[, fields[, flags]])")
                                : MP_ERROR_TEXT("a tank's move is (tank, x, y, hull, turret[, fields[, flags]])"));
        }
        target = &batch[count];
        target->sprite = mp_obj_get_int(fields[0]);
        target->x = mp_obj_get_int(fields[1]);
        target->y = mp_obj_get_int(fields[2]);
        target->hull = target->turret = target->colour = 0;
        if (bullets) {
            target->colour = mp_obj_get_int(fields[3]);
        } else {
            target->hull = mp_obj_get_int(fields[3]);
            target->turret = mp_obj_get_int(fields[4]);
        }
        target->fields = n > (size_t)at ? mp_obj_get_int(fields[at]) : 0;
        move_flags = n > (size_t)at + 1 ? mp_obj_get_int(fields[at + 1]) : 0;
        target->hidden = (move_flags & FLAG_HIDDEN) != 0;
        target->jump = (move_flags & FLAG_JUMP) != 0;
        target->vanish = (move_flags & FLAG_VANISH) != 0;
        if (++count == BATCH) {
            check(bullets ? bs_bullets(batch, count, 0) : bs_target(batch, count, first ? flags : 0));
            count = 0;
            first = 0;
        }
    }
    if (count > 0 || first) {
        check(bullets ? bs_bullets(batch, count, 0) : bs_target(batch, count, first ? flags : 0));
    }
    return 0;
}

static mp_obj_t sprites_target(size_t n_args, const mp_obj_t *pos_args, mp_map_t *kw_args) {
    enum { ARG_moves, ARG_tick };
    static const mp_arg_t allowed_args[] = {
        { MP_QSTR_moves, MP_ARG_REQUIRED | MP_ARG_OBJ, {.u_obj = MP_OBJ_NULL} },
        { MP_QSTR_tick, MP_ARG_BOOL, {.u_bool = false} },
    };
    mp_arg_val_t args[MP_ARRAY_SIZE(allowed_args)];
    mp_arg_parse_all(n_args, pos_args, kw_args, MP_ARRAY_SIZE(allowed_args), allowed_args, args);
    send_moves(args[ARG_moves].u_obj, args[ARG_tick].u_bool ? BS_TICK : 0, 0);
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_KW(sprites_target_obj, 1, sprites_target);

static mp_obj_t sprites_bullets(mp_obj_t moves_in) {
    send_moves(moves_in, 0, 1);
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_1(sprites_bullets_obj, sprites_bullets);

#define FIRE_BATCH 15
static mp_obj_t sprites_fire(mp_obj_t shots_in) {
    static struct bs_shot batch[FIRE_BATCH];
    mp_obj_t iterable = mp_getiter(shots_in, NULL);
    mp_obj_t item;
    size_t n;
    mp_obj_t *fields;
    int count = 0;
    struct bs_shot *shot;
    while ((item = mp_iternext(iterable)) != MP_OBJ_STOP_ITERATION) {
        mp_obj_get_array(item, &n, &fields);
        if (n != 6) {
            mp_raise_ValueError(MP_ERROR_TEXT("a shot is (bullet, x, y, colour, dx, dy)"));
        }
        shot = &batch[count];
        shot->bullet = mp_obj_get_int(fields[0]);
        shot->x = mp_obj_get_int(fields[1]);
        shot->y = mp_obj_get_int(fields[2]);
        shot->colour = mp_obj_get_int(fields[3]);
        shot->dx = mp_obj_get_int(fields[4]);
        shot->dy = mp_obj_get_int(fields[5]);
        if (++count == FIRE_BATCH) {
            check(bs_fire(batch, count));
            count = 0;
        }
    }
    if (count > 0) {
        check(bs_fire(batch, count));
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_1(sprites_fire_obj, sprites_fire);

static mp_obj_t sprites_area(size_t n_args, const mp_obj_t *args) {
    (void)n_args;
    check(bs_area(mp_obj_get_int(args[0]), mp_obj_get_int(args[1]), mp_obj_get_int(args[2]),
                  mp_obj_get_int(args[3])));
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(sprites_area_obj, 4, 4, sprites_area);

static mp_obj_t sprites_sound(mp_obj_t on_in) {
    check(bs_sound(mp_obj_is_true(on_in) ? BS_SOUND_ON : BS_SOUND_OFF));
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_1(sprites_sound_obj, sprites_sound);

static mp_obj_t sprites_text(size_t n_args, const mp_obj_t *args) {
    size_t length;
    const char *words = mp_obj_str_get_data(args[3], &length);
    (void)n_args;
    check(bs_text(mp_obj_get_int(args[0]), mp_obj_get_int(args[1]), mp_obj_get_int(args[2]), words,
                  length > BS_TEXT_MAX ? BS_TEXT_MAX : (int)length));
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(sprites_text_obj, 4, 4, sprites_text);

static mp_obj_t sprites_vdu(mp_obj_t codes_in) {
    mp_buffer_info_t info;
    mp_get_buffer_raise(codes_in, &info, MP_BUFFER_READ);
    check(bs_vdu(info.buf, info.len));
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_1(sprites_vdu_obj, sprites_vdu);

static mp_obj_t sprites_picture(size_t n_args, const mp_obj_t *args) {
    mp_buffer_info_t info;
    mp_get_buffer_raise(args[0], &info, MP_BUFFER_READ);
    check(bs_picture_part(info.buf, info.len, n_args > 1 && mp_obj_is_true(args[1])));
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(sprites_picture_obj, 1, 2, sprites_picture);

static mp_obj_t sprites_music(size_t n_args, const mp_obj_t *args) {
    mp_buffer_info_t info;
    mp_get_buffer_raise(args[0], &info, MP_BUFFER_READ);
    if (bs_music_bank() == BS_ENOBANK) {
        return mp_const_false;
    }
    check(bs_music_load(info.buf, info.len, n_args > 1 ? mp_obj_get_int(args[1]) : 0));
    return mp_const_true;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(sprites_music_obj, 1, 2, sprites_music);

static mp_obj_t sprites_music_play(mp_obj_t on_in) {
    check(mp_obj_is_true(on_in) ? bs_music_play() : bs_music_stop());
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_1(sprites_music_play_obj, sprites_music_play);

static mp_obj_t sprites_status(void) {
    struct bs_status status;
    mp_obj_t items[9];
    check(bs_status(&status));
    items[0] = mp_obj_new_int(status.fields);
    items[1] = mp_obj_new_int(status.skipped);
    items[2] = mp_obj_new_int(status.overruns);
    items[3] = mp_obj_new_int(status.predicted);
    items[4] = mp_obj_new_int(status.last_interval);
    items[5] = mp_obj_new_int(status.field_time);
    items[6] = mp_obj_new_int(status.field_longest);
    items[7] = mp_obj_new_int(status.deferred);
    items[8] = mp_obj_new_int(status.clock);
    return mp_obj_new_tuple(9, items);
}
static MP_DEFINE_CONST_FUN_OBJ_0(sprites_status_obj, sprites_status);

static const mp_rom_map_elem_t sprites_module_globals_table[] = {
    { MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR_sprites) },
    { MP_ROM_QSTR(MP_QSTR_open), MP_ROM_PTR(&sprites_open_obj) },
    { MP_ROM_QSTR(MP_QSTR_screen), MP_ROM_PTR(&sprites_screen_obj) },
    { MP_ROM_QSTR(MP_QSTR_model), MP_ROM_PTR(&sprites_model_obj) },
    { MP_ROM_QSTR(MP_QSTR_forget), MP_ROM_PTR(&sprites_forget_obj) },
    { MP_ROM_QSTR(MP_QSTR_tank), MP_ROM_PTR(&sprites_tank_obj) },
    { MP_ROM_QSTR(MP_QSTR_start), MP_ROM_PTR(&sprites_start_obj) },
    { MP_ROM_QSTR(MP_QSTR_stop), MP_ROM_PTR(&sprites_stop_obj) },
    { MP_ROM_QSTR(MP_QSTR_rate), MP_ROM_PTR(&sprites_rate_obj) },
    { MP_ROM_QSTR(MP_QSTR_target), MP_ROM_PTR(&sprites_target_obj) },
    { MP_ROM_QSTR(MP_QSTR_bullets), MP_ROM_PTR(&sprites_bullets_obj) },
    { MP_ROM_QSTR(MP_QSTR_fire), MP_ROM_PTR(&sprites_fire_obj) },
    { MP_ROM_QSTR(MP_QSTR_area), MP_ROM_PTR(&sprites_area_obj) },
    { MP_ROM_QSTR(MP_QSTR_status), MP_ROM_PTR(&sprites_status_obj) },
    { MP_ROM_QSTR(MP_QSTR_picture), MP_ROM_PTR(&sprites_picture_obj) },
    { MP_ROM_QSTR(MP_QSTR_sound), MP_ROM_PTR(&sprites_sound_obj) },
    { MP_ROM_QSTR(MP_QSTR_text), MP_ROM_PTR(&sprites_text_obj) },
    { MP_ROM_QSTR(MP_QSTR_vdu), MP_ROM_PTR(&sprites_vdu_obj) },
    { MP_ROM_QSTR(MP_QSTR_music), MP_ROM_PTR(&sprites_music_obj) },
    { MP_ROM_QSTR(MP_QSTR_music_play), MP_ROM_PTR(&sprites_music_play_obj) },
    { MP_ROM_QSTR(MP_QSTR_HIDDEN), MP_ROM_INT(FLAG_HIDDEN) },
    { MP_ROM_QSTR(MP_QSTR_JUMP), MP_ROM_INT(FLAG_JUMP) },
    { MP_ROM_QSTR(MP_QSTR_VANISH), MP_ROM_INT(FLAG_VANISH) },
    { MP_ROM_QSTR(MP_QSTR_SPRITES), MP_ROM_INT(BS_SPRITES) },
    { MP_ROM_QSTR(MP_QSTR_BULLETS), MP_ROM_INT(BS_BULLETS) },
    { MP_ROM_QSTR(MP_QSTR_DESIGNS), MP_ROM_INT(BS_DESIGNS) },
    { MP_ROM_QSTR(MP_QSTR_ANGLES), MP_ROM_INT(BS_ANGLES) },
};
static MP_DEFINE_CONST_DICT(sprites_module_globals, sprites_module_globals_table);

const mp_obj_module_t sprites_module = {
    .base = { &mp_type_module },
    .globals = (mp_obj_dict_t *)&sprites_module_globals,
};

MP_REGISTER_MODULE(MP_QSTR_sprites, sprites_module);

#endif
