"""Pure movement logic, unit-testable without Home Assistant."""
from __future__ import annotations

import math
from dataclasses import dataclass, field


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


@dataclass
class TrackerState:
    anchor: tuple[float, float] | None = None
    last_move_ts: float | None = None


@dataclass
class TrafficLogic:
    distance_m: float = 200
    window_s: float = 900
    required: int = 2
    max_jump_m: float = 50000
    trackers: dict[str, TrackerState] = field(default_factory=dict)

    def update(self, entity_id: str, lat, lon, accuracy, ts: float) -> bool:
        """Feed a position. Returns True if this counted as a move."""
        if lat is None or lon is None:
            return False
        if accuracy is not None and accuracy == 0:
            return False  # bogus point guard
        st = self.trackers.setdefault(entity_id, TrackerState())
        if st.anchor is None:
            st.anchor = (lat, lon)
            return False
        dist = haversine_m(st.anchor[0], st.anchor[1], lat, lon)
        if dist > self.max_jump_m:
            return False  # implausible jump guard, keep anchor
        if dist > self.distance_m:
            st.anchor = (lat, lon)
            st.last_move_ts = ts
            return True
        return False

    def moving_count(self, ts: float) -> int:
        return sum(
            1
            for st in self.trackers.values()
            if st.last_move_ts is not None and 0 <= ts - st.last_move_ts <= self.window_s
        )

    def status(self, ts: float, driving: bool = False) -> str:
        if self.moving_count(ts) >= self.required:
            return "riding"
        if driving:
            return "driving"
        return "stationary"
