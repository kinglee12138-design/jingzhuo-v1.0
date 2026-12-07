# -*- coding: utf-8 -*-
"""计算不变性：固定盘在改代码前后，结构化字段必须 0 偏差。"""
import unittest
import helpers as H

FIELDS = [
    "strength", "help_pct", "drain_pct", "de_ling", "cong_gate", "tou_bi_yin",
    "cai_duo_shen_ruo", "shishang_shengcai_3", "guanyin_cadre_signal",
    "guanyin_both_tou", "guan_ming_cnt", "yin_ming_cnt",
    "female_sw_sg_nocai", "male_jiecai_bijie_note", "day_zhi_guanyin", "hour_shishang_cai",
    "dy24_40_fuyin", "dy24_40_fuyin_unentered", "spouse_wx", "spouse_label",
]


class CalcInvarianceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.charts = H.load(H.GOLD_CHARTS)
        cls.expected = H.load(H.GOLD_EXPECTED)

    def test_golden_zero_diff(self):
        for c in self.charts:
            exp = self.expected[c["label"]]
            chart = H.run_pa_pan(c)
            ba = chart["bazi_analysis"]
            pillars = [chart["四柱"][k]["gan"] + chart["四柱"][k]["zhi"]
                       for k in ("年柱", "月柱", "日柱", "时柱")]
            self.assertEqual(" ".join(pillars), exp["four_pillars"], f"{c['label']} 四柱变了")
            for f in FIELDS:
                self.assertEqual(ba.get(f), exp[f], f"{c['label']} 字段 {f} 漂移: {ba.get(f)} != {exp[f]}")


if __name__ == "__main__":
    unittest.main()
