$ . Class Warfare: the cover while MicroPython starts, then the game, choosing robots from robots.
$ . Type classwar in the game's directory: set dir adfs::0.$.ClassWar
$ . setup-vdu is MODE 1, the cover's colours, no cursor, and the VDU drivers off (VDU 21), so that Panos's words
$ . don't write over the cover; the game turns them on again. star load puts the cover into the BBC Micro's
$ . screen memory, at FFFF3000: the host's, not the 32016's.
$ copy setup-vdu -to rawvdu:
$ star load _scr.splash FFFF3000
$ micropy classwar-mpy
