"""Pair logic: vehicle tracker + phone tracker.

Active （執行中） when the two trackers are within proximity_m of each
other and both have moved at least move_m from their anchors (together).
Inactive （非執行中） when they separate beyond proximity_m, or both stay
stationary for stationary_s.
"""
from __future__ import annotations
import math
from dataclasses import dataclass, field

def haversine_m(lat1, lon1, lat2, lon2):
    r=6371000.0; p1,p2=math.radians(lat1),math.radians(lat2)
    dp=math.radians(lat2-lat1); dl=math.radians(lon2-lon1)
    a=math.sin(dp/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*r*math.asin(math.sqrt(a))

@dataclass
class PairLogic:
    proximity_m: float = 200
    move_m: float = 200
    stationary_s: float = 300
    max_jump_m: float = 50000
    still_m: float = 50
    pos: dict = field(default_factory=dict)       # role -> (lat,lon)
    anchor: dict = field(default_factory=dict)    # role -> (lat,lon)
    still_anchor: dict = field(default_factory=dict)
    active: bool = False
    last_move_ts: float | None = None
    move_ts: dict = field(default_factory=dict)
    together_window_s: float = 600

    def distance_m(self):
        if "vehicle" not in self.pos or "phone" not in self.pos: return None
        a,b=self.pos["vehicle"],self.pos["phone"]
        return haversine_m(a[0],a[1],b[0],b[1])

    def update(self, role, lat, lon, accuracy, ts):
        if lat is None or lon is None: return False
        if accuracy is not None and accuracy == 0: return False
        if role in self.pos:
            if haversine_m(*self.pos[role], lat, lon) > self.max_jump_m: return False
        self.pos[role]=(lat,lon)
        self.anchor.setdefault(role,(lat,lon))
        if role not in self.still_anchor:
            self.still_anchor[role]=(lat,lon)
        elif haversine_m(*self.still_anchor[role], lat, lon) > self.still_m:
            self.still_anchor[role]=(lat,lon); self.last_move_ts=ts
        self._evaluate(ts)
        return True

    def _evaluate(self, ts):
        # record a move event when a tracker travels >= move_m from anchor;
        # updates are asynchronous, so temporary separation during entry
        # must not reset anchors.
        for r in list(self.pos):
            if r in self.anchor and haversine_m(*self.anchor[r], *self.pos[r]) >= self.move_m:
                self.move_ts[r]=ts; self.anchor[r]=self.pos[r]
        d=self.distance_m()
        if d is None: return
        if self.active:
            if d > self.proximity_m:
                self.active=False; self.move_ts.clear(); self.anchor=dict(self.pos)
            return
        if d <= self.proximity_m and len(self.move_ts)==2:
            if abs(self.move_ts["vehicle"]-self.move_ts["phone"]) <= self.together_window_s:
                self.active=True; self.last_move_ts=ts

    def status(self, ts):
        if self.active and self.last_move_ts is not None and ts-self.last_move_ts >= self.stationary_s:
            self.active=False; self.move_ts.clear(); self.anchor=dict(self.pos)
        d=self.distance_m()
        if d is not None and d > self.proximity_m:
            self.active=False
        return "active" if self.active else "inactive"
