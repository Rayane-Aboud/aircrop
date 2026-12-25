"""
VehicleLink: what the fleet needs from a drone, whatever carries it.

MavlinkLink speaks MAVLink 2 to any ArduPilot (or PX4) vehicle. Simulated
and real drones use the same class; only the connection URL differs:

  tcp:sim:5760                 ArduPilot SITL (the simulated airfield)
  udpin:0.0.0.0:14550          a companion computer or 4G modem sending to us
  serial:/dev/ttyUSB0:57600    a SiK / RFD900 telemetry radio on the field laptop

Everything above this module (fleet service, Django, UI) is unaware of
which one it is.
"""

import abc
import logging
import time
from dataclasses import asdict, dataclass, field

from . import missions

log = logging.getLogger(__name__)

# ArduCopter custom modes
COPTER_MODES = {0: "STABILIZE", 2: "ALT_HOLD", 3: "AUTO", 4: "GUIDED", 5: "LOITER",
                6: "RTL", 9: "LAND", 16: "POSHOLD", 17: "BRAKE", 21: "SMART_RTL"}
EKF_POS_HORIZ_ABS = 0x10
SENSOR_PREARM_CHECK = 0x10000000  # MAV_SYS_STATUS_PREARM_CHECK
MAV_MODE_FLAG_SAFETY_ARMED = 128


@dataclass
class Telemetry:
    connected: bool = False
    mode: str = ""
    armed: bool = False
    lat: float | None = None
    lon: float | None = None
    alt_m: float | None = None          # above home
    heading_deg: float | None = None
    groundspeed_ms: float | None = None
    battery_pct: int | None = None
    voltage_v: float | None = None
    gps_fix: int = 0
    satellites: int = 0
    ekf_ok: bool = False
    prearm_ok: bool = True   # the autopilot's own pre-arm checks (battery, sensors, fences…)
    mission_seq: int = 0
    mission_count: int = 0
    photos: int = 0
    last_text: str = ""
    prearm_reason: str = ""
    messages: list = field(default_factory=list)  # recent status texts: [epoch_s, text]

    @property
    def ready(self) -> bool:
        return self.located and self.prearm_ok

    @property
    def located(self) -> bool:
        return self.connected and self.ekf_ok and self.gps_fix >= 3 and self.lat is not None

    def as_dict(self):
        d = asdict(self)
        d["ready"] = self.ready
        return d


class LinkError(Exception):
    pass


class VehicleLink(abc.ABC):
    """One vehicle. Not thread-safe: one worker thread owns a link."""

    telemetry: Telemetry

    @abc.abstractmethod
    def connect(self) -> None: ...

    @abc.abstractmethod
    def close(self) -> None: ...

    @abc.abstractmethod
    def poll(self, timeout: float) -> list:
        """Read pending messages, update self.telemetry. Returns new events,
        e.g. ("photo", lat, lon)."""

    @abc.abstractmethod
    def upload_mission(self, items: list[missions.MissionItem]) -> None: ...

    @abc.abstractmethod
    def start_mission(self) -> None:
        """Arm and fly the uploaded mission."""

    @abc.abstractmethod
    def return_to_launch(self) -> None: ...

    @abc.abstractmethod
    def land(self) -> None: ...

    @abc.abstractmethod
    def set_param(self, name: str, value: float) -> None: ...


class MavlinkLink(VehicleLink):
    def __init__(self, url: str, gcs_sysid: int = 255):
        self.url = url
        self.gcs_sysid = gcs_sysid
        self.conn = None
        self.telemetry = Telemetry()
        self._last_hb_sent = 0.0
        self._last_msg = 0.0

    # -- connection -------------------------------------------------------
    def connect(self):
        from pymavlink import mavutil
        self.mavutil = mavutil
        try:
            self.conn = mavutil.mavlink_connection(self.url, source_system=self.gcs_sysid,
                                                   autoreconnect=True)
            hb = self.conn.wait_heartbeat(timeout=15)
        except Exception as exc:  # pymavlink raises plain OSErrors / SerialExceptions
            raise LinkError(f"{self.url}: {exc}") from exc
        if hb is None:
            raise LinkError(f"{self.url}: no heartbeat")
        # 4 Hz of everything ArduPilot streams (position, attitude, status, mission).
        self.conn.mav.request_data_stream_send(self.conn.target_system, self.conn.target_component,
                                               mavutil.mavlink.MAV_DATA_STREAM_ALL, 4, 1)
        self.telemetry.connected = True
        self._last_msg = time.monotonic()

    def close(self):
        if self.conn is not None:
            try:
                self.conn.close()
            except Exception:
                pass
        self.telemetry.connected = False

    # -- telemetry --------------------------------------------------------
    def poll(self, timeout):
        events = []
        now = time.monotonic()
        if now - self._last_hb_sent > 1:
            m = self.mavutil.mavlink
            self.conn.mav.heartbeat_send(m.MAV_TYPE_GCS, m.MAV_AUTOPILOT_INVALID, 0, 0, 0)
            self._last_hb_sent = now
        deadline = now + timeout
        while True:
            msg = self.conn.recv_match(blocking=True, timeout=max(0.0, deadline - time.monotonic()))
            if msg is None:
                break
            if msg.get_srcSystem() != self.conn.target_system:
                continue
            self._last_msg = time.monotonic()
            ev = self._handle(msg)
            if ev:
                events.append(ev)
            if time.monotonic() >= deadline:
                break
        self.telemetry.connected = time.monotonic() - self._last_msg < 5
        return events

    def _handle(self, msg):
        t = self.telemetry
        kind = msg.get_type()
        if kind == "HEARTBEAT":
            if msg.type == self.mavutil.mavlink.MAV_TYPE_GCS:
                return None
            t.armed = bool(msg.base_mode & MAV_MODE_FLAG_SAFETY_ARMED)
            t.mode = COPTER_MODES.get(msg.custom_mode, str(msg.custom_mode))
        elif kind == "GLOBAL_POSITION_INT":
            t.lat, t.lon = msg.lat / 1e7, msg.lon / 1e7
            t.alt_m = round(msg.relative_alt / 1000, 1)
            if msg.hdg != 65535:
                t.heading_deg = msg.hdg / 100
        elif kind == "VFR_HUD":
            t.groundspeed_ms = round(msg.groundspeed, 1)
        elif kind == "SYS_STATUS":
            t.battery_pct = msg.battery_remaining if msg.battery_remaining >= 0 else None
            t.voltage_v = round(msg.voltage_battery / 1000, 2) if msg.voltage_battery != 65535 else None
            if msg.onboard_control_sensors_present & SENSOR_PREARM_CHECK:
                t.prearm_ok = bool(msg.onboard_control_sensors_health & SENSOR_PREARM_CHECK)
        elif kind == "GPS_RAW_INT":
            t.gps_fix, t.satellites = msg.fix_type, msg.satellites_visible
        elif kind == "EKF_STATUS_REPORT":
            t.ekf_ok = bool(msg.flags & EKF_POS_HORIZ_ABS)
        elif kind == "MISSION_CURRENT":
            t.mission_seq = msg.seq
        elif kind == "CAMERA_FEEDBACK":
            t.photos += 1
            return ("photo", msg.lat / 1e7, msg.lng / 1e7)
        elif kind == "STATUSTEXT":
            text = msg.text.strip("\x00 ")
            t.last_text = text
            if text.startswith("PreArm:"):
                t.prearm_reason = text[len("PreArm:"):].strip()
            t.messages = (t.messages + [[round(time.time(), 1), text]])[-20:]
        return None

    # -- commands ---------------------------------------------------------
    def upload_mission(self, items):
        m = self.mavutil.mavlink
        sysid, compid = self.conn.target_system, self.conn.target_component
        self.conn.mav.mission_count_send(sysid, compid, len(items), m.MAV_MISSION_TYPE_MISSION)
        deadline = time.monotonic() + 10 + 0.2 * len(items)
        while time.monotonic() < deadline:
            msg = self.conn.recv_match(type=["MISSION_REQUEST_INT", "MISSION_REQUEST", "MISSION_ACK"],
                                       blocking=True, timeout=2)
            if msg is None or msg.get_srcSystem() != sysid:
                continue
            if msg.get_type() == "MISSION_ACK":
                if msg.type != m.MAV_MISSION_ACCEPTED:
                    raise LinkError(f"mission rejected (code {msg.type})")
                self.telemetry.mission_count = len(items)
                self.telemetry.mission_seq = 0
                self.telemetry.photos = 0
                return
            it = items[msg.seq]
            self.conn.mav.mission_item_int_send(
                sysid, compid, msg.seq, it.frame, it.command, 0, 1,
                it.param1, it.param2, it.param3, it.param4,
                int(it.lat * 1e7), int(it.lon * 1e7), it.alt, m.MAV_MISSION_TYPE_MISSION)
        raise LinkError("mission upload timed out")

    def _set_mode(self, name):
        self.conn.set_mode(self.conn.mode_mapping()[name])

    def start_mission(self):
        m = self.mavutil.mavlink
        self._set_mode("GUIDED")
        self.conn.arducopter_arm()
        deadline = time.monotonic() + 15
        while not self.conn.motors_armed():
            if time.monotonic() > deadline:
                raise LinkError(f"arming refused: {self.telemetry.last_text or 'no reason given'}")
            self.conn.recv_match(blocking=True, timeout=0.5)
        self._set_mode("AUTO")
        self.conn.mav.command_long_send(self.conn.target_system, self.conn.target_component,
                                        m.MAV_CMD_MISSION_START, 0, 0, 0, 0, 0, 0, 0, 0)

    def return_to_launch(self):
        self._set_mode("RTL")

    def land(self):
        self._set_mode("LAND")

    def set_param(self, name, value):
        # ArduPilot converts REAL32 to the parameter's own type.
        self.conn.mav.param_set_send(self.conn.target_system, self.conn.target_component,
                                     name.encode(), float(value),
                                     self.mavutil.mavlink.MAV_PARAM_TYPE_REAL32)


def link_for(url: str) -> VehicleLink:
    """Every URL scheme pymavlink knows (tcp, udp, udpin, serial…) is MAVLink.
    Another protocol (e.g. a DJI bridge) would get its own scheme here."""
    return MavlinkLink(url)
