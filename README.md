# Personal Traffic Status

Home Assistant custom integration (marketplace / HACS custom repository). Add one entry per activity
(e.g. 騎車， 開車）; each entry takes a vehicle tracker and a phone tracker.

The sensor reports 執行中 when the two trackers are within the configured
distance of each other (default 200 m) and both have moved at least the
configured distance (default 200 m) together. It returns to 非執行中 when
the trackers separate beyond that distance, or the vehicle tracker has
not moved that distance within the configured time (default 5 min;
stationary is judged on the vehicle tracker only). Bogus points
(gps_accuracy 0, implausible jumps) are ignored.

## Time alignment (v0.3.0)

The two trackers report asynchronously and at very different intervals
(e.g. a vehicle tag every ~1-5 min, a phone every ~6 min), so the raw
distance between their latest points spikes to kilometres at riding
speed even while they travel together. Distance is therefore only
judged on time-aligned points:

- A pair of points is aligned when their timestamps differ by at most
  90 s. Unaligned pairs never cause an exit, an entry, or an anchor
  reset — a stale point's distance spike is ignored.
- Even 90 s at riding speed is ~1 km of travel, so the aligned distance
  is corrected for the older point's age: the older tracker's recent
  speed × age is subtracted. A parked tracker has ~0 speed, so a real
  walk-away still separates beyond the configured distance.
- Entry anchors are set when an aligned pair is within the configured
  distance; 執行中 starts once both trackers have moved the configured
  distance from their anchors (within 10 min of each other).
- Re-entry hysteresis: after a distance exit, if an aligned pair is
  back within the configured distance within 10 min, 執行中 resumes
  without requiring a fresh co-move.

## Stationary exit

The stationary exit is only evaluated when a fresh vehicle point
arrives: if that point is still within the move distance of the last
vehicle-movement anchor and the last vehicle movement was more than
the configured stationary time ago, the sensor returns to 非執行中.
A mere update gap (no point arriving for longer than the stationary
time, common while riding) never exits. A parked vehicle tracker keeps
auto-updating (~5 min), so the exit still happens, at most one update
interval after the configured time. If the vehicle tracker stops
reporting entirely, the status stays 執行中 until a point arrives.

Caveat: slow traffic that moves less than the move distance within the
stationary time (default <200 m in 5 min) still reads as stationary and
exits; the re-entry hysteresis resumes 執行中 once an aligned pair is
together again within 10 min.

Attributes: `distance_m` is the raw distance between the latest points
(may be time-skewed); `aligned_distance_m` is the time-aligned,
speed-corrected distance actually judged, or null when the latest
points are not aligned.

## Location refresh (v0.4.0)

Each entry can optionally take a vehicle update-location button
(e.g. a SmartTag's `button.white_update_location`) and a refresh
interval (default 5 min). While the entry is 非執行中 the button is
pressed once per interval, so a fresh vehicle point is ready at
departure; while 執行中 it is never pressed (the tracker reports on
its own while moving, and pressing only drains battery). The first
press happens one interval after startup. An unavailable button is
skipped silently. Attributes `update_button` and `last_refresh_press`
show the configured button and the last press time. Entries without
a button behave exactly as before. Configure it in the config flow
or later under the entry's options.

Install via marketplace (or HACS) as a custom repository, then add
the integration once per activity and pick the trackers.
