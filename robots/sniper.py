# Sniper: keeps still, sweeping its gun slowly back and forth, and fires only at a robot almost exactly ahead.
# When hit, it moves away.

class Sniper(Robot):
    def __init__(self):
        self.sweep = 3
        self.start = None

    def think(self):
        if self.start is None:
            self.start = self.heading
        self.speed = 0
        if self.hurt:
            self.speed = 2
        if self.seen:
            distance, bearing = self.seen[0]
            self.turning = bearing
            if -2 <= bearing <= 2:
                self.fire()
            return
        offset = ((self.heading - self.start + 128) & 255) - 128
        if offset > 40:
            self.sweep = -3
        elif offset < -40:
            self.sweep = 3
        self.turning = self.sweep
