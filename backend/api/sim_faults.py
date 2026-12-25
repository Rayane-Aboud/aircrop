"""
Simulation scenarios: faults injected into simulated drones.

Each fault maps to ArduPilot SITL parameters (names checked against
ArduCopter 4.7.3). The simulated drone then reacts exactly as its firmware
would on a real aircraft: radio loss triggers the radio failsafe, a sagging
battery the battery failsafe, and so on. That is the point: operators
rehearse the real behaviour, not an animation.

Only SIM_* parameters are ever written, and only to vehicles registered as
simulated; the fleet worker refuses them for real drones as well.
"""

# name -> (kind, default, extra)  kind: "range" (min, max) or "choice" {value: params}
FAULTS = {
    "wind_speed": ("range", 0, (0, 15)),        # m/s, steady wind
    "wind_dir": ("range", 180, (0, 359)),       # degrees, where the wind comes from
    "gusts": ("range", 0, (0, 5)),              # m/s, turbulence amplitude
    "gps": ("choice", "ok", {
        "ok": {"SIM_GPS1_ENABLE": 1, "SIM_GPS1_NUMSATS": 10},
        "weak": {"SIM_GPS1_ENABLE": 1, "SIM_GPS1_NUMSATS": 5},
        "lost": {"SIM_GPS1_ENABLE": 0, "SIM_GPS1_NUMSATS": 10},
    }),
    "compass": ("choice", "ok", {"ok": {"SIM_MAG1_FAIL": 0}, "failed": {"SIM_MAG1_FAIL": 1}}),
    "radio": ("choice", "ok", {"ok": {"SIM_RC_FAIL": 0}, "lost": {"SIM_RC_FAIL": 1}}),
    # Full-charge voltage. Under flight load the pack sags ~0.4 V, so "low"
    # lands between BATT_LOW_VOLT (10.5) and BATT_CRT_VOLT (10.0) -> return
    # home, and "critical" below 10.0 -> land now (aircrop-sim.parm).
    "battery": ("choice", "ok", {"ok": {"SIM_BATT_VOLTAGE": 12.6},
                                 "low": {"SIM_BATT_VOLTAGE": 10.8},
                                 "critical": {"SIM_BATT_VOLTAGE": 10.2}}),
    "motor": ("choice", "ok", {
        "ok": {"SIM_ENGINE_FAIL": 0, "SIM_ENGINE_MUL": 1},
        "failed": {"SIM_ENGINE_FAIL": 1, "SIM_ENGINE_MUL": 0},
    }),
}

_RANGE_PARAM = {"wind_speed": "SIM_WIND_SPD", "wind_dir": "SIM_WIND_DIR", "gusts": "SIM_WIND_TURB"}

DEFAULTS = {name: spec[1] for name, spec in FAULTS.items()}


def to_params(faults):
    """
    Validate a (partial) fault set and return (params, normalised).
    Raises ValueError with a readable message on bad input.
    """
    if not isinstance(faults, dict) or not faults:
        raise ValueError('"faults" must be a non-empty object.')
    params, normalised = {}, {}
    for name, value in faults.items():
        if name not in FAULTS:
            raise ValueError(f'Unknown fault "{name}". Known: {", ".join(FAULTS)}.')
        kind, _default, extra = FAULTS[name]
        if kind == "range":
            try:
                number = float(value)
            except (TypeError, ValueError):
                raise ValueError(f'"{name}" must be a number.') from None
            lo, hi = extra
            if not lo <= number <= hi:
                raise ValueError(f'"{name}" must be between {lo} and {hi}.')
            params[_RANGE_PARAM[name]] = number
            normalised[name] = number
        else:
            if value not in extra:
                raise ValueError(f'"{name}" must be one of: {", ".join(extra)}.')
            params.update(extra[value])
            normalised[name] = value
    return params, normalised
