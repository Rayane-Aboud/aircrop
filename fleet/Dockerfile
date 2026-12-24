# Aircrop fleet image. Two commands, two containers:
#   python -m aircrop_fleet       fleet service (MAVLink to every vehicle)
#   python -m aircrop_fleet.sim   simulated airfield (ArduPilot SITL drones)
FROM python:3.12-slim

# ArduCopter SITL: the real flight-controller firmware built for Linux, from
# ArduPilot's release server. Pinned to a release and checked by hash.
ARG COPTER_VERSION=4.7.3
ARG SITL_SHA256=37e8502e9dd7ed19f4e825c37e2992f4128d41f1cc92837c1dc07a172b62cb1e
ARG PARAMS_SHA256=5e01345b45d1c6190b28bece5638bbdd4cf1cce35e05bbbf480ab24d2b51aa0e
ADD --checksum=sha256:${SITL_SHA256} \
    https://firmware.ardupilot.org/Copter/stable-${COPTER_VERSION}/SITL_x86_64_linux_gnu/arducopter \
    /opt/ardupilot/arducopter
ADD --checksum=sha256:${PARAMS_SHA256} \
    https://raw.githubusercontent.com/ArduPilot/ardupilot/Copter-${COPTER_VERSION}/Tools/autotest/default_params/copter.parm \
    /opt/ardupilot/copter.parm
COPY aircrop-sim.parm /opt/ardupilot/aircrop-sim.parm
RUN chmod 755 /opt/ardupilot/arducopter && chmod 644 /opt/ardupilot/*.parm

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY aircrop_fleet ./aircrop_fleet

RUN useradd --uid 1000 --create-home aircrop
USER aircrop
ENV PYTHONUNBUFFERED=1
EXPOSE 9108
CMD ["python", "-m", "aircrop_fleet"]
