"""
Django's side of the fleet contract (see fleet/aircrop_fleet/protocol.py,
keep the key names in step). Django never talks to a drone: it writes
commands and reads telemetry in Redis; the fleet service does the MAVLink.

get_bus() returns None when FLEET_REDIS_URL is not set: the Fleet page
then shows "not enabled".
"""

import json
import time

from django.conf import settings

REGISTRY = "fleet:registry"
SIM_SPAWN = "sim:spawn"
SIM_CONTROL = "sim:control"
SIM_PODS = "sim:pods"
POD_STALE_S = 10


def _state(v):
    return f"fleet:state:{v}"


def _trail(v):
    return f"fleet:trail:{v}"


def _photos(v):
    return f"fleet:photos:{v}"


def _cmd(v):
    return f"fleet:cmd:{v}"


class FleetBus:
    def __init__(self, client):
        self.r = client

    # -- reading ------------------------------------------------------------
    def vehicles(self, trail_points=300):
        registry = {k: json.loads(v) for k, v in self.r.hgetall(REGISTRY).items()}
        out = []
        for vid in sorted(registry):
            info = registry[vid]
            raw = self.r.get(_state(vid))
            state = json.loads(raw) if raw else {"id": vid, "phase": "offline", "connected": False}
            state.update({"id": vid, "kind": info.get("kind", "real"), "label": info.get("label", vid)})
            state["trail"] = [json.loads(p) for p in self.r.lrange(_trail(vid), 0, trail_points - 1)][::-1]
            state["photo_points"] = [json.loads(p) for p in self.r.lrange(_photos(vid), 0, -1)][::-1]
            out.append(state)
        return out

    def exists(self, vehicle_id):
        return bool(self.r.hexists(REGISTRY, vehicle_id))

    def kinds(self):
        """vehicle id -> "sim" | "real" for every registered vehicle."""
        return {k: json.loads(v).get("kind", "real") for k, v in self.r.hgetall(REGISTRY).items()}

    def sim_pods(self):
        now = time.time()
        pods = []
        for name, raw in self.r.hgetall(SIM_PODS).items():
            info = json.loads(raw)
            if now - info.get("updated", 0) < POD_STALE_S:
                pods.append({"name": name, **info})
        return pods

    # -- writing ------------------------------------------------------------
    def send(self, vehicle_id, command):
        self.r.rpush(_cmd(vehicle_id), json.dumps(command))

    def spawn(self, count, home, speedup=1):
        # Chunks of at most 4, so several airfield pods share a large request.
        start = 0
        while start < count:
            n = min(4, count - start)
            self.r.rpush(SIM_SPAWN, json.dumps({"count": n, "home": home, "speedup": speedup,
                                                "start_index": start, "spacing_m": 6}))
            start += n

    def clear_sim(self):
        self.r.delete(SIM_SPAWN)
        self.r.publish(SIM_CONTROL, json.dumps({"type": "clear"}))


def get_bus():
    url = getattr(settings, "FLEET_REDIS_URL", "")
    if not url:
        return None
    import redis
    return FleetBus(redis.Redis.from_url(url, decode_responses=True, socket_timeout=3))
