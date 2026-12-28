/* Bullets fired, as the game fires them: bs_fire with a step a field, flying on by themselves with no targets, over
 * a black screen. Checks that the screen changes while they fly (they are drawn), and that it is as it was once
 * they have left the area. The picture at the end shows a second volley in flight. */

#include <panos.h>
#include <stdio.h>

#include "beebsprites.h"

#define SCREEN_START 0x3000
#define SCREEN_END (0x3000 + 25 * 640)     /* above the text window */

static int failures;

static void check(int good, const char *what) {
    printf("%s %s\n", good ? "ok  " : "FAIL", what);
    if (!good) {
        failures++;
    }
}

static unsigned fields_now(void) {
    struct bs_status status;
    bs_status(&status);
    return status.fields;
}

static void wait_fields(unsigned n) {
    unsigned start = fields_now();
    while (fields_now() - start < n) {
    }
}

static void volley(struct bs_shot *shots, int y) {
    int i;
    for (i = 0; i < 4; i++) {
        shots[i].bullet = i;
        shots[i].x = 60;
        shots[i].y = y + i * 20;
        shots[i].colour = 1 + i % 3;
        shots[i].dx = 2 + i * 4;    /* sixteenths a field: an eighth of a pixel to about a pixel */
        shots[i].dy = (i - 2) * 3;
    }
}

int main(void) {
    struct bs_shot shots[4];
    long before, during, after;
    FILE *vdu;

    check(bh_open() == 0, "bh_open");
    vdu = fopen("rawvdu:", "w");
    fputc(22, vdu);
    fputc(129, vdu);
    fputc(28, vdu);             /* a text window at the bottom, so that the test's output doesn't scroll the screen */
    fputc(0, vdu);
    fputc(31, vdu);
    fputc(39, vdu);
    fputc(28, vdu);
    fflush(vdu);
    check(bs_open() == 0, "bs_open");
    check(bs_area(8, 8, 246, 190) == 0, "bs_area");
    before = bs_checksum(SCREEN_START, SCREEN_END);
    check(bs_start() == 0, "bs_start");
    volley(shots, 80);
    check(bs_fire(shots, 4) == 0, "bs_fire");
    wait_fields(100);
    during = bs_checksum(SCREEN_START, SCREEN_END);
    printf("     checksum before &%04lX, with the bullets flying &%04lX\n", before, during);
    check(during != before, "the bullets are on the screen");
    wait_fields(2000);           /* the slowest, an eighth of a pixel a field, crosses 190 pixels in 1,520 */
    after = bs_checksum(SCREEN_START, SCREEN_END);
    printf("     after they leave &%04lX\n", after);
    check(after == before, "the screen as it was once they have left");
    volley(shots, 40);
    check(bs_fire(shots, 4) == 0, "bs_fire, for the picture");
    wait_fields(60);
    bs_stop();
    printf("%s: %d failures\n", failures ? "FAIL" : "ok", failures);
    return failures != 0;
}
