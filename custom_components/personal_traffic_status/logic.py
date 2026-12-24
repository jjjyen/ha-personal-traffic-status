"""Pair logic: vehicle tracker + phone tracker.

Active （執行中） when the two trackers are within proximity_m of each
other and both have moved at least move_m from their anchors (together).
Inactive （非執行中） when they separate beyond proximity_m, or the vehicle
tracker has not moved move_m within stationary_s (vehicle only).

Time alignment (v0.3.0): the two trackers report asynchronously and at
very different intervals (e.g. vehicle ~1-5 min, phone ~6 min), so the
raw distance between the latest points spikes to kilometres at riding
speed even though the trackers are together. Distance is therefore only
judged on time-aligned points:

* A pair is aligned when the two point timestamps differ by at most
  ALIGN_WINDOW_S (90 s). Unaligned pairs never cause an exit, an entry,
  or an anchor reset.
* Even 90 s at riding speed is ~1 km of travel, so the aligned distance
  is corrected for the older point's age: corrected = max(0, raw -
  v_older * age), where v_older is the older tracker's recent speed.
  A parked tracker has v ~ 0, so a real walk-away still separates.

Stationary exit is only evaluated when a fresh vehicle point arrives:
if that point is still within move_m of the last vehicle-movement anchor
and the last vehicle movement was more than stationary_s ago, exit.
A mere update gap (no point arriving) never exits; a parked vehicle
tracker keeps auto-updating (~5 min), so the exit still happens, at most
one update interval late. If the vehicle tracker stops reporting
entirely, the status stays 執行中 until a point arrives (known limit).

Re-entry hysteresis: after a *distance* exit, if an aligned pair is back
within proximity_m within REENTRY_WINDOW_S (10 min), resume 執行中
without requiring a fresh co-move. A stationary exit does not re-enter
this way (parked together at the destination must stay 非執行中）.

Bogus points (gps_accuracy 0, implausible jumps, out-of-order
timestamps) are ignored.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

ALIGN_WINDOW_S = 90.0
REENTRY_WINDOW_S = 600.0
MAX_SPEED_MPS = 45.0


def haversine_m(lat1, lon1, lat2, lon2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


@dataclass
class PairLogic:
    proximity_m: float = 200
    move_m: float = 200
    stationary_s: float = 300
    max_jump_m: float = 50000
    align_window_s: float = ALIGN_WINDOW_S
    reentry_window_s: float = REENTRY_WINDOW_S
    together_window_s: float = 600

    # role -> (lat, lon, ts) latest accepted point
    pos: dict = field(default_factory=dict)
    # role -> [(lat, lon, ts), ...] last two points with distinct coords
    distinct: dict = field(default_factory=dict)
    # role -> (lat, lon) entry anchor; set on aligned-together, cleared on exit
    anchor: dict = field(default_factory=dict)
    move_ts: dict = field(default_factory=dict)
    active: bool = False
    # vehicle-only stationary tracking, independent of entry anchors
    vehicle_move_anchor: tuple | None = None
    last_vehicle_move_ts: float | None = None
    # re-entry hysteresis bookkeeping
    exit_ts: float | None = None
    exit_reason: str | None = None  # "distance" | "stationary" | "arrived"
    # role -> ts when that tracker entered the home zone (arrival exit:
    # either tracker home continuously for arrival_s ends the trip,
    # 2026-12-24 user rule 「有人到5分鐘就停」)
    home_since: dict = field(default_factory=dict)
    arrival_s: float = 300

    # -- distances -----------------------------------------------------
    def distance_m(self):
        """Raw distance between latest points (may be time-skewed)."""
        if "vehicle" not in self.pos or "phone" not in self.pos:
            return None
        a, b = self.pos["vehicle"], self.pos["phone"]
        return haversine_m(a[0], a[1], b[0], b[1])

    def _speed_mps(self, role):
        """Recent speed of a tracker from its last two distinct points.

        Interval speed while it keeps reporting new positions; if it only
        re-reports identical coordinates (parked), the estimate decays
        with the time since the last distinct point.
        """
        pts = self.distinct.get(role, [])
        if len(pts) < 2:
            return 0.0
        (lat1, lon1, ts1), (lat2, lon2, ts2) = pts[-2], pts[-1]
        dt = (ts2 - ts1) + max(0.0, self.pos[role][2] - ts2)
        if dt <= 0:
            return 0.0
        return min(haversine_m(lat1, lon1, lat2, lon2) / dt, MAX_SPEED_MPS)

    def aligned_distance_m(self):
        """Time-aligned distance, or None if the pair is not aligned.

        Aligned = point timestamps within align_window_s. The raw
        distance is reduced by how far the older tracker could have
        travelled since its point was taken (its recent speed x age).
        """
        if "vehicle" not in self.pos or "phone" not in self.pos:
            return None
        v, p = self.pos["vehicle"], self.pos["phone"]
        age = abs(v[2] - p[2])
        if age > self.align_window_s:
            return None
        older_role = "vehicle" if v[2] < p[2] else "phone"
        correction = self._speed_mps(older_role) * age
        return max(0.0, self.distance_m() - correction)

    # -- input ---------------------------------------------------------
    def update(self, role, lat, lon, accuracy, ts):
        if lat is None or lon is None:
            return False
        if accuracy is not None and accuracy == 0:
            return False
        if role in self.pos:
            if ts < self.pos[role][2]:
                return False  # out-of-order / stale point
            if haversine_m(*self.pos[role][:2], lat, lon) > self.max_jump_m:
                return False  # implausible jump
        prev = self.pos.get(role)
        self.pos[role] = (lat, lon, ts)
        if prev is None or (lat, lon) != prev[:2]:
            pts = self.distinct.setdefault(role, [])
            pts.append((lat, lon, ts))
            del pts[:-2]
        if role == "vehicle":
            self._vehicle_point(lat, lon, ts)
        self._move_event(role, lat, lon, ts)
        self._evaluate_aligned(ts)
        return True

    def _vehicle_point(self, lat, lon, ts):
        """Vehicle movement + stationary exit, on fresh vehicle points only."""
        if self.vehicle_move_anchor is None:
            self.vehicle_move_anchor = (lat, lon)
            self.last_vehicle_move_ts = ts
            return
        travelled = haversine_m(*self.vehicle_move_anchor, lat, lon)
        if travelled >= self.move_m:
            self.vehicle_move_anchor = (lat, lon)
            self.last_vehicle_move_ts = ts
        elif (
            self.active
            and self.last_vehicle_move_ts is not None
            and ts - self.last_vehicle_move_ts > self.stationary_s
        ):
            # Fresh point proves the vehicle still has not moved move_m
            # since its last movement, longer than the stationary window.
            # (No point arriving = update gap = never exits here.)
            self._exit(ts, "stationary")

    def _move_event(self, role, lat, lon, ts):
        if role in self.anchor and haversine_m(*self.anchor[role], lat, lon) >= self.move_m:
            self.move_ts[role] = ts
            self.anchor[role] = (lat, lon)  # roll: next move_m is a new event

    def _evaluate_aligned(self, ts):
        d = self.aligned_distance_m()
        if d is None:
            return  # unaligned: no exit, no entry, no anchor changes
        if self.active:
            if d > self.proximity_m:
                self._exit(ts, "distance")
            return
        if d > self.proximity_m:
            # Aligned-apart while inactive: do nothing. During departure
            # one tracker leaves first and the other still looks parked,
            # so this transient must not reset anchors or move events.
            return
        # Aligned together.
        if len(self.anchor) < 2 and "vehicle" in self.pos and "phone" in self.pos:
            self.anchor = {r: self.pos[r][:2] for r in ("vehicle", "phone")}
        if (
            self.exit_reason == "distance"
            and self.exit_ts is not None
            and ts - self.exit_ts <= self.reentry_window_s
        ):
            self.active = True  # hysteresis: resume without fresh co-move
            self.exit_ts = None
            self.exit_reason = None
            return
        if len(self.move_ts) == 2 and abs(
            self.move_ts["vehicle"] - self.move_ts["phone"]
        ) <= self.together_window_s:
            self.active = True

    def _exit(self, ts, reason):
        self.active = False
        self.exit_ts = ts
        self.exit_reason = reason
        self.move_ts.clear()
        self.anchor.clear()

    def set_home(self, role, is_home, ts):
        """Record home-zone presence; either tracker home for
        arrival_s continuously exits (checked here and on tick)."""
        if is_home:
            self.home_since.setdefault(role, ts)
        else:
            self.home_since.pop(role, None)
        self.check_arrival(ts)

    def check_arrival(self, ts):
        if not self.active:
            return
        for since in self.home_since.values():
            if ts - since >= self.arrival_s:
                self._exit(ts, "arrived")
                return

    def status(self, ts):
        """Current status. Pure getter: exits are evaluated on point
        arrival only, never by the clock alone (update gaps must not
        false-exit)."""
        return "active" if self.active else "inactive"


@dataclass
class RefreshLogic:
    """Vehicle location-refresh button pressing (v0.4.0).

    While the entry is inactive, press the vehicle's update-location
    button once per interval so a fresh point is ready at departure.
    While active, never press (the tracker reports on its own while
    moving; pressing only drains battery). First press happens one
    interval after start, never sooner than the interval after the
    previous press. An unavailable button is skipped without
    consuming the slot, so it is retried on the next tick.
    """
    interval_s: float = 300
    start_ts: float | None = None
    last_press_ts: float | None = None

    def should_press(self, now, active, button_available):
        if self.start_ts is None:
            self.start_ts = now
        if active or not button_available:
            return False
        reference = self.last_press_ts if self.last_press_ts is not None else self.start_ts
        if now - reference < self.interval_s:
            return False
        self.last_press_ts = now
        return True
