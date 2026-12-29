# The game's modules, frozen into micropy as bytecode by MicroPython's build:
#     make ... USER_C_MODULES=~/Code/class-warfare/cmodules FROZEN_MANIFEST=~/Code/class-warfare/manifest.py
# They then live in the program, not the heap, and nothing reads them from the disc. classwar.py stays a file,
# classwar-mpy, which imports them: frozen it would be found as the file classwar-mpy first, which is itself.
# The source edition's own modules still win, as sys.path puts the script's directory before .frozen.
freeze(".", ("cwcommon.py", "cwrobot.py", "cwgame.py", "cwscreen.py"))
