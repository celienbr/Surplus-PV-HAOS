"""Tests synthétiques #136 : proposition non qualifiée sans exécution locale."""
import json
import unittest
from unittest.mock import patch

from haos_diagnostic.app import telemetry_export as t


def view():
    return {
        'status': 'available', 'started_at': '2026-12-26T09:20:00+00:00',
        'observed_at': '2026-12-26T12:00:00+00:00',
        'coverage_incomplete': False, 'tariff_chf_per_kwh': '0.200000',
        'consumers': [{'id': 'boiler', 'kwh': '128.4'}],
        'periods': {
            'all': {'kwh': '128.4', 'estimated_chf': '25.68', 'priced_chf': '25.68', 'unpriced_kwh': '0'},
            'today': {'kwh': '2.4', 'estimated_chf': '0.48', 'priced_chf': '0.48', 'unpriced_kwh': '0'},
            'month': {'kwh': '128.4', 'estimated_chf': '25.68', 'priced_chf': '25.68', 'unpriced_kwh': '0'},
        },
    }


class CumulativeExportTests(unittest.TestCase):
    def test_same_values_as_ui_data_and_no_rounding(self):
        original = view()
        actual = t.cumulative_135(original)
        self.assertEqual(actual['periods'], original['periods'])
        self.assertEqual(actual['consumers'], original['consumers'])
        self.assertEqual(actual['tariff_chf_per_kwh'], original['tariff_chf_per_kwh'])
        self.assertTrue(actual['consumers_complete'])
        self.assertEqual(actual['provenance'], 'estimated')

    def test_no_tariff_and_zero_are_distinct(self):
        x = view()
        x['tariff_chf_per_kwh'] = None
        x['periods']['all']['estimated_chf'] = None
        x['periods']['all']['unpriced_kwh'] = '1'
        y = t.cumulative_135(x)
        self.assertIsNone(y['tariff_chf_per_kwh'])
        self.assertIsNone(y['periods']['all']['estimated_chf'])
        self.assertEqual(y['periods']['all']['unpriced_kwh'], '1')
        x['tariff_chf_per_kwh'] = '0'
        self.assertEqual(t.cumulative_135(x)['tariff_chf_per_kwh'], '0')

    def test_missing_and_invalid_are_not_zero(self):
        y = t.cumulative_135(None)
        self.assertIsNone(y['periods']['all'])
        self.assertIsNone(y['consumers'])
        self.assertIsNone(y['status'])
        x = view()
        x['status'] = ['arbitrary']
        x['periods']['today']['kwh'] = True
        x['periods']['month']['kwh'] = 'NaN'
        y = t.cumulative_135(x)
        self.assertIsNone(y['status'])
        self.assertIsNone(y['periods']['today']['kwh'])
        self.assertIsNone(y['periods']['month']['kwh'])

    def test_allowlist_and_bounded_consumers(self):
        x = view()
        x['untrusted'] = 'SECRET_SENTINEL'
        x['consumers'].append({'id': 'SECRET_SENTINEL', 'kwh': '123'})
        x['consumers'][0]['entity_id'] = 'SECRET_SENTINEL'
        y = t.cumulative_135(x)
        self.assertNotIn('SECRET_SENTINEL', json.dumps(y))
        self.assertFalse(y['consumers_complete'])
        x['consumers'] = [{'id': 'boiler', 'kwh': '1'}] * 9
        self.assertIsNone(t.cumulative_135(x)['consumers'])

    def test_scientific_zero_and_finite_bounds(self):
        x = view()
        x['periods']['today']['kwh'] = '0E-12'
        x['periods']['month']['kwh'] = '1e99'
        y = t.cumulative_135(x)
        self.assertEqual(y['periods']['today']['kwh'], '0E-12')
        self.assertIsNone(y['periods']['month']['kwh'])

    def test_latest_compatible_and_budget_fallback(self):
        addition = t.cumulative_135(view())
        diagnostics = {'cumulative_135': addition}
        blob = t.latest_blob({}, None, 1798286400, 0, False, diagnostics)
        self.assertEqual(json.loads(blob)['diagnostics']['cumulative_135'], addition)
        self.assertEqual(json.loads(blob)['schema'], 2)
        # Overflow drops only this optional section.
        baseline = {'padding': 'x' * 16000}
        without = t.latest_blob({}, None, 1798286400, 0, False, baseline)
        with_new = t.latest_blob({}, None, 1798286400, 0, False,
                                 dict(baseline, cumulative_135=addition))
        self.assertLessEqual(len(without), 16 * 1024)
        self.assertEqual(with_new, without)

    def test_source_uses_only_local_read_only_cumulative_endpoint(self):
        class Reply:
            status = 200
            def getheader(self, name):
                return 'application/json'
            def read(self, limit):
                return json.dumps(view()).encode()
        class Connection:
            def __init__(self, host, port, timeout):
                self.args = (host, port, timeout)
                self.calls = []
                connections.append(self)
            def request(self, method, path, headers):
                self.calls.append((method, path))
            def getresponse(self):
                return Reply()
            def close(self):
                pass
        connections = []
        with patch.object(t.http.client, 'HTTPConnection', Connection):
            payload = t.Source().read('cumulative')
        self.assertEqual(connections[0].args, ('127.0.0.1', 8099, 1.5))
        self.assertEqual(connections[0].calls, [('GET', '/api/cumulative')])
        self.assertEqual(t.cumulative_135(payload)['periods']['today']['kwh'], '2.4')

    def test_zero_consumer_placeholder_matches_ui_and_is_marked(self):
        x = view()
        x['consumers'] = []
        y = t.cumulative_135(x)
        self.assertEqual(y['consumers'], [{'id': 'boiler', 'kwh': '0'}])
        self.assertEqual(y['boiler_zero_source'], 'UI_PLACEHOLDER')
        x['periods'] = None
        self.assertEqual(t.cumulative_135(x)['consumers'], [])
        self.assertIsNone(t.cumulative_135(x)['boiler_zero_source'])

    def test_csv_schema_unchanged(self):
        self.assertNotIn('cumulative_135', t.CSV)


if __name__ == '__main__':
    unittest.main()
