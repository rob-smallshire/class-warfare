# Crawler: follows the walls round the arena, turning left at each, its
# turret sweeping, and fires at whatever its radar crosses.

class Crawler(Robot):
    def think(self):
        if self.ahead < 20 or self.bumped is not None:
            self.turn_rate = 8      # a quarter turn: 8 of its ticks to think
            self.speed = 0
        else:
            self.turn_rate = 0
            self.speed = 3
        self.turret_turn_rate = 6
        if self.targets and self.targets[0][1] * self.targets[0][1] < 16:
            self.fire()
