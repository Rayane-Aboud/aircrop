import unittest

from aircrop_fleet import missions as M
from aircrop_fleet.link import Telemetry
from aircrop_fleet.service import VehicleWorker, phase


class MissionTests(unittest.TestCase):
    def test_survey_structure(self):
        wps = [(36.7003, 3.05), (36.7003, 3.051), (36.7006, 3.051)]
        items = M.survey_items((36.7, 3.05), wps, 40, 8, 15)
        cmds = [i.command for i in items]
        self.assertEqual(cmds, [M.NAV_WAYPOINT, M.NAV_TAKEOFF, M.DO_CHANGE_SPEED, M.NAV_WAYPOINT,
                                M.DO_SET_CAM_TRIGG_DIST, M.NAV_WAYPOINT, M.NAV_WAYPOINT,
                                M.DO_SET_CAM_TRIGG_DIST, M.NAV_RETURN_TO_LAUNCH])
        self.assertEqual(items[1].alt, 40)
        self.assertEqual(items[2].param2, 8)
        self.assertEqual(items[4].param1, 15)   # trigger on
        self.assertEqual(items[7].param1, 0)    # trigger off before going home
        self.assertTrue(all(i.alt == 40 for i in items if i.command == M.NAV_WAYPOINT and i is not items[0]))

    def test_no_camera(self):
        items = M.survey_items((36.7, 3.05), [(36.7003, 3.05)], 40, 8, 0)
        self.assertNotIn(M.DO_SET_CAM_TRIGG_DIST, [i.command for i in items])

    def test_limits(self):
        with self.assertRaises(ValueError):
            M.survey_items((0, 0), [], 40, 8, 0)
        with self.assertRaises(ValueError):
            M.survey_items((0, 0), [(0, 0)], 500, 8, 0)
        with self.assertRaises(ValueError):
            M.survey_items((0, 0), [(0, 0)] * 800, 40, 8, 0)


class PhaseTests(unittest.TestCase):
    def t(self, **kw):
        t = Telemetry(connected=True, ekf_ok=True, gps_fix=3, lat=36.7, lon=3.05)
        for k, v in kw.items():
            setattr(t, k, v)
        return t

    def test_phases(self):
        self.assertEqual(phase(Telemetry(), ""), "offline")
        self.assertEqual(phase(self.t(gps_fix=0), ""), "initialising")
        self.assertEqual(phase(self.t(), ""), "ready")
        self.assertEqual(phase(self.t(), "arming refused"), "error")
        self.assertEqual(phase(self.t(prearm_ok=False), ""), "blocked")
        self.assertEqual(phase(self.t(armed=True, mode="AUTO", mission_count=10, mission_seq=1), ""), "taking off")
        self.assertEqual(phase(self.t(armed=True, mode="AUTO", mission_count=10, mission_seq=5), ""), "surveying")
        self.assertEqual(phase(self.t(armed=True, mode="AUTO", mission_count=10, mission_seq=9), ""), "returning")
        self.assertEqual(phase(self.t(armed=True, mode="RTL"), ""), "returning")
        self.assertEqual(phase(self.t(armed=True, mode="LAND"), ""), "landing")


class SetParamsTests(unittest.TestCase):
    class Link:
        def __init__(self):
            self.sent = []

        def set_param(self, name, value):
            self.sent.append((name, value))

    def worker(self, kind):
        w = VehicleWorker("v1", {"url": "tcp:x", "kind": kind}, r=None)
        w.link = self.Link()
        return w

    def test_simulated_drone_applies_only_sim_params(self):
        w = self.worker("sim")
        w._set_params({"params": {"SIM_RC_FAIL": 1, "ARMING_CHECK": 0}, "faults": {"radio": "lost"}})
        self.assertEqual(w.link.sent, [("SIM_RC_FAIL", 1)])
        self.assertEqual(w.faults, {"radio": "lost"})
        w._set_params({"params": {"SIM_RC_FAIL": 0}, "reset": True})
        self.assertEqual(w.faults, {})

    def test_real_drone_never_receives_faults(self):
        w = self.worker("real")
        w._set_params({"params": {"SIM_RC_FAIL": 1}, "faults": {"radio": "lost"}})
        self.assertEqual(w.link.sent, [])
        self.assertEqual(w.faults, {})


if __name__ == "__main__":
    unittest.main()
