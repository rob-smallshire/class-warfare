# Class Warfare's engine, as a MicroPython user C module: make USER_C_MODULES=.../class-warfare/cmodules
CWENGINE_MOD_DIRPATH := $(USERMOD_DIR)
SRC_USERMOD_C += $(CWENGINE_MOD_DIRPATH)/cwengine.c
