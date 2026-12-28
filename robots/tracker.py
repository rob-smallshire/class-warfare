# Tracker: turns towards the nearest robot it sees and closes in, firing when it is dead ahead; when it sees
# nothing, it sweeps round looking.

class Tracker(Robot):
    def think(self):
        if self.seen:
            distance, bearing = self.seen[0]
            self.turning = bearing
            self.speed = 2 if distance > 40 else 0
            if -4 <= bearing <= 4:
                self.fire()
        else:
            self.turning = 8
            self.speed = 1 if self.ahead > 24 else 0
