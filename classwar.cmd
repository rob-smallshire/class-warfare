$ . Class Warfare: the cover while MicroPython starts, then the game, choosing robots from robots.
$ . Type classwar in the game's directory: set dir adfs::0.$.ClassWar
$ . setup-vdu is MODE 1, the cover's colours, no cursor, and the VDU drivers off (VDU 21), so that Panos's words
$ . don't write over the cover; the game turns them on again. star load puts the cover into the BBC Micro's
$ . screen memory, at FFFF3000: the host's, not the 32016's.
$ . Robots' files, -py, have no DFS letter in Panos's own table (in !Panos), so Panos can't save robot-py to a
$ . floppy, dfs::0, without one: k, one of the letters Acorn leaves to users, makes it k.robot there.
$ .Set File$dfs:-py k.-
$ copy setup-vdu -to rawvdu:
$ star load _scr.splash FFFF3000
$ micropy classwar-mpy
