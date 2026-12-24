"""
Survey mission as a list of MAVLink mission items, independent of the link.

ArduPilot convention: item 0 is the home position (overwritten by the
vehicle at arming). Then: take off, set speed, start distance-based camera
triggering, fly the waypoints, stop triggering, return to launch.
"""

from dataclasses import dataclass

# MAV_CMD / MAV_FRAME values (common.xml), so this module needs no pymavlink.
NAV_WAYPOINT = 16
NAV_RETURN_TO_LAUNCH = 20
NAV_TAKEOFF = 22
DO_CHANGE_SPEED = 178
DO_SET_CAM_TRIGG_DIST = 206
FRAME_GLOBAL = 0
FRAME_GLOBAL_RELATIVE_ALT = 3
FRAME_MISSION = 2

MAX_ITEMS = 700  # stays inside the mission storage of common flight controllers


@dataclass(frozen=True)
class MissionItem:
    command: int
    frame: int = FRAME_GLOBAL_RELATIVE_ALT
    param1: float = 0
    param2: float = 0
    param3: float = 0
    param4: float = 0
    lat: float = 0
    lon: float = 0
    alt: float = 0


def survey_items(home, waypoints, altitude_m, speed_ms, trigger_distance_m):
    """home: (lat, lon); waypoints: [(lat, lon), ...] in flight order."""
    if not waypoints:
        raise ValueError("survey without waypoints")
    if not 5 <= altitude_m <= 120:
        raise ValueError("altitude must be between 5 and 120 m")
    lat0, lon0 = home
    items = [
        MissionItem(NAV_WAYPOINT, FRAME_GLOBAL, lat=lat0, lon=lon0),
        MissionItem(NAV_TAKEOFF, lat=lat0, lon=lon0, alt=altitude_m),
        # param1 = 1: ground speed
        MissionItem(DO_CHANGE_SPEED, FRAME_MISSION, param1=1, param2=speed_ms, param3=-1),
    ]
    # Fly to the first point before triggering, so transit photos are skipped.
    first, rest = waypoints[0], waypoints[1:]
    items.append(MissionItem(NAV_WAYPOINT, lat=first[0], lon=first[1], alt=altitude_m))
    if trigger_distance_m > 0:
        items.append(MissionItem(DO_SET_CAM_TRIGG_DIST, FRAME_MISSION, param1=trigger_distance_m, param3=1))
    items += [MissionItem(NAV_WAYPOINT, lat=a, lon=b, alt=altitude_m) for a, b in rest]
    if trigger_distance_m > 0:
        items.append(MissionItem(DO_SET_CAM_TRIGG_DIST, FRAME_MISSION, param1=0))
    items.append(MissionItem(NAV_RETURN_TO_LAUNCH, FRAME_MISSION))
    if len(items) > MAX_ITEMS:
        raise ValueError(f"mission has {len(items)} items, more than {MAX_ITEMS}")
    return items
