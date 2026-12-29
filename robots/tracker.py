# Tracker: turns its turret to the nearest robot it sees and closes in, its
# hull following the turret, firing when the target is dead ahead of the
# gun; when it sees nothing, it sweeps its turret round looking. It leaves a
# zone the Ministry of Engagement threatens to bomb.

class Tracker(Robot):
    def think(self):
        if self.threatened():
            self.escape()
        elif self.targets:
            distance, bearing = self.targets[0]
            # the turret, from the hull
            offset = ((self.turret - self.heading + 128) & 255) - 128
            self.turning = offset
            self.turret_turning = bearing - self.turning
            self.speed = 2 if distance > 40 else 0
            if -4 <= bearing <= 4:
                self.fire()
        else:
            self.turret_turning = 12
            self.turning = 0 if self.ahead > 24 else 8
            self.speed = 1 if self.ahead > 24 else 0
