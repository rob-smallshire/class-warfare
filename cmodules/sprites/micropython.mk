# sprites, Class Warfare's sprites drawn by the host's 6502, as a MicroPython user C module: built only for Panos,
# with panos-beeb-host's library for reaching the host (BEEB_HOST_DIRPATH, ../panos-beeb-host beside this project
# by default).
#
#   make VARIANT=float USER_C_MODULES=.../class-warfare/cmodules BUILD=build-panos-classwar
ifeq ($(TARGET),panos)
SPRITES_MOD_DIRPATH := $(USERMOD_DIR)
CLASSWAR_DIRPATH := $(abspath $(SPRITES_MOD_DIRPATH)/../..)
BEEB_HOST_DIRPATH ?= $(abspath $(CLASSWAR_DIRPATH)/../panos-beeb-host)
SRC_USERMOD_C += $(SPRITES_MOD_DIRPATH)/modsprites.c
SRC_USERMOD_LIB_C += $(CLASSWAR_DIRPATH)/src/beebsprites.c $(CLASSWAR_DIRPATH)/src/sprites_code.c $(CLASSWAR_DIRPATH)/src/tank_shapes.c
SRC_USERMOD_LIB_C += $(addprefix $(BEEB_HOST_DIRPATH)/src/,beebhost.c core_code.c survey_code.c vsync_code.c)
CFLAGS_USERMOD += -I$(CLASSWAR_DIRPATH)/include -I$(CLASSWAR_DIRPATH)/src
CFLAGS_USERMOD += -I$(BEEB_HOST_DIRPATH)/include -I$(BEEB_HOST_DIRPATH)/src -DMICROPY_PY_SPRITES=1
# A heap of 512 KB at most, not all Panos can spare: a collection sweeps all the heap that has been used, so on a
# 4 MB machine one could take 25 s; the game needs less than 360 KB, all a 1 MB machine has
CFLAGS_USERMOD += -DMICROPY_HEAP_MOST=524288
endif
