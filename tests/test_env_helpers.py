"""Focused tests for shared environment parsing helpers."""

from __future__ import annotations

import unittest

from tests.ihv_test_support import load_ihv_source_module


class EnvHelperTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
