"""Admission must compare against a read of the public commit's config."""
import unittest
from unittest.mock import patch

import check_ha_version_order as check


class Admission(unittest.TestCase):
    def test_missing_or_bad_reference_fails(self):
        for previous in (None, '', 'nonsense'):
            with self.subTest(previous=previous), self.assertRaises(ValueError):
                check.admit('1.0.0-alpha.70', previous)
        with patch.object(check, 'fetch', return_value='{}'), self.assertRaises(ValueError):
            check.public_reference()
        with self.assertRaises(ValueError):
            check.config_version('name: "no version"')

    def test_ha_ordering(self):
        with self.assertRaises(ValueError):
            check.admit('1.0.0-alpha.68.2', '1.0.0-alpha.67')
        check.admit('1.0.0-alpha.69', '1.0.0-alpha.67')
        check.admit('1.0.0-alpha.70', '1.0.0-alpha.69')

    def test_stable_transition_and_rejections(self):
        version = check.config_version('version: "1.1.0"\n')
        self.assertRegex(version, '^' + check.CANDIDATE + '$')
        check.admit(version, '1.0.0-alpha.80')
        for old in ('1.1.0', '1.1.1', '1.2.0'):
            with self.subTest(old=old), self.assertRaises(ValueError):
                check.admit(version, old)
        for bad in ('1.01.0', '1.1', '01.1.0', '1.1.00', '1.1.0.1', '1.1.0-rc'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check.admit(bad, '1.0.0-alpha.80')
        self.assertNotRegex('1.0.0-alpha.68.2', '^' + check.CANDIDATE + '$')

    def test_reference_config_is_read_at_returned_commit(self):
        sha = 'a' * 40
        with patch.object(check, 'fetch', side_effect=['{"sha":"'+sha+'"}', 'version: "1.0.0-alpha.69"\n']) as fetch:
            self.assertEqual(check.public_reference(), (sha, '1.0.0-alpha.69'))
        self.assertEqual(fetch.call_args_list[1].args[0], check.RAW.format(sha))
