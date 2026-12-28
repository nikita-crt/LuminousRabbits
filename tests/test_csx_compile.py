"""Unit tests for the CSX -> LRVN compiler."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import csx_compile


class TestCsxCompile(unittest.TestCase):
    def test_norm_asset_and_scene_id(self) -> None:
        self.assertEqual(csx_compile.norm_asset("bg/bg01.png"), "bg/bg01")
        self.assertTrue(csx_compile.norm_scene_id("scene_01").isascii())

    def test_normalize_speaker_returns_string(self) -> None:
        self.assertIsInstance(csx_compile.normalize_speaker("Haruka"), str)
        self.assertEqual(csx_compile.normalize_speaker(""), "")


if __name__ == "__main__":
    unittest.main()
