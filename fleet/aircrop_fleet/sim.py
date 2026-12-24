"""
Simulated airfield: runs ArduPilot SITL instances (the real ArduCopter
firmware with a physics model) and registers them as vehicles. The fleet
service then talks to them over MAVLink exactly as it would to real drones.

Scaling: each pod runs up to SIM_CAPACITY drones and only takes a spawn
request when it has room, so more pods means more drones:
  docker compose up --scale sim=3      kubectl scale deploy/sim --replicas=3

  python -m aircrop_fleet.sim
"""

import json
import logging
import math
import os
import shutil
import signal
import socket
import subprocess
import threading
import time

import redis

from . import protocol as P

log = logging.getLogger("aircrop_sim")

SITL_BIN = os.environ.get("SITL_BIN", "/opt/ardupilot/arducopter")
SITL_PARAMS = os.environ.get("SITL_PARAMS", "/opt/ardupilot/copter.parm")
EXTRA_PARAMS = os.environ.get("SITL_EXTRA_PARAMS", "/opt/ardupilot/aircrop-sim.parm")
WORK = os.environ.get("SITL_WORKDIR", "/tmp/sitl")
CAPACITY = int(os.environ.get("SIM_CAPACITY", "8"))
POD = os.environ.get("POD_NAME") or socket.gethostname()
# Address the fleet service uses to reach this pod: pod IP on Kubernetes,
# the container hostname on Docker Compose.
ADVERTISE = os.environ.get("SIM_ADVERTISE_HOST") or socket.gethostbyname(socket.gethostname())
EARTH_R = 6378137.0
POD_STALE_S = 10


def offset(lat, lon, east_m, north_m):
    dlat = north_m / EARTH_R
    dlon = east_m / (EARTH_R * math.cos(math.radians(lat)))
    return lat + math.degrees(dlat), lon + math.degrees(dlon)


class Airfield:
    def __init__(self, r):
        self.r = r
        self.slots: dict[int, tuple[subprocess.Popen, str]] = {}
        self.lock = threading.Lock()

    def free(self):
        with self.lock:
            self._reap()
            return CAPACITY - len(self.slots)

    def _reap(self):
        for slot, (proc, vid) in list(self.slots.items()):
            if proc.poll() is not None:
                log.warning("%s exited (%s)", vid, proc.returncode)
                self.r.hdel(P.REGISTRY, vid)
                del self.slots[slot]

    def spawn(self, req):
        count = int(req.get("count", 1))
        lat, lon = req["home"][:2]
        spacing = float(req.get("spacing_m", 6))
        speedup = max(1, min(int(req.get("speedup", 1)), 10))
        start_index = int(req.get("start_index", 0))
        with self.lock:
            free_slots = [s for s in range(CAPACITY) if s not in self.slots]
            for n in range(min(count, len(free_slots))):
                slot = free_slots[n]
                i = start_index + n
                # A row of drones along the edge of the field, 'spacing' apart.
                hlat, hlon = offset(lat, lon, (i % 10) * spacing, -(i // 10) * spacing)
                vid = f"sim-{POD[-5:]}-{slot + 1}"
                wd = os.path.join(WORK, str(slot))
                shutil.rmtree(wd, ignore_errors=True)
                os.makedirs(wd)
                cmd = [SITL_BIN, "-w", "--model", "quad", "--speedup", str(speedup),
                       "--home", f"{hlat:.7f},{hlon:.7f},0,0",
                       "--defaults", f"{SITL_PARAMS},{EXTRA_PARAMS}",
                       "-I", str(slot), "--sysid", str(slot + 1)]
                proc = subprocess.Popen(cmd, cwd=wd, stdout=open(os.path.join(wd, "sitl.log"), "w"),
                                        stderr=subprocess.STDOUT)
                self.slots[slot] = (proc, vid)
                self.r.hset(P.REGISTRY, vid, json.dumps({
                    "url": f"tcp:{ADVERTISE}:{5760 + 10 * slot}", "kind": "sim",
                    "label": f"Sim {i + 1}", "pod": POD}))
                log.info("spawned %s at %.6f,%.6f (slot %d)", vid, hlat, hlon, slot)
            rest = count - min(count, len(free_slots))
        if rest > 0:  # another pod takes the remainder
            self.r.rpush(P.SIM_SPAWN, json.dumps({**req, "count": rest,
                                                  "start_index": start_index + count - rest}))

    def clear(self):
        with self.lock:
            for proc, vid in self.slots.values():
                self.r.hdel(P.REGISTRY, vid)
                proc.terminate()
            for proc, _ in self.slots.values():
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    proc.kill()
            self.slots.clear()
        log.info("cleared")

    def heartbeat(self):
        now = time.time()
        self.r.hset(P.SIM_PODS, POD, json.dumps({"capacity": CAPACITY, "used": CAPACITY - self.free(),
                                                 "updated": now}))
        self._collect_orphans(now)

    def _collect_orphans(self, now):
        """Remove simulated drones whose airfield stopped (pod restarted or deleted)."""
        alive = {name for name, raw in self.r.hgetall(P.SIM_PODS).items()
                 if now - json.loads(raw).get("updated", 0) < POD_STALE_S}
        for name in set(self.r.hkeys(P.SIM_PODS)) - alive:
            self.r.hdel(P.SIM_PODS, name)
        for vid, raw in self.r.hgetall(P.REGISTRY).items():
            info = json.loads(raw)
            if info.get("kind") == "sim" and info.get("pod") not in alive:
                log.info("removing orphan %s (airfield %s is gone)", vid, info.get("pod"))
                self.r.hdel(P.REGISTRY, vid)


def main():
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"),
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    r = redis.Redis.from_url(os.environ.get("FLEET_REDIS_URL", "redis://redis:6379/0"),
                             decode_responses=True)
    field = Airfield(r)
    stop = threading.Event()

    def on_signal(*_):
        stop.set()
    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)

    def control():
        ps = r.pubsub(ignore_subscribe_messages=True)
        ps.subscribe(P.SIM_CONTROL)
        while not stop.is_set():
            msg = ps.get_message(timeout=1)
            if msg and json.loads(msg["data"]).get("type") == "clear":
                field.clear()
    threading.Thread(target=control, daemon=True).start()

    log.info("airfield %s ready, capacity %d, advertising %s", POD, CAPACITY, ADVERTISE)
    while not stop.is_set():
        field.heartbeat()
        if field.free() <= 0:
            stop.wait(2)
            continue
        item = r.blpop([P.SIM_SPAWN], timeout=2)
        if item:
            try:
                field.spawn(json.loads(item[1]))
            except (KeyError, ValueError, TypeError) as exc:
                log.warning("bad spawn request: %s", exc)
    field.clear()
    r.hdel(P.SIM_PODS, POD)


if __name__ == "__main__":
    main()
