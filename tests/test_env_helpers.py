"""Focused tests for shared environment parsing helpers."""

from __future__ import annotations

import unittest

from tests.test_ihv_module_loaders import load_ihv_source_module


class EnvHelperTests(unittest.TestCase):
    """Exercise the shared environment parsing helpers."""

    def test_parse_bool_recognizes_truthy_and_falsy_values(self) -> None:
        env_helpers = load_ihv_source_module("test_env_helpers_truthy", "env_helpers.py")

        self.assertTrue(env_helpers.parse_bool(" true ", default=False))
        self.assertTrue(env_helpers.parse_bool("On", default=False))
        self.assertFalse(env_helpers.parse_bool("0", default=True))
        self.assertFalse(env_helpers.parse_bool(" off ", default=True))

    def test_parse_bool_falls_back_to_default_for_unknown_values(self) -> None:
        env_helpers = load_ihv_source_module(
            "test_env_helpers_defaults",
            "env_helpers.py",
        )

        self.assertTrue(env_helpers.parse_bool("unexpected", default=True))
        self.assertFalse(env_helpers.parse_bool("unexpected", default=False))
        self.assertTrue(env_helpers.parse_bool(None, default=True))

    def test_parse_numeric_and_csv_helpers_cover_defaults_and_filtering(self) -> None:
        env_helpers = load_ihv_source_module("test_env_helpers_numeric", "env_helpers.py")

        self.assertEqual(env_helpers.parse_int(None, default=24), 24)
        self.assertEqual(env_helpers.parse_int("30.9", default=0, allow_float=True), 30)
        self.assertEqual(env_helpers.parse_float(None, default=0.35), 0.35)
        self.assertEqual(env_helpers.parse_float("0.6", default=0.0), 0.6)
        self.assertEqual(env_helpers.parse_csv(" allowed/, public/ "), ("allowed/", "public/"))
        self.assertEqual(env_helpers.parse_csv(None), ())
        self.assertEqual(env_helpers.parse_positive_int(" 3 "), 3)
        self.assertIsNone(env_helpers.parse_positive_int("0"))
        self.assertIsNone(env_helpers.parse_positive_int("-1"))
        self.assertEqual(env_helpers.parse_csv_ints("0, 2, invalid, 7"), (0, 2, 7))
        self.assertIsNone(env_helpers.parse_csv_ints("invalid"))

        with self.assertRaises(ValueError):
            env_helpers.parse_int("", default=5)

        with self.assertRaises(ValueError):
            env_helpers.parse_float("", default=0.5)


if __name__ == "__main__":
    unittest.main()
