# Crawler: follows the walls round the arena, turning left at each, its turret sweeping, and fires at whatever its
# radar crosses.

class Crawler(Robot):
    def think(self):
        if self.ahead < 20 or self.bumped:
            self.turning = 8          # a quarter turn takes 8 of its ticks to think
            self.speed = 0
        else:
            self.turning = 0
            self.speed = 3
        self.turret_turning = 6
        if self.seen and self.seen[0][1] * self.seen[0][1] < 16:
            self.fire()
