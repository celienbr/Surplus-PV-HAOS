"""No-output regression: observed curve may exceed the AUTO command ceiling."""
import unittest

from haos_diagnostic.app.controller import Parameters
from haos_diagnostic.app.diagnostic_server import Diagnostic, parse_options
from haos_diagnostic.app.gp8600 import GP8600
from haos_diagnostic.app.power_curve import PowerCurve, MAX_MEASURED_POWER_W


POINTS = [[0, 4], [138, 5.6], [870, 8], [3670, 12], [5780, 16], [6120, 20]]


class WireDouble:
    def write(self, payload):
        return None

    def close(self):
        return None


class ManualPowerCurveTests(unittest.TestCase):
    def test_real_measured_point_6120_w_is_accepted(self):
        curve = PowerCurve(POINTS, source='measurement', validated=True)
        self.assertEqual(curve.points[-1], (6120, 20))
        self.assertAlmostEqual(curve.current_for_power(6000), 18.58823529411765)
        self.assertAlmostEqual(curve.power_for_current(20), 6120)

    def test_measured_limit_is_bounded_separately_from_auto_limit(self):
        self.assertEqual(MAX_MEASURED_POWER_W, 6500)
        with self.assertRaises(ValueError):
            PowerCurve([[0, 4], [6501, 20]], source='measurement', validated=True)
        with self.assertRaises(ValueError):
            parse_options({'max_power_w': 6120})
        with self.assertRaises(ValueError):
            Parameters(max_power_w=6120)

    def test_unsorted_or_unconfirmed_curve_never_autovalidates(self):
        with self.assertRaises(ValueError):
            PowerCurve([[0, 4], [6120, 20], [6000, 19]], source='measurement', validated=True)
        with self.assertRaises(ValueError):
            PowerCurve([[0, 4], [6120, 20]], source='calculated', validated=True)

    def test_diagnostic_loads_manual_curve_with_auto_ceiling_6000(self):
        import json
        diag = Diagnostic({'power_curve_points': json.dumps(POINTS),
                           'power_curve_confirmed': True,
                           'max_power_w': 6000},
                          dac=GP8600(transport_factory=lambda *_: WireDouble()))
        try:
            self.assertEqual(diag.output.max_power, 6000)
            self.assertEqual(diag.output.power_curve.points[-1][0], 6120)
            self.assertAlmostEqual(diag.output.power_curve.current_for_power(6000), 18.58823529411765)
            self.assertFalse(hasattr(diag, 'night_calibration'))
            self.assertNotIn('night_calibration', diag.snapshot())
            self.assertNotIn('night_calibration_running', diag.output.snapshot())
        finally:
            if diag.calibration is not None:
                diag.calibration.close()


if __name__ == '__main__':
    unittest.main()
