import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "custom_components" / "personal_traffic_status"))
from logic import PairLogic
# together at home, drift only -> inactive
l=PairLogic(); l.update("vehicle",25.0,121.0,20,0); l.update("phone",25.0,121.0,20,0)
l.update("vehicle",25.0005,121.0,20,60); l.update("phone",25.0005,121.0,20,60)
assert l.status(60)=="inactive"
# both move ~334m together, still close -> active
l.update("vehicle",25.003,121.0,20,120); l.update("phone",25.003,121.0,20,130)
assert l.status(130)=="active", l.status(130)
# vehicle moves <200m and phone keeps moving: still exits after 5 min
l.update("vehicle",25.0035,121.0,20,200); l.update("phone",25.0035,121.0,20,400)
assert l.status(130+301)=="inactive"
# separate >200m -> inactive
l2=PairLogic(); l2.update("vehicle",25.0,121.0,20,0); l2.update("phone",25.0,121.0,20,0)
l2.update("vehicle",25.003,121.0,20,60); l2.update("phone",25.003,121.0,20,60)
assert l2.status(60)=="active"
l2.update("phone",25.006,121.0,20,120)  # phone walks away ~334m
assert l2.status(120)=="inactive"
# only vehicle moves, phone stays -> never active (distance grows)
l3=PairLogic(); l3.update("vehicle",25.0,121.0,20,0); l3.update("phone",25.0,121.0,20,0)
l3.update("vehicle",25.001,121.0,20,60)
assert l3.status(60)=="inactive"
# bogus accuracy 0 / implausible jump ignored
assert l3.update("vehicle",40.0,121.0,0,70) is False
assert l3.update("vehicle",40.0,121.0,20,80) is False
print("ALL OK")
