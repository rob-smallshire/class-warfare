# Sniper: keeps still, sweeping its turret slowly back and forth across the
# way its hull faces, and fires only at a robot almost exactly ahead of the
# gun. When hit, it drives off at right angles to the shot; and it leaves
# when the Ministry of Engagement threatens to bomb it, straight away from
# the crosshairs.

class Sniper(Robot):
    def __init__(self):
        self.sweep = 3

    def think(self):
        self.turn_rate = 0
        self.speed = 0
        if self.threatened:
            x, y, radius, ticks = self.warning
            # the way from the crosshairs to here, north positive
            self.drive(atan2(y - self.y, self.x - x))
        elif self.hit is not None:
            self.drive(self.heading + self.hit + 64)
        if self.targets:
            distance, bearing = self.targets[0]
            self.turret_turn_rate = bearing
            if -2 <= bearing <= 2:
                self.fire()
            return
        # the turret is measured from the hull: 0 is straight ahead
        if self.turret > 40:
            self.sweep = -3
        elif self.turret < -40:
            self.sweep = 3
        self.turret_turn_rate = self.sweep

    def drive(self, way):
        if self.ahead < 20 or self.bumped is not None:
            self.turn_rate = 8
        else:
            self.turn_rate = max(-8, min(8, angle(way - self.heading)))
        self.speed = 3
