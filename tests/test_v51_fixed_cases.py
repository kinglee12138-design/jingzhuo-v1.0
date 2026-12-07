# -*- coding: utf-8 -*-
"""Gemini 提供的 12 张固定盘契约：逐盘锁 V5.1 预期值。"""
import unittest
import helpers as H

CH = {
    "bug1_72.9": ("男", 1970, 5, 31, 2, 0),
    "bug1_边界_54.7": ("男", 1970, 2, 22, 2, 0),
    "bug2_得令_25.0": ("男", 1913, 1, 19, 22, 0),
    "bug2_护栏_25.3": ("男", 1970, 9, 12, 10, 0),
    "1993女": ("女", 1993, 12, 26, 22, 19),
    "1984女": ("女", 1984, 12, 20, 18, 0),
    "2004男": ("男", 2004, 9, 14, 0, 30),
    "女伤官_全藏_1989": ("女", 1989, 10, 26, 12, 0),
    "女伤官_本气_1980": ("女", 1980, 5, 25, 10, 0),
    "官印2x2_正_1975": ("男", 1975, 1, 3, 4, 0),
    "官印2x2_反_1975": ("男", 1975, 1, 3, 20, 0),
    "男二级_1975": ("男", 1975, 4, 13, 4, 0),
}


def A(label, gender=None):
    g, y, m, d, h, mi = CH[label]
    return H.run_pa_pan({"label": label, "gender": gender or g, "y": y, "m": m, "d": d, "h": h, "mi": mi})["bazi_analysis"]


class V51FixedCases(unittest.TestCase):
    def test_bug1(self):
        a = A("bug1_72.9")
        self.assertEqual(a["help_pct"], 72.9)
        self.assertEqual(a["de_ling"], False)
        self.assertEqual(a["benqi_roots"], [])
        self.assertEqual(a["strength"], "身旺")

    def test_bug1_boundary(self):
        a = A("bug1_边界_54.7")
        self.assertEqual(a["help_pct"], 54.7)
        self.assertEqual(a["strength"], "中和偏旺")

    def test_bug2(self):
        a = A("bug2_得令_25.0")
        self.assertEqual(a["help_pct"], 25.0)
        self.assertEqual(a["de_ling"], True)
        self.assertEqual(a["cong_gate"], False)
        self.assertEqual(a["strength"], "身弱")

    def test_bug2_guard_virtual_stem(self):
        a = A("bug2_护栏_25.3")
        self.assertEqual(a["help_pct"], 25.3)
        self.assertIn("月干乙(比肩)", a["tou_bi_yin"])
        self.assertEqual(a["cong_gate"], False)

    def test_1993_female(self):
        a = A("1993女")
        self.assertEqual(a["strength"], "身弱")
        self.assertEqual(a["help_pct"], 40.0)
        self.assertEqual(a["female_sw_sg_nocai"], "")
        self.assertEqual(a["guanyin_cadre_signal"], "")

    def test_1984_female_pillars(self):
        c = H.run_pa_pan({"label": "1984女", "gender": "女", "y": 1984, "m": 12, "d": 20, "h": 18, "mi": 0})
        p = " ".join(c["四柱"][k]["gan"] + c["四柱"][k]["zhi"] for k in ("年柱", "月柱", "日柱", "时柱"))
        self.assertEqual(p, "甲子 丙子 戊子 辛酉")

    def test_2004_male_cadre_low(self):
        a = A("2004男")
        self.assertIn("0.45", a["guanyin_cadre_signal"])

    def test_female_nocai_full_hidden(self):
        a = A("女伤官_全藏_1989")
        self.assertEqual(a["help_pct"], 67.4)
        self.assertIn("全藏", a["female_sw_sg_nocai"])
        self.assertNotEqual(A("女伤官_全藏_1989", gender="男")["female_sw_sg_nocai"], a["female_sw_sg_nocai"])

    def test_female_nocai_benqi(self):
        a = A("女伤官_本气_1980")
        self.assertIn("本气", a["female_sw_sg_nocai"])
        self.assertEqual(A("女伤官_本气_1980", gender="男")["female_sw_sg_nocai"], "")

    def test_cadre_2x2_positive(self):
        a = A("官印2x2_正_1975")
        self.assertEqual(a["guan_ming_cnt"], 3)
        self.assertEqual(a["yin_ming_cnt"], 2)
        self.assertIn("2.00", a["guanyin_cadre_signal"])

    def test_cadre_2x2_negative(self):
        a = A("官印2x2_反_1975")
        self.assertEqual(a["guan_ming_cnt"], 3)
        self.assertEqual(a["yin_ming_cnt"], 1)
        self.assertIn("0.45", a["guanyin_cadre_signal"])

    def test_male_secondary_ref(self):
        a = A("男二级_1975")
        self.assertTrue(a["male_jiecai_bijie_note"])
        self.assertEqual(A("男二级_1975", gender="女")["male_jiecai_bijie_note"], "")


if __name__ == "__main__":
    unittest.main()
