"""
Fleet service: one worker thread per registered vehicle.

The registry (Redis hash fleet:registry) is the source of truth for which
vehicles exist. The simulated airfield adds and removes its drones there;
real drones are added from FLEET_VEHICLES (id=url,...) at start, e.g.
FLEET_VEHICLES="dz-01=serial:/dev/ttyUSB0:57600". Every second the service
reconciles workers with the registry.

  python -m aircrop_fleet
"""

import json
import logging
import os
import signal
import threading
import time

import redis
from prometheus_client import Gauge, start_http_server

from . import protocol as P
from .link import LinkError, link_for
from .missions import survey_items

log = logging.getLogger("aircrop_fleet")

G_CONNECTED = Gauge("fleet_vehicle_connected", "1 when the vehicle link is up", ["vehicle", "kind"])
G_ARMED = Gauge("fleet_vehicle_armed", "1 when armed", ["vehicle", "kind"])
G_BATTERY = Gauge("fleet_vehicle_battery_percent", "Battery remaining", ["vehicle", "kind"])
G_VEHICLES = Gauge("fleet_vehicles", "Vehicles in the registry")


def phase(t, cmd_error):
    """One word for the UI, derived from telemetry."""
    if cmd_error:
        return "error"
    if not t.connected:
        return "offline"
    if not t.armed:
        if not t.located:
            return "initialising"
        return "ready" if t.prearm_ok else "blocked"
    if t.mode == "RTL":
        return "returning"
    if t.mode == "LAND":
        return "landing"
    if t.mode == "AUTO" and t.mission_count:
        if t.mission_seq >= t.mission_count - 1:
            return "returning"
        return "surveying" if t.mission_seq >= 3 else "taking off"
    return "flying"


class VehicleWorker(threading.Thread):
    def __init__(self, vid, info, r):
        super().__init__(name=f"vehicle-{vid}", daemon=True)
        self.vid, self.info, self.r = vid, info, r
        self.kind = info.get("kind", "real")
        self.stop_event = threading.Event()
        self.link = None
        self.pending = None      # survey waiting for the vehicle to be ready
        self.mission_id = None
        self.error = ""
        self.faults = {}         # active simulation faults (simulated drones only)
        self._last_state = self._last_trail = 0.0

    # -- loop -------------------------------------------------------------
    def run(self):
        backoff = 1
        while not self.stop_event.is_set():
            try:
                self.link = link_for(self.info["url"])
                self.link.connect()
                log.info("%s connected (%s)", self.vid, self.info["url"])
                backoff = 1
                self._loop()
            except LinkError as exc:
                log.warning("%s: %s", self.vid, exc)
            except Exception:
                log.exception("%s: worker crashed, reconnecting", self.vid)
            finally:
                if self.link:
                    self.link.close()
                self._publish(force=True)
            self.stop_event.wait(backoff)
            backoff = min(backoff * 2, 30)
        self._labels_cleanup()

    def _loop(self):
        while not self.stop_event.is_set():
            for ev in self.link.poll(timeout=0.2):
                if ev[0] == "photo":
                    self.r.lpush(P.photos_key(self.vid), json.dumps([ev[1], ev[2]]))
                    self.r.ltrim(P.photos_key(self.vid), 0, P.PHOTOS_MAX - 1)
            self._commands()
            self._publish()

    # -- commands ---------------------------------------------------------
    def _commands(self):
        raw = self.r.lpop(P.cmd_key(self.vid))
        if raw:
            try:
                cmd = json.loads(raw)
            except ValueError:
                cmd = {}
            log.info("%s: command %s", self.vid, cmd.get("type"))
            if cmd.get("type") == "survey":
                self.pending, self.error = cmd, ""
            elif cmd.get("type") == "rtl":
                self.pending = None
                self._safe(self.link.return_to_launch)
            elif cmd.get("type") == "land":
                self.pending = None
                self._safe(self.link.land)
            elif cmd.get("type") == "set_params":
                self._set_params(cmd)
        t = self.link.telemetry
        if self.pending and t.ready and not t.armed:
            cmd, self.pending = self.pending, None
            self.r.delete(P.trail_key(self.vid), P.photos_key(self.vid))
            items = survey_items((t.lat, t.lon), cmd["waypoints"], cmd["altitude_m"],
                                 cmd.get("speed_ms", 8), cmd.get("trigger_distance_m", 0))
            self.mission_id = cmd.get("mission_id")
            if self._safe(lambda: self.link.upload_mission(items)):
                self._safe(self.link.start_mission)

    def _set_params(self, cmd):
        """Simulation faults. Never for a real drone, never a non-SIM_ parameter."""
        if self.kind != "sim":
            log.warning("%s: refused set_params on a real drone", self.vid)
            return
        params = {k: v for k, v in (cmd.get("params") or {}).items() if k.startswith("SIM_")}
        for name, value in params.items():
            if not self._safe(lambda n=name, v=value: self.link.set_param(n, v)):
                return
        if cmd.get("reset"):
            self.faults = {}
        else:
            self.faults.update(cmd.get("faults") or {})

    def _safe(self, fn):
        try:
            fn()
            return True
        except (LinkError, KeyError, ValueError) as exc:
            self.error = str(exc)
            log.warning("%s: %s", self.vid, exc)
            return False

    # -- state ------------------------------------------------------------
    def _publish(self, force=False):
        now = time.monotonic()
        if not force and now - self._last_state < 0.5:
            return
        self._last_state = now
        t = self.link.telemetry if self.link else None
        state = {"id": self.vid, "kind": self.kind, "label": self.info.get("label", self.vid),
                 "phase": phase(t, self.error) if t else "offline", "error": self.error,
                 "mission_id": self.mission_id, "pending_mission": bool(self.pending),
                 "faults": self.faults,
                 "updated": time.time()}
        if t:
            state.update(t.as_dict())
            if t.armed and t.lat is not None and now - self._last_trail > 2:
                self._last_trail = now
                self.r.lpush(P.trail_key(self.vid), json.dumps([round(t.lat, 7), round(t.lon, 7)]))
                self.r.ltrim(P.trail_key(self.vid), 0, P.TRAIL_MAX - 1)
            labels = (self.vid, self.kind)
            G_CONNECTED.labels(*labels).set(int(t.connected))
            G_ARMED.labels(*labels).set(int(t.armed))
            if t.battery_pct is not None:
                G_BATTERY.labels(*labels).set(t.battery_pct)
        self.r.set(P.state_key(self.vid), json.dumps(state), ex=P.STATE_TTL_S)

    def _labels_cleanup(self):
        for g in (G_CONNECTED, G_ARMED, G_BATTERY):
            try:
                g.remove(self.vid, self.kind)
            except KeyError:
                pass


def register_static(r):
    """FLEET_VEHICLES="id=url,id2=url2": real drones known in advance."""
    for entry in filter(None, os.environ.get("FLEET_VEHICLES", "").split(",")):
        vid, _, url = entry.partition("=")
        if vid and url:
            r.hset(P.REGISTRY, vid.strip(), json.dumps({"url": url.strip(), "kind": "real",
                                                         "label": vid.strip()}))


def main():
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"),
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    r = redis.Redis.from_url(os.environ.get("FLEET_REDIS_URL", "redis://redis:6379/0"),
                             decode_responses=True)
    start_http_server(int(os.environ.get("METRICS_PORT", "9108")))
    register_static(r)
    workers: dict[str, VehicleWorker] = {}
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    log.info("fleet service started")
    while not stop.is_set():
        try:
            registry = {k: json.loads(v) for k, v in r.hgetall(P.REGISTRY).items()}
        except redis.RedisError as exc:
            log.warning("redis: %s", exc)
            stop.wait(2)
            continue
        for vid, info in registry.items():
            w = workers.get(vid)
            if w is None or not w.is_alive() or w.info.get("url") != info.get("url"):
                if w:
                    w.stop_event.set()
                workers[vid] = VehicleWorker(vid, info, r)
                workers[vid].start()
        for vid in list(workers):
            if vid not in registry:
                workers.pop(vid).stop_event.set()
                r.delete(P.state_key(vid))
        G_VEHICLES.set(len(registry))
        stop.wait(1)
    for w in workers.values():
        w.stop_event.set()
