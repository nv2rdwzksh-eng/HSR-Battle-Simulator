"""An action gauge is a distance. Speed changes preserve unfinished distance."""

from dataclasses import dataclass
from math import ceil, isfinite

DISTANCE = 10_000.0


@dataclass
class Gauge:
    speed: float
    distance: float = DISTANCE

    def __post_init__(self):
        if not isfinite(self.speed) or self.speed <= 0 or not isfinite(self.distance) or self.distance < 0:
            raise ValueError("Invalid starting action gauge")

    @property
    def av(self) -> float:
        return self.distance / self.speed

    def advance(self, fraction: float) -> None:
        self.distance = max(0.0, self.distance - fraction * DISTANCE)


class Timeline:
    """One wave's regular turns. Inserted actions consume no AV."""

    def __init__(self):
        self.elapsed = 0.0
        self.gauges: dict[str, Gauge] = {}

    def add(self, name: str, speed: float, initial: float = 1.0) -> None:
        if name in self.gauges:
            raise ValueError(f"Duplicate unit {name}")
        self.gauges[name] = Gauge(speed, initial * DISTANCE)

    def take_turn(self) -> str:
        # dict order gives a stable tie break. A turn in progress can be
        # advanced again (e.g. Dance! Dance! Dance! after Sparkle's turn).
        name = min(self.gauges, key=lambda key: self.gauges[key].av)
        dt = self.gauges[name].av
        for gauge in self.gauges.values():
            gauge.distance = max(0.0, gauge.distance - dt * gauge.speed)
            if gauge.distance < 1e-8:
                gauge.distance = 0.0
        self.elapsed += dt
        self.gauges[name].distance = DISTANCE
        return name

    def display(self) -> dict[str, int]:
        return {
            key: ceil(gauge.av - 1e-10)
            for key, gauge in sorted(self.gauges.items(), key=lambda pair: pair[1].av)
        }
