import json
import math
import time
from unittest import mock

from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from accounts.models import Role, User

from .flight_planning import EARTH_R, SurveyParams, plan_survey
from .fleet_bus import FleetBus
from .models import FlightMission, Land

# ~900 m x 670 m quadrilateral near Algiers
FIELD = {'type': 'Polygon', 'coordinates': [[[3.05, 36.70], [3.06, 36.70], [3.062, 36.706],
                                             [3.051, 36.707], [3.05, 36.70]]]}


def _inside(lon, lat, ring, tol_deg=2e-5):
    """Point in polygon, with a small tolerance for points on the edge."""
    for dx in (0, tol_deg, -tol_deg):
        for dy in (0, tol_deg, -tol_deg):
            x, y, inside = lon + dx, lat + dy, False
            for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
                if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                    inside = not inside
            if inside:
                return True
    return False


class PlannerTests(SimpleTestCase):
    def test_camera_geometry(self):
        p = SurveyParams(altitude_m=60, side_overlap=0.7, front_overlap=0.8)
        self.assertAlmostEqual(p.footprint_w, 2 * 60 * math.tan(math.radians(73.7 / 2)), places=6)
        self.assertAlmostEqual(p.line_spacing_m, p.footprint_w * 0.3, places=6)
        self.assertAlmostEqual(p.trigger_distance_m, p.footprint_h * 0.2, places=6)

    def test_waypoints_stay_in_the_field(self):
        plan = plan_survey(FIELD, SurveyParams(drones=3))
        ring = FIELD['coordinates'][0]
        for route in plan['routes']:
            for lat, lon in route['waypoints']:
                self.assertTrue(_inside(lon, lat, ring), (lat, lon))

    def test_lines_cover_the_field(self):
        plan = plan_survey(FIELD, SurveyParams())
        s = plan['stats']
        self.assertAlmostEqual(s['area_ha'], 68.5, delta=1)
        # area / spacing ≈ total line length (turns add a little)
        self.assertAlmostEqual(s['total_length_m'], s['area_ha'] * 10000 / s['line_spacing_m'], delta=0.1 * s['total_length_m'])

    def test_split_between_drones_is_balanced_and_complete(self):
        one = plan_survey(FIELD, SurveyParams(drones=1))
        four = plan_survey(FIELD, SurveyParams(drones=4))
        self.assertEqual(len(four['routes']), 4)
        self.assertEqual(sum(r['lines'] for r in four['routes']), one['stats']['lines'])
        lengths = [r['length_m'] for r in four['routes']]
        self.assertLess(max(lengths) / min(lengths), 1.6)
        self.assertLess(four['stats']['duration_s'], one['stats']['duration_s'] / 2.5)

    def test_endurance(self):
        plan = plan_survey(FIELD, SurveyParams(drones=1))
        self.assertTrue(plan['routes'][0]['exceeds_endurance'])
        n = plan['stats']['min_drones']
        enough = plan_survey(FIELD, SurveyParams(drones=n))
        self.assertFalse(any(r['exceeds_endurance'] for r in enough['routes']))

    def test_more_drones_than_lines(self):
        tiny = {'type': 'Polygon', 'coordinates': [[[3.0, 36.7], [3.0006, 36.7], [3.0006, 36.7004], [3.0, 36.7004], [3.0, 36.7]]]}
        plan = plan_survey(tiny, SurveyParams(drones=10))
        self.assertGreaterEqual(len(plan['routes']), 1)
        self.assertLessEqual(len(plan['routes']), plan['stats']['lines'])

    def test_concave_field(self):
        l_shape = {'type': 'Polygon', 'coordinates': [[[3.0, 36.7], [3.01, 36.7], [3.01, 36.701], [3.002, 36.701],
                                                       [3.002, 36.709], [3.0, 36.709], [3.0, 36.7]]]}
        plan = plan_survey(l_shape, SurveyParams(drones=2))
        ring = l_shape['coordinates'][0]
        for route in plan['routes']:
            for lat, lon in route['waypoints']:
                self.assertTrue(_inside(lon, lat, ring), (lat, lon))

    def test_invalid(self):
        with self.assertRaises(ValueError):
            plan_survey(None, SurveyParams())
        with self.assertRaises(ValueError):
            plan_survey(FIELD, SurveyParams(altitude_m=300))
        with self.assertRaises(ValueError):
            plan_survey(FIELD, SurveyParams(drones=0))


class FakeRedis:
    """The few Redis commands FleetBus uses."""

    def __init__(self):
        self.h, self.kv, self.lists, self.published = {}, {}, {}, []

    def hgetall(self, k):
        return dict(self.h.get(k, {}))

    def hset(self, k, f, v):
        self.h.setdefault(k, {})[f] = v

    def hexists(self, k, f):
        return f in self.h.get(k, {})

    def get(self, k):
        return self.kv.get(k)

    def lrange(self, k, a, b):
        lst = self.lists.get(k, [])
        return lst[a:] if b == -1 else lst[a:b + 1]

    def rpush(self, k, v):
        self.lists.setdefault(k, []).append(v)

    def lpush(self, k, v):
        self.lists.setdefault(k, []).insert(0, v)

    def delete(self, *ks):
        for k in ks:
            self.lists.pop(k, None)

    def publish(self, ch, msg):
        self.published.append((ch, msg))


class FleetApiTests(TestCase):
    def setUp(self):
        self.agro = User.objects.create_user('agro', password='x', role=Role.AGRONOMIST)
        self.other = User.objects.create_user('agro2', password='x', role=Role.AGRONOMIST)
        self.farmer = User.objects.create_user('farm', password='x', role=Role.FARMER, managed_by=self.agro)
        self.land = Land.objects.create(name='F', farmer=self.farmer, agronomist=self.agro,
                                        boundary=FIELD, latitude=36.703, longitude=3.055)
        self.redis = FakeRedis()
        self.bus = FleetBus(self.redis)
        patcher = mock.patch('api.fleet_views.get_bus', return_value=self.bus)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.c = APIClient()
        self.c.force_authenticate(self.agro)
        for i in (1, 2):
            self.redis.hset('fleet:registry', f'sim-{i}', json.dumps({'url': 'tcp:x', 'kind': 'sim', 'label': f'Sim {i}'}))

    def test_state_lists_vehicles_with_telemetry(self):
        self.redis.kv['fleet:state:sim-1'] = json.dumps({'id': 'sim-1', 'phase': 'ready', 'lat': 36.7})
        self.redis.lpush('fleet:trail:sim-1', '[36.7, 3.05]')
        r = self.c.get('/api/fleet/')
        self.assertEqual(r.status_code, 200)
        v = {x['id']: x for x in r.json()['vehicles']}
        self.assertEqual(v['sim-1']['phase'], 'ready')
        self.assertEqual(v['sim-1']['trail'], [[36.7, 3.05]])
        self.assertEqual(v['sim-2']['phase'], 'offline')

    def test_plan_preview_flies_nothing(self):
        r = self.c.post('/api/fleet/plan/', {'land': str(self.land.id), 'drones': 2}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()['routes']), 2)
        self.assertFalse(any(k.startswith('fleet:cmd:') for k in self.redis.lists))

    def test_launch_sends_one_route_per_drone(self):
        r = self.c.post('/api/fleet/missions/', {'land': str(self.land.id), 'vehicles': ['sim-1', 'sim-2'],
                                                 'altitude_m': 50}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        m = FlightMission.objects.get()
        self.assertEqual(m.vehicles, ['sim-1', 'sim-2'])
        for i, vid in enumerate(m.vehicles):
            cmd = json.loads(self.redis.lists[f'fleet:cmd:{vid}'][0])
            self.assertEqual(cmd['type'], 'survey')
            self.assertEqual(cmd['altitude_m'], 50)
            self.assertEqual(cmd['waypoints'], m.routes[i]['waypoints'])
            self.assertEqual(cmd['mission_id'], str(m.id))
        self.assertEqual(len(self.c.get(f'/api/fleet/missions/?land={self.land.id}').json()), 1)

    def test_launch_rejects_unknown_drone_and_other_agronomists_land(self):
        r = self.c.post('/api/fleet/missions/', {'land': str(self.land.id), 'vehicles': ['nope']}, format='json')
        self.assertEqual(r.status_code, 400)
        c2 = APIClient()
        c2.force_authenticate(self.other)
        r = c2.post('/api/fleet/missions/', {'land': str(self.land.id), 'vehicles': ['sim-1']}, format='json')
        self.assertEqual(r.status_code, 404)
        self.assertFalse(FlightMission.objects.exists())

    def test_farmers_cannot_fly(self):
        c = APIClient()
        c.force_authenticate(self.farmer)
        self.assertEqual(c.get('/api/fleet/').status_code, 403)

    def test_commands(self):
        r = self.c.post('/api/fleet/vehicles/sim-1/command/', {'type': 'rtl'}, format='json')
        self.assertEqual(r.status_code, 202)
        self.assertEqual(json.loads(self.redis.lists['fleet:cmd:sim-1'][-1]), {'type': 'rtl'})
        self.assertEqual(self.c.post('/api/fleet/vehicles/sim-1/command/', {'type': 'flip'}, format='json').status_code, 400)
        self.assertEqual(self.c.post('/api/fleet/vehicles/x/command/', {'type': 'land'}, format='json').status_code, 404)

    def test_spawn_needs_an_airfield_and_is_chunked(self):
        r = self.c.post('/api/fleet/sim/spawn/', {'land': str(self.land.id), 'count': 6}, format='json')
        self.assertEqual(r.status_code, 503)
        self.redis.hset('sim:pods', 'pod-a', json.dumps({'capacity': 8, 'used': 0, 'updated': time.time()}))
        r = self.c.post('/api/fleet/sim/spawn/', {'land': str(self.land.id), 'count': 6}, format='json')
        self.assertEqual(r.status_code, 202)
        chunks = [json.loads(x) for x in self.redis.lists['sim:spawn']]
        self.assertEqual([c['count'] for c in chunks], [4, 2])
        self.assertEqual([c['start_index'] for c in chunks], [0, 4])
        lat, lon = r.json()['home']
        self.assertLess(lat, 36.70)   # just outside the south-west corner
        self.assertLess(lon, 3.05)

    def test_not_enabled(self):
        with mock.patch('api.fleet_views.get_bus', return_value=None):
            self.assertFalse(self.c.get('/api/fleet/').json()['enabled'])
            r = self.c.post('/api/fleet/missions/', {'land': str(self.land.id), 'vehicles': ['sim-1']}, format='json')
            self.assertEqual(r.status_code, 503)


assert EARTH_R  # imported for readers: the planner's metric frame


class SimFaultTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user('root', password='x', role=Role.SUPER_ADMIN)
        self.operator = User.objects.create_user('pilot', password='x', role=Role.OPERATOR)
        self.agro = User.objects.create_user('agro', password='x', role=Role.AGRONOMIST)
        self.farmer = User.objects.create_user('farm', password='x', role=Role.FARMER, managed_by=self.agro)
        self.land = Land.objects.create(name='F', farmer=self.farmer, agronomist=self.agro,
                                        boundary=FIELD, latitude=36.703, longitude=3.055)
        self.redis = FakeRedis()
        self.bus = FleetBus(self.redis)
        patcher = mock.patch('api.fleet_views.get_bus', return_value=self.bus)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.redis.hset('fleet:registry', 'sim-1', json.dumps({'url': 'tcp:x', 'kind': 'sim'}))
        self.redis.hset('fleet:registry', 'sim-2', json.dumps({'url': 'tcp:x', 'kind': 'sim'}))
        self.redis.hset('fleet:registry', 'real-1', json.dumps({'url': 'serial:x', 'kind': 'real'}))
        self.c = APIClient()
        self.c.force_authenticate(self.operator)

    def cmds(self, vid):
        return [json.loads(x) for x in self.redis.lists.get(f'fleet:cmd:{vid}', [])]

    def test_mapping_and_validation(self):
        from api.sim_faults import to_params
        params, norm = to_params({'wind_speed': 8, 'radio': 'lost', 'gps': 'weak'})
        self.assertEqual(params, {'SIM_WIND_SPD': 8.0, 'SIM_RC_FAIL': 1,
                                  'SIM_GPS1_ENABLE': 1, 'SIM_GPS1_NUMSATS': 5})
        self.assertEqual(norm['radio'], 'lost')
        self.assertTrue(all(k.startswith('SIM_') for k in to_params({'motor': 'failed'})[0]))
        for bad in ({'wind_speed': 40}, {'radio': 'maybe'}, {'nope': 1}, {}, {'gusts': 'x'}):
            with self.assertRaises(ValueError):
                to_params(bad)

    def test_defaults_to_every_simulated_drone_never_real(self):
        r = self.c.post('/api/fleet/sim/faults/', {'faults': {'wind_speed': 6}}, format='json')
        self.assertEqual(r.status_code, 202, r.content)
        self.assertEqual(sorted(r.json()['vehicles']), ['sim-1', 'sim-2'])
        self.assertEqual(self.cmds('sim-1')[-1]['params'], {'SIM_WIND_SPD': 6.0})
        self.assertEqual(self.cmds('real-1'), [])

    def test_real_drone_refused(self):
        r = self.c.post('/api/fleet/sim/faults/', {'vehicles': ['real-1'], 'faults': {'radio': 'lost'}}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.cmds('real-1'), [])

    def test_reset_restores_defaults(self):
        r = self.c.post('/api/fleet/sim/faults/', {'vehicles': ['sim-2'], 'reset': True}, format='json')
        self.assertEqual(r.status_code, 202)
        cmd = self.cmds('sim-2')[-1]
        self.assertTrue(cmd['reset'])
        self.assertEqual(cmd['params']['SIM_RC_FAIL'], 0)
        self.assertEqual(cmd['params']['SIM_GPS1_ENABLE'], 1)

    def test_operator_flies_any_field_but_sees_no_reports(self):
        self.assertEqual(self.c.get('/api/fleet/').status_code, 200)
        lands = self.c.get('/api/lands/').json()['results']
        self.assertEqual([l['name'] for l in lands], ['F'])
        r = self.c.post('/api/fleet/plan/', {'land': str(self.land.id), 'drones': 1}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.c.get('/api/reports/').json()['results'], [])
        self.assertEqual(self.c.patch(f'/api/lands/{self.land.id}/', {'name': 'x'}, format='json').status_code, 403)
        self.assertEqual(self.c.get('/api/users/').status_code, 403)

    def test_farmer_cannot_inject(self):
        c = APIClient()
        c.force_authenticate(self.farmer)
        self.assertEqual(c.post('/api/fleet/sim/faults/', {'reset': True}, format='json').status_code, 403)

    def test_admin_creates_operator(self):
        c = APIClient()
        c.force_authenticate(self.admin)
        r = c.post('/api/users/', {'username': 'op2', 'password': 'pass12345', 'role': 'operator'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(User.objects.get(username='op2').role, Role.OPERATOR)
