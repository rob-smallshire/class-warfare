# Spinner: sits still, spins its turret, and fires at anything its radar sees.

class Spinner(Robot):
    def think(self):
        self.speed = 0
        self.turret_turning = 12
        if self.seen:
            self.fire()
