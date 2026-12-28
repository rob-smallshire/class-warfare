# Crawler: follows the walls round the arena, turning left at each, and fires at whatever crosses its path.

class Crawler(Robot):
    def think(self):
        if self.ahead < 20 or self.bumped:
            self.turning = 8          # a quarter turn takes 8 of its ticks to think
            self.speed = 0
        else:
            self.turning = 0
            self.speed = 3
        if self.seen and self.seen[0][1] * self.seen[0][1] < 16:
            self.fire()
