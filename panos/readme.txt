CLASS WARFARE @VERSION@: robots, written as Python classes, fight it out.

In the game's directory (set dir adfs::0.$.ClassWar), type:
   classwar
then choose the robots with UP, DOWN and SPACE, the arena with LEFT and
RIGHT, and RETURN to fight. L and T set up a league or a tournament, Q turns
the sound off and on, and ESCAPE goes back to Panos.

The robots are in the directory robots: robots.tracker-py and the rest. To
make your own, copy one, and edit it:
   copy robots.spinner-py -to robots.mine-py
   edit robots.mine-py
Change the class's name, which is the robot's. In the editor F5 saves (type
the name, robots.mine-py, and RETURN), SHIFT-F3 and then y quits, and
SHIFT-ESCAPE helps.

From the command line, two robots in Eastern Bloc for two minutes:
   micropy classwar-mpy +a bloc +m 2 robots.hawk-py robots.mine-py
+L plays a league and +K a tournament of every robot; +V gives the version.

What a robot knows and does, a tutorial and much more are at
   https://github.com/rob-smallshire/class-warfare
licence-txt has the licences.
