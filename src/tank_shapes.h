/* Made by tools/tank-shapes.py: don't edit. The tanks' shapes, for host/sprites.asm, to be loaded at
 * TANK_SHAPES_BASE in the host's main memory. */

#ifndef TANK_SHAPES_H
#define TANK_SHAPES_H

#define TANK_SHAPES_BASE 0x3000
#define TANK_SHAPES_LENGTH 5740
#define TANK_DESIGNS 2

extern const unsigned char tank_shapes[5740];

#endif
