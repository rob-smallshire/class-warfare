/* Class Warfare's tanks: up to six tanks, each a hull and a turret turning apart to any of 64 angles, and bullets,
 * drawn by the host on the shadow MODE 1 screen of a B+, a Master 128, or a Model B with the Integra-B board.
 *
 * On the B+ the drawing code runs in its private RAM, whose code at &A000-&AFFF is the only code, besides the MOS's,
 * that reaches the shadow screen. On the Master and the Integra-B it runs in a sideways RAM bank, and switches the
 * screen in and out itself (host/sprites.asm). The tanks' shapes (src/tank_shapes.c, made by tools/tank-shapes.py)
 * go in the host's memory at &3000, free while the shadow screen is shown. Put the host in MODE 129 (VDU 22,129) before bs_open,
 * and call bs_screen again after anything that moves the screen: a change of mode, or text scrolling the whole
 * screen (a text window, VDU 28, scrolls in software and leaves the rest alone). A change to a mode that isn't a
 * shadow mode overwrites the shapes: call bs_open again after coming back.
 *
 * A tank is drawn in a window of 16 by 16 pixels, turning about the window's middle; its x and y are the window's
 * top left pixel, x from 0 to BS_MAX_X and y, the screen line from the top, from 0 to BS_MAX_Y. Its angles are in
 * 64ths of a turn, anticlockwise from east (0) through north (16). bs_tank gives each its design, 0 or 1, and its
 * colours: the ink it is drawn in, and the contrast that rings its turret.
 *
 * After bs_start the host moves them on its own: each vertical sync it moves every tank a step towards the target
 * bs_target last gave it, turning its hull and its turret the short way round, and redraws what changed, each when
 * the video beam won't reach it meanwhile, so tanks never flicker. The 32016 then only says where each tank should
 * be, and in how many fields, whenever it likes; the host's display goes on at 25 frames a second however slowly the
 * 32016 sends. The host also counts the fields between ticks (bs_target calls with BS_TICK) and predicts the next
 * interval: a target given 0 fields takes that.
 *
 * Functions that can fail return a negative BH_E... or BS_E... code. */

#ifndef BEEBSPRITES_H
#define BEEBSPRITES_H

#include "beebhost.h"

#define BS_ENOSHADOW -10    /* not a B+, a Master 128 or a Model B with the Integra-B: no shadow screen */
#define BS_ERANGE -11       /* a tank, bullet, design, angle, colour or place out of range */
#define BS_ENOBANK -12      /* no sideways RAM bank free for the music */
#define BS_ENOROOM -13      /* on the Master or the Integra-B, no sideways RAM bank free for the drawing code */
#define BS_ENOFONT -14      /* on the Master, its font not where MOS 3.20 and 3.50 keep it */

#define BS_MODEL_BPLUS 0     /* bs_model's answers */
#define BS_MODEL_MASTER 1
#define BS_MODEL_INTEGRA 2

#define BS_SPRITES 6         /* the tanks */
#define BS_DESIGNS 2
#define BS_ANGLES 64
#define BS_WINDOW 16
#define BS_MAX_X 300
#define BS_MAX_Y 240
#define BS_BULLETS 44        /* the game's: 24 shells, 8 sparks, 12 for the Ministry's crosshair */
#define BS_BULLET_MAX_X 318   /* bullets are 2 by 2 pixels */
#define BS_BULLET_MAX_Y 254

#define BS_TICK 1           /* bs_target: these targets begin a new tick of the simulation */

struct bs_target {
    int sprite;             /* the tank, 0 to BS_SPRITES - 1, or the bullet, 0 to BS_BULLETS - 1 */
    int x, y;               /* where to be: the tank's window's top left, or the bullet's */
    int hull, turret;       /* a tank's angles to turn to, 0 to 63 */
    int colour;             /* a bullet's colour, 0 to 3 */
    int fields;             /* fields to get there in, 1 to 255; 0 for the number predicted */
    int hidden;             /* not zero to take it off the screen */
    int jump;               /* not zero to put it there at once */
    int vanish;             /* not zero to take it off the screen when it gets there */
};

struct bs_status {
    unsigned fields;        /* vertical syncs counted, modulo 65536 */
    int skipped;            /* fields skipped because a call was drawing, modulo 256 */
    int overruns;           /* frames late because the last one's drawing went on, modulo 256 */
    int predicted;          /* the predicted fields between ticks, in sixteenths */
    int last_interval;      /* the fields between the last two ticks, at most 255 */
    int field_time;         /* how long the last frame's moving and drawing took, in 256 us units (78 a field) */
    int field_longest;      /* and the longest */
    int deferred;           /* redraws left to the next field for want of time, modulo 256 */
    long clock;             /* the host's clock, in centiseconds, at the moment of the counts (low 32 bits) */
};

/* The host's model, BS_MODEL_..., which decides where the drawing code goes; or a negative code. */
int bs_model(void);

/* Put the drawing code in the host (see bs_model), and the shapes in main memory, and set up for the screen as it
 * is now. 0, or a negative code. */
int bs_open(void);

/* Set up for the screen as it is now, and forget the tanks drawn: call after the screen has moved, or been
 * cleared. 0, or a negative code. */
int bs_screen(void);

/* TANK's design, 0 or 1, and its colours, 0 to 3: its ink, and its contrast. 0, or a negative code. */
int bs_tank(int tank, int design, int ink, int contrast);

/* Start the host moving and drawing the sprites on its own at each vertical sync, with panos-beeb-host's
 * bh_vsync_start. bs_stop, which also runs at exit, stops it, and leaves the sprites where they are. 0, or a
 * negative code. */
int bs_start(void);
void bs_stop(void);

/* Redraw the moving tanks every FIELDS vertical syncs: 1 (50 frames a second, time to redraw about 3 tanks), 2 (25,
 * time for 6; the default) or 3. 0, or a negative code. */
int bs_rate(int fields);

/* Give COUNT tanks their targets. FLAGS: BS_TICK if they begin a tick of the simulation, which the host counts the
 * fields between: give it once a tick, on the first call if a tick takes more than one. 0, or a negative code. */
int bs_target(const struct bs_target *targets, int count, int flags);

/* Give COUNT bullets their targets, as bs_target does tanks: the same structure, with sprite the bullet's number,
 * 0 to BS_BULLETS - 1, and colour its colour. A bullet is a dot of 2 by 2 pixels, x from 0 to BS_BULLET_MAX_X and y
 * from 0 to BS_BULLET_MAX_Y, drawn over the tanks. Bullets fired with bs_fire cost the host less. One that flies
 * until it hits something can be given its last target with vanish set. */
int bs_bullets(const struct bs_target *bullets, int count, int flags);

/* A shot: a bullet fired from (x, y), moving on by (dx, dy) sixteenths of a pixel each field, with no more said,
 * until bs_bullets gives it a target or hides it, or it leaves the area that bs_area sets. Cheap for the host:
 * a shot needs no division, and the bullet needs nothing more sent while it flies. */
struct bs_shot {
    int bullet;             /* 0 to BS_BULLETS - 1 */
    int x, y;
    int colour;             /* 0 to 3 */
    long dx, dy;            /* -32768 to 32767 sixteenths a field */
};

/* Fire COUNT bullets. 0, or a negative code. */
int bs_fire(const struct bs_shot *shots, int count);

/* Where bullets may fly, as the inclusive limits of their top left pixel; a bullet that leaves is hidden. The whole
 * screen to begin with. 0, or a negative code. */
int bs_area(int left, int top, int right, int bottom);

/* The scores, drawn by the host at the right of the screen and kept there: each tank's health, 0 to 100, as a bar
 * 48 pixels long in its ink in text row 5 + 4 * tank, columns 34 to 39, with an x in column 39 of the row above once
 * it is 0. Only what changed is drawn. 0, or a negative code. */
int bs_scores(const int *health, int count);

/* The clock, in row 30, columns 33 to 38, as MMmSSs: set to SECONDS, 0 to BS_CLOCK_MAX, and drawn, then counted
 * down by the host's fields, 50 a second, to 0m00s, and drawn as it changes at each bs_target call with BS_TICK.
 * SECONDS negative: the clock stopped, as it is. Setting it starts a round: the host forgets the scores and clock it
 * drew, and draws them all again, from the next bs_scores. 0, or a negative code. */
#define BS_CLOCK_MAX (99 * 60 + 59)
int bs_clock(int seconds);

/* An arena's picture, put into the screen while the sprites are stopped, for them to keep under them: the 256 by 256
 * pixels of text columns 0 to 31, as BS_PICTURE_BYTES of MODE 1's screen memory in the order of the screen, each text
 * row's 512 bytes in turn (8 bytes down each character cell, then the next cell along). OPERATIONS make them:
 *   1 to &7F, then that many bytes           the bytes
 *   &81 to &FF, then a byte                  the byte, &01 to &7F times
 * 0, or a negative code. */
#define BS_PICTURE_ROW 512
#define BS_PICTURE_BYTES (32 * BS_PICTURE_ROW)
#define BS_SCREEN 0x3000
#define BS_SCREEN_ROW 640
int bs_picture(const unsigned char *operations, unsigned length);
/* The same in pieces, split anywhere: MORE 0 for the first, 1 for each after it */
int bs_picture_part(const unsigned char *operations, unsigned length, int more);

/* A sound, by the host: BS_SOUND_SHOT, BS_SOUND_HIT or BS_SOUND_BOOM (a bomb), its own effects on the noise
 * channel; or BS_SOUND_WRECK, a tank destroyed, a roar falling from a crash to a rumble, white noise clocked by tone
 * channel 2, which nothing cuts short. One that would cut a weightier one short, still playing, is not played.
 * BS_SOUND_QUIET silences everything, the siren and the tones too (bs_stop sends it). 0, or a negative code. */
#define BS_SOUND_SHOT 0
#define BS_SOUND_HIT 1
#define BS_SOUND_BOOM 2
#define BS_SOUND_QUIET 3
#define BS_SOUND_OFF 4     /* all sound off, and what is playing stopped */
#define BS_SOUND_ON 5      /* all sound on again, as it is to begin with */
#define BS_SOUND_SIREN 6   /* the alarm, pips coming faster and higher on tone channel 0, until... */
#define BS_SOUND_SIREN_OFF 7   /* ...this */
#define BS_SOUND_WRECK 8
#define BS_SOUND_TIME_UP 9     /* the time up: a buzzer, on tone channels 0 and 1, the siren stopped */
#define BS_SOUND_WIND_DOWN 10  /* the round winding down: a chord falling and fading, on the same channels */
int bs_sound(int sound);

/* Text in the panel at the right, drawn by the host as it draws the scores, without the MOS: WORDS, LENGTH
 * characters, 32 to 126, from text column COLUMN, 32 to 39, of ROW, 0 to 31, in COLOUR, 0 to 3, on black; any past
 * column 39 left out. At most BS_TEXT_MAX characters. 0, or a negative code. */
#define BS_TEXT_MAX 8
int bs_text(int column, int row, int colour, const char *words, int length);

/* VDU CODES, LENGTH of them, through the host's own OSWRCH: several times faster than the second processor's, as
 * fewer and larger transfers cross the Tube. 0, or a BH_E... code. */
int bs_vdu(const unsigned char *codes, unsigned length);

/* Music for the Music 5000, a sideways RAM feature: a bank's image (tools/make-music.py: the player and a piece,
 * from &8000) written to the highest sideways RAM bank that holds no ROM, and ticked at each vertical sync, before
 * the tanks are drawn, while bs_start has the host drawing them. bs_music_bank says which bank, or BS_ENOBANK if
 * there is none. bs_music_load writes DATA, LENGTH bytes, to the bank at &8000 + OFFSET, a part of the image at a
 * time if need be, the first (OFFSET 0) stopping any music playing first; bs_music_play
 * starts its piece from the beginning (after bs_start), and bs_music_stop silences it and stops its ticks (bs_stop
 * does too). A Music 5000 can't be asked if it is there: without one, the music plays to nothing. 0, or a negative
 * code. */
int bs_music_bank(void);
int bs_music_load(const unsigned char *data, unsigned length, unsigned offset);
int bs_music_play(void);
int bs_music_stop(void);

/* The host's counts. 0, or a negative code. */
int bs_status(struct bs_status *status);

/* Forget the tanks and bullets drawn, without drawing anything: as after clearing the screen. Each is dropped, as if it
 * had never had a target, until it is given its next. 0, or a negative code. */
int bs_forget(void);

/* The sum of the bytes of the screen from FIRST to just before END, modulo 65536: a way to tell that it is as it
 * was. Both are addresses in the screen, &3000 to &8000, rounded down to a page. A negative code if not. */
long bs_checksum(unsigned first, unsigned end);

#endif
