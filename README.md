# Personal Traffic Status

Home Assistant custom integration (HACS) that derives a personal traffic
status sensor （非移動 / 騎車中 / 開車中） from multiple device trackers.

Riding is reported only when at least N trackers (default 2) each move more
than a configurable distance (default 200 m) within a time window
(default 15 min). Single-tracker GPS drift therefore does not trigger it.
Bogus points (gps_accuracy 0, implausible jumps) are ignored. An optional
binary sensor (e.g. Android Auto) reports driving.

Install via HACS as a custom repository, then add the integration and pick
your trackers.
