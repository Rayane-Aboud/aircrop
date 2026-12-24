"""
Redis contract between Django (planning, permissions), the fleet service
(MAVLink) and the simulated airfield. Django mirrors these names in
backend/api/fleet_bus.py; keep both in step.

  fleet:registry        HASH  vehicle id -> {"url", "kind": "sim"|"real", "label", "pod"}
  fleet:state:<id>      STR   latest telemetry (JSON), expires if the fleet stops
  fleet:trail:<id>      LIST  [lat, lon] positions while flying, newest first
  fleet:photos:<id>     LIST  [lat, lon] camera trigger points, newest first
  fleet:cmd:<id>        LIST  commands for one vehicle (RPUSH / LPOP)
  sim:spawn             LIST  {"count", "home": [lat, lon], "speedup", "spacing_m"}
  sim:control           PUBSUB {"type": "clear"}
  sim:pods              HASH  pod name -> {"capacity", "used", "updated"}

Commands (fleet:cmd:<id>):
  {"type": "survey", "mission_id", "waypoints": [[lat, lon], ...],
   "altitude_m", "speed_ms", "trigger_distance_m"}
  {"type": "rtl"}   {"type": "land"}
"""

REGISTRY = "fleet:registry"
STATE_TTL_S = 15
TRAIL_MAX = 600
PHOTOS_MAX = 2000

SIM_SPAWN = "sim:spawn"
SIM_CONTROL = "sim:control"
SIM_PODS = "sim:pods"


def state_key(vehicle_id: str) -> str:
    return f"fleet:state:{vehicle_id}"


def trail_key(vehicle_id: str) -> str:
    return f"fleet:trail:{vehicle_id}"


def photos_key(vehicle_id: str) -> str:
    return f"fleet:photos:{vehicle_id}"


def cmd_key(vehicle_id: str) -> str:
    return f"fleet:cmd:{vehicle_id}"
