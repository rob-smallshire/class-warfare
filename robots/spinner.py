# Spinner: sits still, spins its turret, and fires at anything its radar
# sees; until the Ministry of Engagement threatens to bomb it, when it drives
# off.

class Spinner(Robot):
    def think(self):
        if self.threatened():
            self.escape()
        else:
            self.speed = 0
            self.turning = 0
        self.turret_turning = 12
        if self.targets:
            self.fire()
