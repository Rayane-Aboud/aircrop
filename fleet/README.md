# Aircrop fleet

Flies survey missions over a field with one or many drones, real or simulated.

```
Fleet page (React) ──► Django: plans flight lines, permissions, history
                          │  Redis (commands, telemetry)
                          ▼
                     fleet service ──MAVLink──► drone (real or simulated)
                                                  ▲
                     sim (airfield) ── runs ArduPilot SITL instances
```

- **`aircrop_fleet/link.py`** is the only code that talks to a drone. `MavlinkLink`
  works with any ArduPilot (or PX4) vehicle. A simulated drone and a real one
  differ only by their connection URL.
- **`aircrop_fleet/service.py`** runs one worker per vehicle in the registry. It
  uploads missions, arms the drone, and publishes telemetry, flight trails and photo positions.
- **`aircrop_fleet/sim.py`** is the simulated airfield. It runs the real ArduCopter
  firmware (SITL, version pinned in the Dockerfile) with a physics model.
  Each container holds 8 drones; add containers for more.
- **`backend/api/flight_planning.py`** splits a field boundary into flight lines
  parallel to its longest edge, spaced for the side overlap, and shares them
  between N drones. It also warns when a route won't fit on one battery.
- The Redis contract is described in `aircrop_fleet/protocol.py`.

## Running the simulation

```bash
docker compose --profile simulation up -d                 # 8 drones max
docker compose --profile simulation up -d --scale sim=3   # 24
```
On the Fleet page: choose a field, press **Spawn at this field**, wait about 40 s for
GPS lock, choose the drones, then press **Launch survey**. "Sim speed 5×" runs
the simulation five times faster.

On Kubernetes, add `components/simulation` to a target (the `local` target already has it).

## Plugging in a real drone

Nothing changes in the code. What you need:

1. **Flight controller running ArduCopter 4.5 or later**, for example a Pixhawk 6C or
   Cube Orange+, with GPS. Set it up with Mission Planner as usual (calibration,
   failsafes, geofence). Most survey quadcopters built on ArduPilot qualify.
   DJI drones don't speak MAVLink; they would need their own `VehicleLink`
   implementation (DJI Mobile/Cloud SDK) under a new URL scheme in `link_for()`.
2. **A link to the fleet service**, one of:
   - *Telemetry radio* (SiK 433 MHz / RFD900x). Plug the ground radio into the field laptop:
     `FLEET_VEHICLES="dz-01=serial:/dev/ttyUSB0:57600"`, and in `docker-compose.yml`
     give the `fleet` service `devices: ["/dev/ttyUSB0:/dev/ttyUSB0"]`. Works without internet,
     which suits the edge laptop.
   - *4G* (a companion computer such as a Raspberry Pi with mavlink-router, sending to the laptop or
     the cloud): `FLEET_VEHICLES="dz-01=udpin:0.0.0.0:14550"`.
   - *Several drones*: one entry each, with a distinct `SYSID_THISMAV` on each drone.
3. **Camera triggering**: set `CAM1_TYPE` (servo, relay or MAVLink) so
   `DO_SET_CAM_TRIGG_DIST` fires the camera. Each photo position is then reported
   (`CAMERA_FEEDBACK`) and shown on the map. The photos go to the orthomosaic
   (WebODM) as they do today.
4. **Check the plan on the simulator first**: same field, same parameters.

Before flying in Algeria, get the authorisations required to import and
operate drones. Fly within visual line of sight, below the legal ceiling (the
planner limits altitude to 120 m), with geofence and battery/GCS failsafes
configured on every drone.

## Safety built in
- A survey starts only when the autopilot's own pre-arm checks pass (GPS, EKF,
  battery…). The Fleet page shows the reason when they fail.
- Every mission ends with a return to launch (RTL). The **Return home** and **Land now**
  buttons act immediately.
- The fleet sends a GCS heartbeat each second, so ArduPilot's GCS failsafe
  (`FS_GCS_ENABLE`) can bring a drone home if the link is lost.

## Tests
```bash
python -m unittest discover -s tests -t .          # in fleet/
python manage.py test api.test_fleet --settings=config.settings_test   # in backend/
```
