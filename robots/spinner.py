# Spinner: turns on the spot, and fires at anything its radar sees.

class Spinner(Robot):
    def think(self):
        self.speed = 0
        self.turning = 8
        if self.seen:
            self.fire()
