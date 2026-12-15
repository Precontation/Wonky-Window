from dataclasses import dataclass


@dataclass
class PhysicsConfig:
    bounce_factor: float = 0.8
    gravity: float = 10
    friction: float = 0.5
    throw_power: float = 0.5
    pop_factor: float = 2


@dataclass
class Bounds:
    left: float
    right: float
    top: float
    bottom: float


class WindowPhysics:
    def __init__(self, config: PhysicsConfig) -> None:
        self.config = config
        self.vel_x: float = 0
        self.vel_y: float = 0
        self.pos_x: float = 0
        self.pos_y: float = 0

    def update(self, delta_time: float) -> None:
        self.vel_y += self.config.gravity * delta_time
        self.vel_x -= self.vel_x * self.config.friction * delta_time

        if abs(self.vel_x) < 0.025:  # stop tiny x velocity
            self.vel_x = 0

        self.pos_x += self.vel_x * delta_time * 60  # normalize to 60fps
        self.pos_y += self.vel_y * delta_time * 60  # because im lazy

    def apply_throw(self, delta_x: float, delta_y: float, elapsed_time: float) -> None:
        if elapsed_time <= 0:  # make sure elapsed time is positive
            return
        self.vel_x = delta_x / elapsed_time * self.config.throw_power / 100
        self.vel_y = delta_y / elapsed_time * self.config.throw_power / 100

    def reset_velocity(self) -> None:
        self.vel_x = 0
        self.vel_y = 0

    def check_window_collision(
        self,
        bounds: Bounds,
        was_mouse_down: bool,
    ) -> bool:
        pos_x = self.pos_x
        pos_y = self.pos_y
        old_vel_x = self.vel_x
        old_vel_y = self.vel_y
        hit_h = False
        hit_v = False

        if pos_x < bounds.left:
            distance = (pos_x - bounds.left) / self.config.pop_factor
            self.vel_x = (-self.vel_x * self.config.bounce_factor) + distance
            pos_x = bounds.left
            hit_h = True
        elif pos_x > bounds.right:
            distance = (pos_x - bounds.right) / self.config.pop_factor
            self.vel_x = (-self.vel_x * self.config.bounce_factor) + distance
            hit_h = True
            pos_x = bounds.right

        if pos_y > bounds.bottom:
            distance = (pos_y - bounds.bottom) / self.config.pop_factor
            self.vel_y = (-self.vel_y * self.config.bounce_factor) + distance
            hit_v = True
            pos_y = bounds.bottom
            if abs(self.vel_y) < 0.1:
                self.vel_y = 0
        elif pos_y < bounds.top:
            distance = (pos_y - bounds.top) / self.config.pop_factor
            self.vel_y = (-self.vel_y * self.config.bounce_factor) + distance
            hit_v = True
            pos_y = bounds.top
            if abs(self.vel_y) < 0.1:
                self.vel_y = 0

        if not was_mouse_down:
            if hit_h:
                self.vel_x = -old_vel_x * self.config.bounce_factor
            if hit_v:
                if abs(old_vel_y) < 1:
                    self.vel_y = 0
                else:
                    self.vel_y = -old_vel_y * self.config.bounce_factor

        self.pos_x = pos_x
        self.pos_y = pos_y
        return pos_y == bounds.bottom

    def is_stationary(self) -> bool:
        return self.vel_x == 0 and self.vel_y == 0
