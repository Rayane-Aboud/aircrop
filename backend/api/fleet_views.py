"""
Fleet API: live drone state, survey planning and launch, simulation.

  GET  /api/fleet/                      vehicles (live telemetry, trails, photos), sim pods
  POST /api/fleet/plan/                 preview a survey over a land (nothing is flown)
  POST /api/fleet/missions/             plan and fly it with the chosen vehicles
  GET  /api/fleet/missions/?land=<id>   past flights
  POST /api/fleet/vehicles/<id>/command/   {"type": "rtl" | "land"}
  POST /api/fleet/sim/spawn/            {"land": id, "count": n, "speedup": 1}
  POST /api/fleet/sim/clear/
  POST /api/fleet/sim/faults/           {"vehicles": [ids] (default: all simulated),
                                         "faults": {"wind_speed": 8, "radio": "lost", ...}}
                                        or {"reset": true} to clear every fault

Agronomists, flight operators and super admins. Vehicles are shared by every operator
for now; per-organisation fleets come with the organisation model.
"""

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from accounts.permissions import IsFleetUser

from .flight_planning import SurveyParams, plan_survey
from .fleet_bus import get_bus
from .repositories import flight_missions, lands
from .sim_faults import DEFAULTS, to_params

NOT_ENABLED = Response({'enabled': False, 'error': 'The fleet service is not enabled.'},
                       status=status.HTTP_503_SERVICE_UNAVAILABLE)


def _bad(msg):
    return Response({'error': msg}, status=status.HTTP_400_BAD_REQUEST)


def _number(data, key, default, cast=float):
    value = data.get(key, default)
    try:
        return cast(value)
    except (TypeError, ValueError):
        raise ValueError(f'"{key}" must be a number')


def _params(data, drones):
    return SurveyParams(
        altitude_m=_number(data, 'altitude_m', 60),
        side_overlap=_number(data, 'side_overlap', 0.7),
        front_overlap=_number(data, 'front_overlap', 0.8),
        speed_ms=_number(data, 'speed_ms', 8),
        drones=drones,
    )


def _land(request):
    land_id = request.data.get('land')
    if not land_id:
        return None, _bad('A land id is required (field "land").')
    land = lands.get_for_user(request.user, land_id)
    if land is None:
        return None, Response({'error': 'Land not found.'}, status=status.HTTP_404_NOT_FOUND)
    return land, None


def _mission_json(m):
    return {'id': str(m.id), 'land': str(m.land_id), 'land_name': m.land.name,
            'vehicles': m.vehicles, 'params': m.params, 'stats': m.stats, 'routes': m.routes,
            'created_at': m.created_at.isoformat()}


@api_view(['GET'])
@permission_classes([IsFleetUser])
def fleet_state(request):
    bus = get_bus()
    if bus is None:
        return Response({'enabled': False, 'vehicles': [], 'sim_pods': []})
    return Response({'enabled': True, 'vehicles': bus.vehicles(), 'sim_pods': bus.sim_pods()})


@api_view(['POST'])
@permission_classes([IsFleetUser])
def plan(request):
    land, err = _land(request)
    if err:
        return err
    try:
        drones = _number(request.data, 'drones', 1, int)
        return Response(plan_survey(land.boundary, _params(request.data, drones)))
    except ValueError as exc:
        return _bad(str(exc))


@api_view(['GET', 'POST'])
@permission_classes([IsFleetUser])
def missions(request):
    if request.method == 'GET':
        qs = flight_missions.for_user(request.user, request.query_params.get('land'))[:20]
        return Response([_mission_json(m) for m in qs])

    bus = get_bus()
    if bus is None:
        return NOT_ENABLED
    land, err = _land(request)
    if err:
        return err
    vehicles = request.data.get('vehicles') or []
    if not isinstance(vehicles, list) or not vehicles or not all(isinstance(v, str) for v in vehicles):
        return _bad('Choose at least one drone (field "vehicles").')
    unknown = [v for v in vehicles if not bus.exists(v)]
    if unknown:
        return _bad(f'Unknown drone(s): {", ".join(unknown)}')
    try:
        result = plan_survey(land.boundary, _params(request.data, len(vehicles)))
    except ValueError as exc:
        return _bad(str(exc))

    # Fewer flight lines than drones: the extra drones stay on the ground.
    used = vehicles[:len(result['routes'])]
    mission = flight_missions.create(land=land, created_by=request.user, vehicles=used,
                                     params=result['params'], stats=result['stats'],
                                     routes=result['routes'])
    p = result['params']
    for vid, route in zip(used, result['routes']):
        bus.send(vid, {'type': 'survey', 'mission_id': str(mission.id),
                       'waypoints': route['waypoints'], 'altitude_m': p['altitude_m'],
                       'speed_ms': p['speed_ms'],
                       'trigger_distance_m': result['stats']['trigger_distance_m']})
    return Response(_mission_json(mission), status=status.HTTP_201_CREATED)


@api_view(['POST'])
@permission_classes([IsFleetUser])
def vehicle_command(request, vehicle_id):
    bus = get_bus()
    if bus is None:
        return NOT_ENABLED
    kind = request.data.get('type')
    if kind not in ('rtl', 'land'):
        return _bad('"type" must be "rtl" or "land".')
    if not bus.exists(vehicle_id):
        return Response({'error': 'Unknown drone.'}, status=status.HTTP_404_NOT_FOUND)
    bus.send(vehicle_id, {'type': kind})
    return Response({'sent': kind}, status=status.HTTP_202_ACCEPTED)


@api_view(['POST'])
@permission_classes([IsFleetUser])
def sim_spawn(request):
    bus = get_bus()
    if bus is None:
        return NOT_ENABLED
    land, err = _land(request)
    if err:
        return err
    if land.latitude is None or land.longitude is None:
        return _bad('The land has no location; draw its boundary first.')
    try:
        count = _number(request.data, 'count', 1, int)
        speedup = _number(request.data, 'speedup', 1, int)
    except ValueError as exc:
        return _bad(str(exc))
    if not 1 <= count <= 50:
        return _bad('Between 1 and 50 simulated drones.')
    if not bus.sim_pods():
        return Response({'error': 'No simulated airfield is running. Start it with: '
                                  'docker compose --profile simulation up -d'},
                        status=status.HTTP_503_SERVICE_UNAVAILABLE)
    home = _launch_point(land)
    bus.spawn(count, home, max(1, min(speedup, 10)))
    return Response({'spawning': count, 'home': home}, status=status.HTTP_202_ACCEPTED)


@api_view(['POST'])
@permission_classes([IsFleetUser])
def sim_clear(request):
    bus = get_bus()
    if bus is None:
        return NOT_ENABLED
    bus.clear_sim()
    return Response({'cleared': True}, status=status.HTTP_202_ACCEPTED)


@api_view(['POST'])
@permission_classes([IsFleetUser])
def sim_faults(request):
    bus = get_bus()
    if bus is None:
        return NOT_ENABLED
    reset = bool(request.data.get('reset'))
    try:
        params, normalised = to_params(DEFAULTS if reset else request.data.get('faults'))
    except ValueError as exc:
        return _bad(str(exc))

    kinds = bus.kinds()
    wanted = request.data.get('vehicles') or [v for v, k in kinds.items() if k == 'sim']
    if not isinstance(wanted, list):
        return _bad('"vehicles" must be a list of drone ids.')
    unknown = [v for v in wanted if v not in kinds]
    if unknown:
        return Response({'error': f'Unknown drone: {unknown[0]}.'}, status=status.HTTP_404_NOT_FOUND)
    real = [v for v in wanted if kinds[v] != 'sim']
    if real:
        return _bad('Faults can only be injected into simulated drones.')
    if not wanted:
        return _bad('No simulated drone is running.')

    for vid in wanted:
        bus.send(vid, {'type': 'set_params', 'params': params, 'faults': normalised, 'reset': reset})
    return Response({'vehicles': wanted, 'faults': normalised}, status=status.HTTP_202_ACCEPTED)


def _launch_point(land):
    """Just outside the field's south-west corner, where a team would set up."""
    ring = (land.boundary or {}).get('coordinates', [[]])[0]
    if ring:
        lon = min(p[0] for p in ring)
        lat = min(p[1] for p in ring)
        return [round(lat - 0.0002, 7), round(lon - 0.0002, 7)]
    return [land.latitude, land.longitude]
