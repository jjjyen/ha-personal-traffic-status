"""Unit tests + ride replay for PairLogic (v0.3.0 time-aligned logic).

Run: python3 -m unittest discover -s tests -v   (or python3 tests/test_logic.py)

Positions are metres north of (25.0, 121.0) unless a test says otherwise.
"""
import math
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parents[1]
                       / "custom_components" / "personal_traffic_status"))
from logic import PairLogic  # noqa: E402

M_PER_DEG = 111195.0


def feed(logic, role, metres_north, ts, accuracy=20):
    return logic.update(role, 25.0 + metres_north / M_PER_DEG, 121.0,
                        accuracy, ts)


def active_logic():
    """Together at home, co-move 334 m, aligned -> active at t=60."""
    logic = PairLogic()
    feed(logic, "vehicle", 0, 0)
    feed(logic, "phone", 0, 0)
    feed(logic, "vehicle", 334, 60)
    feed(logic, "phone", 334, 60)
    assert logic.status(60) == "active"
    return logic


class EntryTests(unittest.TestCase):
    def test_defaults_unchanged(self):
        logic = PairLogic()
        self.assertEqual((logic.proximity_m, logic.move_m, logic.stationary_s),
                         (200, 200, 300))

    def test_drift_only_inactive(self):
        logic = PairLogic()
        feed(logic, "vehicle", 0, 0)
        feed(logic, "phone", 0, 0)
        feed(logic, "vehicle", 56, 60)
        feed(logic, "phone", 56, 60)
        self.assertEqual(logic.status(60), "inactive")

    def test_co_move_entry(self):
        self.assertEqual(active_logic().status(60), "active")

    def test_only_vehicle_moves_never_active_then_phone_follows(self):
        # Departure transient: vehicle leaves first, aligned-apart must
        # not reset anchors/move events; phone following completes entry.
        logic = PairLogic()
        feed(logic, "vehicle", 0, 0)
        feed(logic, "phone", 0, 0)
        feed(logic, "vehicle", 334, 60)   # aligned-apart (phone at home)
        self.assertEqual(logic.status(60), "inactive")
        feed(logic, "phone", 334, 120)    # phone catches up, aligned
        self.assertEqual(logic.status(120), "active")

    def test_anchors_only_set_on_aligned_together(self):
        logic = PairLogic()
        feed(logic, "vehicle", 0, 0)
        feed(logic, "phone", 0, 200)      # together but 200 s apart: unaligned
        self.assertEqual(logic.anchor, {})
        feed(logic, "vehicle", 334, 260)  # both move, still never aligned
        feed(logic, "phone", 334, 460)
        self.assertEqual(logic.status(460), "inactive")
        feed(logic, "vehicle", 334, 500)  # aligned together: anchors set here
        self.assertEqual(len(logic.anchor), 2)
        self.assertEqual(logic.status(500), "inactive")  # no co-move yet
        feed(logic, "vehicle", 668, 560)
        feed(logic, "phone", 668, 560)
        self.assertEqual(logic.status(560), "active")

    def test_bogus_points_ignored(self):
        logic = PairLogic()
        feed(logic, "vehicle", 0, 0)
        feed(logic, "phone", 0, 0)
        self.assertFalse(logic.update("vehicle", 40.0, 121.0, 0, 70))
        self.assertFalse(logic.update("vehicle", 40.0, 121.0, 20, 80))
        self.assertFalse(feed(logic, "vehicle", 500, -10))  # out of order
        self.assertEqual(logic.status(80), "inactive")


class DistanceExitTests(unittest.TestCase):
    def test_stale_spike_does_not_exit_or_reset(self):
        logic = active_logic()
        anchors_before = dict(logic.anchor)
        # Vehicle reports 3 km ahead; phone point is 300 s old (unaligned).
        feed(logic, "vehicle", 334 + 3000, 360)
        self.assertGreater(logic.distance_m(), 2900)       # raw spike
        self.assertIsNone(logic.aligned_distance_m())      # not aligned
        self.assertEqual(logic.status(360), "active")
        self.assertEqual(set(logic.anchor), set(anchors_before))  # not cleared
        self.assertTrue(logic.move_ts)                     # not cleared

    def test_aligned_lagged_riding_pair_does_not_exit(self):
        # Both riding 10 m/s; phone point 80 s older -> raw 800 m, but the
        # phone's own speed explains the lag, corrected distance ~0.
        logic = PairLogic()
        feed(logic, "vehicle", 0, 0)
        feed(logic, "phone", 0, 0)
        feed(logic, "vehicle", 600, 60)
        feed(logic, "phone", 600, 60)
        self.assertEqual(logic.status(60), "active")
        feed(logic, "phone", 1200, 120)
        feed(logic, "vehicle", 2000, 200)  # phone point now 80 s old
        self.assertAlmostEqual(logic.distance_m(), 800, delta=2)
        self.assertLess(logic.aligned_distance_m(), 200)
        self.assertEqual(logic.status(200), "active")

    def _walk_away(self):
        """Active, park (vehicle speed ~0), phone walks 400 m away aligned."""
        logic = active_logic()             # active at 334 m, t=60
        feed(logic, "vehicle", 344, 240)
        feed(logic, "phone", 344, 240)
        feed(logic, "vehicle", 344, 270)   # parked, identical re-report
        feed(logic, "phone", 744, 300)     # walked away, aligned (30 s)
        return logic

    def test_aligned_walk_away_exits(self):
        logic = self._walk_away()
        self.assertGreater(logic.aligned_distance_m(), 200)
        self.assertEqual(logic.status(300), "inactive")
        self.assertEqual(logic.exit_reason, "distance")

    def test_reentry_hysteresis_within_10_min(self):
        logic = self._walk_away()          # distance exit at t=300
        feed(logic, "vehicle", 344, 390)
        feed(logic, "phone", 344, 420)     # back together, aligned, no co-move
        self.assertEqual(logic.status(420), "active")

    def test_reentry_hysteresis_expires_after_10_min(self):
        logic = self._walk_away()          # distance exit at t=300
        feed(logic, "vehicle", 344, 930)
        feed(logic, "phone", 344, 960)     # 660 s after exit: too late
        self.assertEqual(logic.status(960), "inactive")


class StationaryExitTests(unittest.TestCase):
    def test_update_gap_alone_never_exits(self):
        logic = active_logic()             # last vehicle movement t=60
        # 6.75 min with no vehicle point: clock alone must not exit.
        self.assertEqual(logic.status(60 + 405), "active")
        self.assertEqual(logic.status(60 + 3600), "active")
        # Fresh vehicle point proves it kept moving during the gap.
        feed(logic, "vehicle", 334 + 3000, 465)
        self.assertEqual(logic.status(465), "active")

    def test_parked_exit_on_fresh_vehicle_point(self):
        logic = active_logic()             # parked at 334 m from t=60
        feed(logic, "vehicle", 344, 360)   # 300 s since movement: not yet
        feed(logic, "phone", 344, 360)
        self.assertEqual(logic.status(360), "active")
        feed(logic, "vehicle", 344, 660)   # fresh point, still unmoved, >5 min
        feed(logic, "phone", 344, 660)
        self.assertEqual(logic.status(660), "inactive")
        self.assertEqual(logic.exit_reason, "stationary")
        # Parked together afterwards must not flap back via hysteresis.
        feed(logic, "vehicle", 344, 960)
        feed(logic, "phone", 344, 960)
        self.assertEqual(logic.status(960), "inactive")

    def test_phone_moving_does_not_prevent_stationary_exit(self):
        # Stationary is vehicle-only (user clarification): phone moving
        # around a parked vehicle still exits.
        logic = active_logic()
        feed(logic, "phone", 500, 300)
        feed(logic, "vehicle", 344, 400)   # fresh, unmoved, 340 s > 300 s
        self.assertEqual(logic.status(400), "inactive")


class RideReplayTests(unittest.TestCase):
    """Synthetic replay of the 2026-12-23 16:10-16:49 ride pattern.

    Not the recorded GPS trace (not available to this test); it reproduces
    the reported reporting pattern: vehicle updates in 1.1/4.6 min pairs
    with 5.7 min and 6.75 min gaps, phone every 5.7 min, out of sync,
    raw distance spikes in the 949-3,024 m range, ~39 min ride with
    turns, speed changes and one 45 s stop. v0.2.0 was 執行中 only ~58%
    of this ride; v0.3.0 must stay 執行中 continuously once entered.
    """

    SEGMENTS = [  # (duration_s, speed_mps, heading_deg)
        (300, 9, 0), (300, 11, 40), (240, 10, -20), (45, 0, 0),
        (300, 12, 30), (300, 9, -40), (300, 11, 10), (300, 10, 50),
        (255, 8, 0),
    ]  # total 2340 s = 39 min

    def _positions(self):
        pos = [(0.0, 0.0)]  # (east_m, north_m) per second, t=0 departure
        east = north = 0.0
        for duration, speed, heading in self.SEGMENTS:
            rad = math.radians(heading)
            for _ in range(duration):
                east += speed * math.sin(rad)
                north += speed * math.cos(rad)
                pos.append((east, north))
        return pos

    def test_continuous_active_through_ride_then_parked_exit(self):
        pos = self._positions()
        ride_end = len(pos) - 1
        home = pos[0]
        end = pos[ride_end]

        def at(t):
            if t <= 0:
                return home
            if t >= ride_end:
                return end
            return pos[t]

        events = []  # (ts, role)
        # Vehicle: paired 66 s / 276 s intervals, with one 342 s (5.7 min)
        # and one 405 s (6.75 min) gap during the ride; parked ~5 min
        # auto-updates after arrival.
        t, intervals, i = -120, [66, 276], 0
        gaps = {1500: 342, 2000: 405}  # insert gap once past these times
        while t < ride_end + 900:
            events.append((t, "vehicle"))
            step = intervals[i % 2]
            i += 1
            for mark, gap in list(gaps.items()):
                if t >= mark:
                    step = gap
                    del gaps[mark]
            if t >= ride_end:
                step = 300
            t += step
        # Phone: every 342 s (5.7 min), offset from vehicle.
        t = -100
        while t < ride_end + 900:
            events.append((t, "phone"))
            t += 342

        logic = PairLogic()
        entered_at = None
        max_raw = 0.0
        dropouts = []
        for ts, role in sorted(events):
            east, north = at(ts)
            logic.update(role, 25.0 + north / M_PER_DEG,
                         121.0 + east / (M_PER_DEG * math.cos(math.radians(25.0))),
                         20, ts)
            raw = logic.distance_m()
            if raw is not None:
                max_raw = max(max_raw, raw)
            status = logic.status(ts)
            if status == "active" and entered_at is None:
                entered_at = ts
            elif entered_at is not None and ts <= ride_end and status != "active":
                dropouts.append(ts)

        print(f"\nreplay: entered_at={entered_at}s max_raw={max_raw:.0f}m "
              f"dropouts={dropouts} final={logic.status(ride_end + 900)} "
              f"exit_reason={logic.exit_reason}")
        self.assertIsNotNone(entered_at)
        self.assertLessEqual(entered_at, 420)      # enters early in the ride
        self.assertGreaterEqual(max_raw, 949)      # spike pattern reproduced
        self.assertEqual(dropouts, [])             # continuous 執行中
        # Parked at destination: stationary exit fires and stays out.
        self.assertEqual(logic.status(ride_end + 900), "inactive")
        self.assertEqual(logic.exit_reason, "stationary")


if __name__ == "__main__":
    unittest.main(verbosity=2)


class RefreshLogicTests(unittest.TestCase):
    def test_first_press_after_one_interval_when_inactive(self):
        from logic import RefreshLogic
        r = RefreshLogic(interval_s=300)
        self.assertFalse(r.should_press(0, active=False, button_available=True))
        self.assertFalse(r.should_press(299, active=False, button_available=True))
        self.assertTrue(r.should_press(300, active=False, button_available=True))

    def test_never_presses_while_active(self):
        from logic import RefreshLogic
        r = RefreshLogic(interval_s=300)
        self.assertFalse(r.should_press(0, active=True, button_available=True))
        self.assertFalse(r.should_press(10000, active=True, button_available=True))
        self.assertIsNone(r.last_press_ts)

    def test_unavailable_skips_without_consuming_slot(self):
        from logic import RefreshLogic
        r = RefreshLogic(interval_s=300)
        self.assertFalse(r.should_press(0, active=False, button_available=True))
        self.assertFalse(r.should_press(300, active=False, button_available=False))
        self.assertTrue(r.should_press(330, active=False, button_available=True))

    def test_interval_between_presses(self):
        from logic import RefreshLogic
        r = RefreshLogic(interval_s=300)
        r.should_press(0, active=False, button_available=True)
        self.assertTrue(r.should_press(300, active=False, button_available=True))
        self.assertFalse(r.should_press(599, active=False, button_available=True))
        self.assertTrue(r.should_press(600, active=False, button_available=True))


class EitherStationaryExitTests(unittest.TestCase):
    def test_phone_stationary_5min_exits_anywhere(self):
        logic = PairLogic()
        feed(logic, "phone", 5000, 1000)      # anchor far from home
        feed(logic, "vehicle", 5000, 1000)
        logic.active = True
        feed(logic, "phone", 5010, 1299)      # still same place, <5min
        self.assertTrue(logic.active)
        feed(logic, "phone", 5010, 1301)      # >5min stopped
        self.assertFalse(logic.active)
        self.assertEqual(logic.exit_reason, "stationary")

    def test_moving_resets_stationary_timer(self):
        logic = PairLogic()
        feed(logic, "vehicle", 0, 1000)
        logic.active = True
        feed(logic, "vehicle", 300, 1200)     # moved: timer resets
        feed(logic, "vehicle", 310, 1499)
        self.assertTrue(logic.active)
        feed(logic, "vehicle", 310, 1501)
        self.assertFalse(logic.active)


class RefreshCandidateTests(unittest.TestCase):
    def test_press_before_stationary_check(self):
        logic = PairLogic()
        feed(logic, "vehicle", 0, 1000)
        feed(logic, "phone", 0, 1000)
        logic.active = True
        # 2 min stopped: too early
        self.assertEqual(logic.refresh_candidates(1120), [])
        # 3.5 min stopped, points stale: both candidates
        self.assertEqual(sorted(logic.refresh_candidates(1210)),
                         ["phone", "vehicle"])
        # fresh point from phone: only vehicle remains
        feed(logic, "phone", 5, 1200)
        self.assertEqual(logic.refresh_candidates(1210), ["vehicle"])
        # inactive: never
        logic.active = False
        self.assertEqual(logic.refresh_candidates(2000), [])
