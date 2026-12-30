# Class Warfare's engine, as a MicroPython user C module: make USER_C_MODULES=.../class-warfare/cmodules
CWENGINE_MOD_DIRPATH := $(USERMOD_DIR)
SRC_USERMOD_C += $(CWENGINE_MOD_DIRPATH)/cwengine.c
# Python's use of the C stack checked, here and on Panos: a robot that recurses without end gets a RecursionError,
# and is put out of the round like any robot that goes wrong, rather than overrunning the stack and the game with it
CFLAGS_USERMOD += -DMICROPY_STACK_CHECK=1
