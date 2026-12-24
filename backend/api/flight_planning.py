"""
Survey flight planning: a land boundary → lawnmower flight lines → split
between N drones.

Pure functions (no Django, no I/O), so the same plan can be previewed in
the UI, tested, and sent to real or simulated drones.

Geometry: the polygon is projected to local metres around its centroid
(equirectangular, accurate to well under 1 % for fields of a few km), then
rotated so its longest edge is horizontal: flight lines parallel to the
longest edge mean fewer turns. Lines are spaced from the camera footprint
and the side overlap; photos are triggered every `trigger_distance_m`, set
from the forward overlap.
"""

import math
from dataclasses import dataclass, field

EARTH_R = 6378137.0


@dataclass(frozen=True)
class Camera:
    """Defaults: a typical 1-inch 20 MP survey camera (e.g. on a DJI P4 / Mavic 3E class drone)."""
    hfov_deg: float = 73.7
    vfov_deg: float = 53.1
    image_width_px: int = 5472


@dataclass
class SurveyParams:
    altitude_m: float = 60
    side_overlap: float = 0.70
    front_overlap: float = 0.80
    speed_ms: float = 8
    drones: int = 1
    endurance_s: float = 1200  # usable flight time on one battery (20 min, with reserve)
    camera: Camera = field(default_factory=Camera)

    def validate(self):
        if not 20 <= self.altitude_m <= 120:
            raise ValueError("altitude must be between 20 and 120 m (legal ceiling)")
        if not 0.3 <= self.side_overlap <= 0.9 or not 0.3 <= self.front_overlap <= 0.95:
            raise ValueError("overlaps must be between 30 % and 90-95 %")
        if not 2 <= self.speed_ms <= 15:
            raise ValueError("speed must be between 2 and 15 m/s")
        if not 1 <= self.drones <= 50:
            raise ValueError("between 1 and 50 drones")

    @property
    def footprint_w(self):
        return 2 * self.altitude_m * math.tan(math.radians(self.camera.hfov_deg) / 2)

    @property
    def footprint_h(self):
        return 2 * self.altitude_m * math.tan(math.radians(self.camera.vfov_deg) / 2)

    @property
    def line_spacing_m(self):
        return self.footprint_w * (1 - self.side_overlap)

    @property
    def trigger_distance_m(self):
        return self.footprint_h * (1 - self.front_overlap)

    @property
    def gsd_cm(self):
        return 100 * self.footprint_w / self.camera.image_width_px


class _Frame:
    """Local metric frame: lon/lat <-> x/y metres, rotated by `angle`."""

    def __init__(self, lat0, lon0, angle=0.0):
        self.lat0, self.lon0 = lat0, lon0
        self.k = math.cos(math.radians(lat0))
        self.c, self.s = math.cos(-angle), math.sin(-angle)

    def to_xy(self, lon, lat):
        x = math.radians(lon - self.lon0) * EARTH_R * self.k
        y = math.radians(lat - self.lat0) * EARTH_R
        return x * self.c - y * self.s, x * self.s + y * self.c

    def to_latlon(self, x, y):
        # inverse rotation
        xr, yr = x * self.c + y * self.s, -x * self.s + y * self.c
        lat = self.lat0 + math.degrees(yr / EARTH_R)
        lon = self.lon0 + math.degrees(xr / (EARTH_R * self.k))
        return lat, lon


def _ring(boundary):
    if not boundary or boundary.get("type") != "Polygon" or not boundary.get("coordinates"):
        raise ValueError("the land has no boundary; draw it on the map first")
    ring = [(float(p[0]), float(p[1])) for p in boundary["coordinates"][0]]
    if len(ring) > 1 and ring[0] == ring[-1]:
        ring = ring[:-1]
    if len(ring) < 3:
        raise ValueError("the boundary needs at least 3 points")
    return ring


def _line_segments(poly, y):
    """Intersections of the horizontal line at y with the polygon, as (x0, x1) pairs."""
    xs = []
    n = len(poly)
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
        if (y1 <= y < y2) or (y2 <= y < y1):
            xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
    xs.sort()
    return [(xs[i], xs[i + 1]) for i in range(0, len(xs) - 1, 2) if xs[i + 1] - xs[i] > 1]


def _split(lines, n):
    """Contiguous groups of lines with roughly equal flight length."""
    lengths = [sum(b - a for a, b in segs) for _, segs in lines]
    total = sum(lengths)
    groups, current, acc = [], [], 0.0
    for line, length in zip(lines, lengths):
        current.append(line)
        acc += length
        remaining_groups = n - len(groups) - 1
        if remaining_groups > 0 and acc >= total * (len(groups) + 1) / n:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    return groups


def _route_duration(group, params):
    length = sum(abs(b - a) for _, segs in group for a, b in segs)
    length += sum(abs(group[i + 1][0] - group[i][0]) for i in range(len(group) - 1))
    return length / params.speed_ms + 6 * len(group) + 2 * params.altitude_m / 2.5 + 60


def _min_drones(lines, params):
    for n in range(1, min(50, len(lines)) + 1):
        if all(_route_duration(g, params) <= params.endurance_s for g in _split(lines, n)):
            return n
    return None  # even one line per drone is too long: lower the overlap or raise the altitude


def plan_survey(boundary, params: SurveyParams):
    """Return {"stats": {...}, "routes": [{"waypoints": [[lat, lon], ...], ...}, ...]}."""
    params.validate()
    ring = _ring(boundary)
    lat0 = sum(p[1] for p in ring) / len(ring)
    lon0 = sum(p[0] for p in ring) / len(ring)
    flat = _Frame(lat0, lon0)
    pts = [flat.to_xy(lon, lat) for lon, lat in ring]
    # Rotate so the longest edge is horizontal.
    best = max(range(len(pts)), key=lambda i: math.dist(pts[i], pts[(i + 1) % len(pts)]))
    (ax, ay), (bx, by) = pts[best], pts[(best + 1) % len(pts)]
    frame = _Frame(lat0, lon0, math.atan2(by - ay, bx - ax))
    poly = [frame.to_xy(lon, lat) for lon, lat in ring]

    spacing = params.line_spacing_m
    ys = [p[1] for p in poly]
    y, lines = min(ys) + spacing / 2, []
    while y < max(ys):
        segs = _line_segments(poly, y)
        if segs:
            lines.append((y, segs))
        y += spacing
    if not lines:  # field narrower than one line spacing: fly its middle
        mid = (min(ys) + max(ys)) / 2
        lines = [(mid, _line_segments(poly, mid))]

    n = min(params.drones, len(lines))
    routes = []
    for group in _split(lines, n):
        wps, length, reverse = [], 0.0, False
        for y, segs in group:
            ordered = segs[::-1] if reverse else segs
            for a, b in ordered:
                a, b = (b, a) if reverse else (a, b)
                if wps:
                    length += math.dist(wps[-1], (a, y))
                wps += [(a, y), (b, y)]
                length += abs(b - a)
            reverse = not reverse
        photos = int(sum(abs(b - a) for _, segs in group for a, b in segs) / params.trigger_distance_m) + len(group)
        routes.append({
            "waypoints": [[round(v, 7) for v in frame.to_latlon(x, yy)] for x, yy in wps],
            "length_m": round(length),
            "lines": len(group),
            "photos": photos,
            # cruise + ~6 s per turn + climb/descent and transit allowance
            "duration_s": round(length / params.speed_ms + 6 * len(group) + 2 * params.altitude_m / 2.5 + 60),
        })
        routes[-1]["exceeds_endurance"] = routes[-1]["duration_s"] > params.endurance_s

    area_m2 = abs(sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
                      for i in range(len(poly)))) / 2
    return {
        "stats": {
            "area_ha": round(area_m2 / 10000, 2),
            "line_spacing_m": round(spacing, 1),
            "trigger_distance_m": round(params.trigger_distance_m, 1),
            "gsd_cm": round(params.gsd_cm, 2),
            "lines": len(lines),
            "drones": len(routes),
            "photos": sum(r["photos"] for r in routes),
            "total_length_m": sum(r["length_m"] for r in routes),
            # drones fly in parallel: the survey takes as long as the longest route
            "duration_s": max(r["duration_s"] for r in routes),
            "endurance_s": params.endurance_s,
            # fewest drones whose routes all fit on one battery
            "min_drones": _min_drones(lines, params),
        },
        "params": {"altitude_m": params.altitude_m, "side_overlap": params.side_overlap,
                   "front_overlap": params.front_overlap, "speed_ms": params.speed_ms},
        "routes": routes,
    }
