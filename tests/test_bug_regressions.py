# -*- coding: utf-8 -*-
"""锁死 V5.1 已修的两个八字底层 Bug，防止回退。"""
import unittest
import helpers as H


class BugRegressionTest(unittest.TestCase):
    def test_bug1_high_help_not_misjudged_weak(self):
        # 帮扶约 72.9%，未占月令、无本气比劫根 -> 必须是身旺，不能落成中和偏弱
        a = H.build_by_pillars("男", ["庚戌", "辛巳", "辛亥", "己丑"])
        self.assertGreaterEqual(a["help_pct"], 52.0)
        self.assertEqual(a["de_ling"], False)
        self.assertEqual(a["strength"], "身旺", f"Bug1 回退: strength={a['strength']} help={a['help_pct']}")
        self.assertNotIn("偏弱", a["strength"])

    def test_bug2_deling_not_false_cong(self):
        # 得令（丑月正印当令）不得误触假从格
        a = H.build_by_pillars("男", ["壬子", "癸丑", "庚子", "丁亥"])
        self.assertEqual(a["de_ling"], True)
        self.assertEqual(a["cong_gate"], False, "Bug2 回退: 得令盘误触从格闸门")
        self.assertEqual(a["strength"], "身弱")


if __name__ == "__main__":
    unittest.main()
