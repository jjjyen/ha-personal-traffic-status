import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "custom_components" / "personal_traffic_status"))
from logic import TrafficLogic

# home drift single tracker -> stationary
l = TrafficLogic()
l.update("white", 25.0, 121.0, 20, 0)
l.update("white", 25.003, 121.0, 20, 60)  # ~334m
assert l.status(60) == "stationary", l.status(60)

# both move -> riding
l.update("phone", 25.0, 121.0, 20, 0)
l.update("phone", 25.003, 121.0, 20, 120)
assert l.status(120) == "riding"

# bogus accuracy 0 ignored
l2 = TrafficLogic()
l2.update("white", 25.0, 121.0, 20, 0)
assert l2.update("white", 40.0, 121.0, 0, 60) is False
assert l2.status(60) == "stationary"

# implausible jump ignored, anchor kept
assert l2.update("white", 40.0, 121.0, 20, 70) is False
assert l2.update("white", 25.003, 121.0, 20, 80) is True

# window expiry
assert l.status(120 + 901) == "stationary"
# driving fallback
assert l.status(120 + 901, driving=True) == "driving"
print("ALL OK")
