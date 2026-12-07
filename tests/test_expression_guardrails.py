# -*- coding: utf-8 -*-
"""表达层护栏：精简不能删掉“会改变答案”的限定句/反证/伦理护栏。"""
import unittest
import helpers as H


class ExpressionGuardrailTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checklist = H.read(H.CHECKLIST)

    def test_checklist_keeps_ethics_for_parents(self):
        # 丧亲双尺必须带伦理护栏，不能只剩“父母应期”
        self.assertIn("L-16", self.checklist)
        self.assertTrue(("伦理" in self.checklist) or ("不得单凭" in self.checklist),
                        "丧亲护栏措辞丢失")

    def test_checklist_keeps_true_cai_duo_caveat(self):
        # 真财多身弱：只能排除小富及以上，不得断必负债
        self.assertIn("C-03", self.checklist)
        self.assertIn("不得断必负债", self.checklist)

    def test_digest_keeps_caveat_for_true_cai_duo(self):
        c = {"label": "2004男", "gender": "男", "y": 2004, "m": 9, "d": 14, "h": 0, "mi": 30}
        chart = H.run_pa_pan(c)
        digest = H.B.format_bazi_ai_digest(chart)
        self.assertTrue(chart["bazi_analysis"].get("cai_duo_shen_ruo"))
        self.assertIn("绝非必负债", digest)

    def test_checklist_keeps_blacklist_negatives(self):
        # 删黑名单会让模型用预训练老口诀补齐，必须保留
        for key in ["B-06", "B-11", "B-14", "B-19"]:
            self.assertIn(f"[{key}]", self.checklist)

    def test_output_two_layers(self):
        # 理性守底 + 灵感留位：两段结构必须写进清单
        self.assertIn("硬底盘结论", self.checklist)
        self.assertIn("象法", self.checklist)
        self.assertIn("不计硬分", self.checklist)

    def test_true_cai_duo_gate_not_triggered_by_deling_or_many_yin(self):
        # 得令 / 明印≥2 的盘不得判真财多身弱（Grok 提醒）
        for label in ["bug2_得令_25.0", "bug1_72.9"]:
            g = "男"
            _, y, m, d, h, mi = (None, 1913, 1, 19, 22, 0) if "bug2" in label else (None, 1970, 5, 31, 2, 0)
            ba = H.run_pa_pan({"label": label, "gender": g, "y": y, "m": m, "d": d, "h": h, "mi": mi})["bazi_analysis"]
            self.assertFalse(ba["cai_duo_shen_ruo"], f"{label} 不该触发真财多身弱")


if __name__ == "__main__":
    unittest.main()
