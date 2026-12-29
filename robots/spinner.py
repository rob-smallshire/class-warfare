# Spinner: sits still, spins its turret, and fires at anything its radar
# sees; until the Ministry of Engagement threatens to bomb it, when it drives
# straight off, turning at walls.

class Spinner(Robot):
    def think(self):
        if self.threatened:
            self.speed = 3
            walled = self.ahead < 20 or self.bumped is not None
            self.turn_rate = 8 if walled else 0
        else:
            self.speed = 0
            self.turn_rate = 0
        self.turret_turn_rate = 12
        if self.targets:
            self.fire()
