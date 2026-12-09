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

    def test_reference_config_is_read_at_returned_commit(self):
        sha = 'a' * 40
        with patch.object(check, 'fetch', side_effect=['{"sha":"'+sha+'"}', 'version: "1.0.0-alpha.69"\n']) as fetch:
            self.assertEqual(check.public_reference(), (sha, '1.0.0-alpha.69'))
        self.assertEqual(fetch.call_args_list[1].args[0], check.RAW.format(sha))
