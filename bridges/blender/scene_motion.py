"""Finite, random-access trajectories for directed shots. No Blender state or simulation cache.

Each ballistic arc has an exact solution under linear drag. We solve the times
of ground contact once, then any frame can sample the same world-time event.
"""
from bisect import bisect_right
import math
from typing import NamedTuple

from scene_spec import MAX_IMPACTS, MOTION_HZ


ZERO = (0, 0, 0)


class Arc(NamedTuple):
    time: float
    position: tuple
    velocity: tuple
    turn: float       # Integrated seconds of spin.
    rate: float       # Remaining fraction after each contact.


def coefficients(drag, t):
    """Time integrals of exponential decay. Use a series near zero to avoid cancellation."""
    x = drag * t
    if x < 1e-4:
        return t * (1 - x / 2 + x*x / 6), t*t * (0.5 - x / 6 + x*x / 24)
    a = -math.expm1(-x) / drag
    return a, (t - a) / drag


def smooth(t):
    t = min(1, max(0, t))
    return t * t * (3 - 2 * t)


class Trajectory:
    """Lengths in metres, Euler angles in radians and all times in seconds."""

    def __init__(self, p, position, angles, rng, index=0, floor=None, reach=0):
        self.start = p.get("start", 0) + index * p.get("stagger", 0)
        self.duration = p.get("duration", 4)
        self.drag = p.get("drag", 0) / p.get("mass", 1)
        wind = p.get("wind", ZERO)
        self.accel = (self.drag * wind[0], self.drag * wind[1], self.drag * wind[2] - p.get("gravity", 9.81))
        self.floor = floor
        self.angles = angles
        self.spin = tuple(map(math.radians, p.get("spin", ZERO)))
        self.flutter = tuple(map(math.radians, p.get("flutter", ZERO)))
        self.sway = p.get("sway", (0, 0))
        # A tilted edge can descend by at most reach * angle. Fade pitch
        # and roll as the object lands to protect even a long thin sheet.
        self.tilt = reach * sum(self.flutter[:2]) if floor is not None else 0
        self.frequency = p.get("frequency", 1.5)
        self.phase = [rng.uniform(0, math.tau) for _ in range(3)]
        velocity = p.get("velocity", ZERO)
        if index and "scatter" in p:
            velocity = tuple(v + rng.uniform(-r, r) for v, r in zip(velocity, p["scatter"]))
        if floor is not None and position[2] < floor - 1e-6:
            if not index:
                raise ValueError(f"copy {index} starts below the floor. Raise position.z or reduce vertical spread")
            # Repeated copies pushed under the plane by repeat offset or
            # jitter rest on it instead of rejecting the whole scene.
            position = (position[0], position[1], floor)
        self.arcs = [Arc(0, position, velocity, 0, 1)]
        self.slide = p.get("slide", 0.15)
        self.rest = math.inf
        if floor is not None:
            self._contacts(p.get("restitution", 0.25), p.get("friction", 0.25))
        self.times = [arc.time for arc in self.arcs]
        self.end = min(self.duration, self.rest + self.slide)

    def _contacts(self, bounce, friction):
        for impact in range(MAX_IMPACTS):
            arc = self.arcs[-1]
            height = max(0, arc.position[2] - self.floor)
            up = arc.velocity[2]

            def gap(t):
                a, b = coefficients(self.drag, t)
                return height + up * a + self.accel[2] * b

            # With net downward acceleration there is just one descending
            # crossing, even for an upward throw starting exactly at ground.
            lo, hi = 0, self.duration - arc.time
            if gap(hi) > 0:
                return
            if not height and up <= 0:
                hi = 0
            else:
                for _ in range(48):
                    mid = (lo + hi) * 0.5
                    if gap(mid) > 0:
                        lo = mid
                    else:
                        hi = mid
            a, b = coefficients(self.drag, hi)
            x, y = (arc.position[i] + arc.velocity[i] * a + self.accel[i] * b for i in (0, 1))
            vx, vy, vz = (v * math.exp(-self.drag * hi) + g * a for v, g in zip(arc.velocity, self.accel))
            rise = max(0, -vz * bounce)
            # Settle sub-millimetre hops and bound even extreme launch speeds.
            if rise * rise < -0.002 * self.accel[2] or impact + 1 == MAX_IMPACTS:
                rise = 0
                self.rest = arc.time + hi
            self.arcs.append(Arc(arc.time + hi, (x, y, self.floor),
                                 (vx * (1 - friction), vy * (1 - friction), rise),
                                 arc.turn + hi * arc.rate, arc.rate * (1 - friction)))
            if not rise:
                return

    def at(self, seconds):
        return self._pose(min(self.end, max(0, seconds - self.start)))

    def _pose(self, t):
        # Work in seconds since launch. Converting a precise impact time to
        # a large absolute timestamp and back could put it before the impact.
        arc = self.arcs[bisect_right(self.times, t) - 1]
        dt = t - arc.time
        if t >= self.rest:
            # Constant deceleration with an exact stop, independent of frame rate.
            dt = min(dt, self.slide)
            turn_time = dt * (1 - dt / (2 * self.slide)) if self.slide else 0
            pos = [x + v * turn_time for x, v in zip(arc.position, arc.velocity)]
        else:
            a, b = coefficients(self.drag, dt)
            pos = [x + v * a + g * b for x, v, g in zip(arc.position, arc.velocity, self.accel)]
            turn_time = dt
        turn = arc.turn + turn_time * arc.rate
        angles = [angle + rate * turn for angle, rate in zip(self.angles, self.spin)]
        if self.floor is not None:
            pos[2] = max(pos[2], self.floor)
        if len(self.times) == 1 or t < self.times[1]:
            amplitude = smooth(t * self.frequency * 4)
            if len(self.times) > 1:
                amplitude *= smooth((self.times[1] - t) * self.frequency * 4)
            tilt = amplitude if not self.tilt else min(amplitude, (pos[2] - self.floor) / self.tilt)
            phase = math.tau * self.frequency * t
            for i, ratio in enumerate((1, 0.73, 1.27)):
                theta = phase * ratio + self.phase[i]
                angles[i] += self.flutter[i] * math.sin(theta) * (tilt if i < 2 else amplitude)
                if i < 2:
                    pos[i] += self.sway[i] * amplitude * math.cos(theta)
        return tuple(pos), tuple(angles)

    def samples(self, elapsed, frames, fps):
        """Bake only this camera's time interval, padded for a 360° shutter.

        The grid is anchored to release time so cuts and quality changes do
        not change the motion. Insert subframe contacts at their exact times.
        """
        begin = elapsed - self.start
        # Blender holds the final key. Avoid repeated stationary samples
        # when a swarm lands near the beginning of a long camera hold.
        end = self.end
        first = max(0, math.floor((begin - 1 / fps) * MOTION_HZ))
        last = min(math.ceil(end * MOTION_HZ), math.ceil((begin + frames / fps) * MOTION_HZ))
        if first > last or first > end * MOTION_HZ:
            return [(1, *self.at(elapsed))]
        times = {i / MOTION_HZ for i in range(first, last + 1)}
        for t in [*self.times, end]:
            if first <= t * MOTION_HZ <= last and t <= end:
                nearest = round(t * MOTION_HZ) / MOTION_HZ
                if abs(t - nearest) < 1e-7:
                    times.discard(nearest)
                times.add(t)
        return [(1 + (t - begin) * fps, *self._pose(t)) for t in sorted(times) if t <= end]
