# Sniper: keeps still, sweeping its turret slowly back and forth, and fires
# only at a robot almost exactly ahead of the gun. When hit, it moves away;
# and it leaves when the Ministry of Engagement threatens to bomb it.

class Sniper(Robot):
    def __init__(self):
        self.sweep = 3
        self.start = None

    def think(self):
        if self.start is None:
            self.start = self.turret
        if self.threatened():
            self.escape()
            return
        self.turning = 0
        self.speed = 2 if self.hurt else 0
        if self.targets:
            distance, bearing = self.targets[0]
            self.turret_turning = bearing
            if -2 <= bearing <= 2:
                self.fire()
            return
        offset = ((self.turret - self.start + 128) & 255) - 128
        if offset > 40:
            self.sweep = -3
        elif offset < -40:
            self.sweep = 3
        self.turret_turning = self.sweep
