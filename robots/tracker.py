# Tracker: turns its turret to the nearest robot it sees and closes in, its
# hull following the turret, firing when the target is dead ahead of the
# gun; when it sees nothing, it sweeps its turret round looking. It leaves a
# zone the Ministry of Engagement threatens to bomb, at right angles to the
# way to the crosshairs, round the edge.

class Tracker(Robot):
    def think(self):
        if self.threatened:
            x, y, radius, ticks = self.warning
            out = atan2(y - self.y, self.x - x)
            if self.ahead < 20 or self.bumped is not None:
                self.turn_rate = 8
            else:
                off = angle(out + 32 - self.heading)
                self.turn_rate = max(-8, min(8, off))
            self.speed = 3
            self.turret_turn_rate = 12
        elif self.targets:
            distance, bearing = self.targets[0]
            # the turret is measured from the hull: the hull turns towards
            # it, and the turret back as far, and on to the target
            self.turn_rate = max(-8, min(8, self.turret))
            self.turret_turn_rate = bearing - self.turn_rate
            self.speed = 2 if distance > 40 else 0
            if -4 <= bearing <= 4:
                self.fire()
        else:
            self.turret_turn_rate = 12
            self.turn_rate = 0 if self.ahead > 24 else 8
            self.speed = 1 if self.ahead > 24 else 0
