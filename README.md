# Personal Traffic Status

Home Assistant custom integration (HACS). Add one entry per activity
(e.g. 騎車， 開車）; each entry takes a vehicle tracker and a phone tracker.

The sensor reports 執行中 when the two trackers are within the configured
distance of each other (default 200 m) and both have moved at least the
configured distance (default 200 m) together. It returns to 非執行中 when
the trackers separate beyond that distance, or the vehicle tracker has not
moved that distance within the configured time (default 5 min). Bogus points (gps_accuracy 0,
implausible jumps) are ignored.

Install via HACS as a custom repository, then add the integration once
per activity and pick the trackers.
