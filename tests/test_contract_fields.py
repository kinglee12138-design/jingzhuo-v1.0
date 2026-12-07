# -*- coding: utf-8 -*-
"""字段契约：bazi_analysis 结构化字段、gender 位置、app.py 结构化计分与自定义规则全量透传。"""
import unittest

import helpers as H
import app as app_mod

REQUIRED_BA = [
    'strength', 'help_pct', 'de_ling', 'cong_gate', 'cai_duo_shen_ruo',
    'shishang_shengcai_3', 'guanyin_cadre_signal', 'female_sw_sg_nocai',
    'male_jiecai_bijie_note', 'day_zhi_guanyin', 'hour_shishang_cai',
    'dy24_40_fuyin', 'dy24_40_fuyin_unentered', 'marriage_spouse_tou_years',
    'marriage_spouse_tou_cang_years', 'bayes_top5_marriage', 'parent_tomb_dayun',
]


class ContractFieldsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chart = H.run_pa_pan({
            'label': '1993女', 'gender': '女', 'y': 1993,
            'm': 12, 'd': 26, 'h': 22, 'mi': 19,
        })

    def test_bazi_analysis_has_required_fields(self):
        ba = self.chart['bazi_analysis']
        missing = [k for k in REQUIRED_BA if k not in ba]
        self.assertEqual(missing, [], f'bazi_analysis 缺字段: {missing}')

    def test_gender_lives_at_chart_level(self):
        self.assertEqual(self.chart.get('性别'), '女')
        self.assertEqual(self.chart.get('meta', {}).get('gender'), '女')
        self.assertNotIn('gender', self.chart['bazi_analysis'])

    def test_app_reads_structured_signals(self):
        # 6.2Astra 连字符复现：bazi_text 使用 en-dash 或空文本，仍必须走结构化算出 S=1.0
        bs = {
            'gender': '女',
            'dy24_40_fuyin': ['28-37岁乙亥'],
            'dy24_40_fuyin_unentered': False,
            'female_sw_sg_nocai': '',
            'day_zhi_guanyin': False,
            'hour_shishang_cai': True,
        }
        zs = {
            'zw_score': 0.0,
            'has_fq_zuoyou': False,
            'has_zhengwei_untriggered': False,
            'zw_gl_bc_add': 0,
            'marriage_resonance_years': [],
            'hour_known': True,
        }
        res_endash = app_mod.compute_fusion_scores(
            bazi_signals=bs,
            ziwei_signals=zs,
            bazi_text='✅女24–40岁大运伏吟日支[28-37岁乙亥]',
            ziwei_context='V5.1分=0',
        )
        self.assertEqual(res_endash['source'], 'structured')
        self.assertEqual(res_endash['S'], 1.0)
        self.assertEqual(res_endash['C'], -1)

        # 空文本场景下 _build_system_prompt 依然必须通过结构化信号注入 S=1.0 与 C=-1
        prompt_empty = app_mod._build_system_prompt(
            'both', '', '', '',
            bazi_signals=bs,
            ziwei_signals=zs,
            prompt_mode='compact',
        )
        self.assertIn('S=1.0', prompt_empty)
        self.assertIn('C=-1', prompt_empty)

        # None vs 0 严格语义：None 跳过合算，0.0 / 0 正常合算
        res_none = app_mod.compute_fusion_scores(
            bazi_signals=bs,
            ziwei_signals={'zw_score': None, 'zw_gl_bc_add': None},
        )
        self.assertEqual(res_none['source'], 'structured')
        self.assertFalse(res_none['has_marriage_score'])
        self.assertIsNone(res_none['S'])
        self.assertFalse(res_none['has_career_score'])
        self.assertIsNone(res_none['C'])

        res_zero = app_mod.compute_fusion_scores(
            bazi_signals={'gender': '男', 'dy24_40_fuyin': [], 'day_zhi_guanyin': False, 'hour_shishang_cai': False},
            ziwei_signals={'zw_score': 0.0, 'zw_gl_bc_add': 0},
        )
        self.assertTrue(res_zero['has_marriage_score'])
        self.assertEqual(res_zero['S'], 0.0)
        self.assertTrue(res_zero['has_career_score'])
        self.assertEqual(res_zero['C'], 0)

    def test_custom_rules_passthrough(self):
        # 超长用户自定义规则在 compact 模式下必须 100% 原样透传，不受路由与字数截断
        long_marker = '【私房心法-绝不裁剪-END_TOKEN_987654】'
        custom_rule = '用户自定义规则首行：单看天相落申宫须加查迁移。\n' + ('补充条文：甲木见丁火通明。\n' * 700) + long_marker
        self.assertGreater(len(custom_rule), 9000)

        # 1) 增量叠加模式（显式传入 custom_rules + 默认 ziwei_rules.md）：
        #    同时保留按问路由后的标准执行清单（G-01/B-06）+ 最高优 custom_rules 原文
        default_rules = app_mod._read_rules()
        bundle1 = app_mod._build_prompt_bundle(
            scope='both',
            bazi_text='',
            ziwei_context='',
            rules_text=default_rules,
            user_messages=[{'role': 'user', 'content': '请问我哪年结婚？'}],
            prompt_mode='compact',
            custom_rules=custom_rule,
        )
        self.assertTrue(bundle1['metrics']['has_custom_rules'])
        self.assertEqual(bundle1['metrics']['custom_rules_mode'], 'overlay')
        self.assertGreater(bundle1['metrics']['checklist_chars'], 0)
        self.assertIn('=== 【用户自定义规则（最高优先级，全量生效；与标准规则冲突时以此为准）】 ===', bundle1['system_prompt'])
        self.assertIn(custom_rule, bundle1['system_prompt'])
        self.assertIn('[G-01]', bundle1['system_prompt'])
        self.assertIn('[B-06]', bundle1['system_prompt'])
        self.assertNotIn(default_rules[:100], bundle1['system_prompt'])

        # 2) 全文替换模式（未传 custom_rules，但修改了 rules_text）：
        #    整段原样最高优透传，不再叠加默认执行清单
        bundle2 = app_mod._build_prompt_bundle(
            scope='both',
            bazi_text='',
            ziwei_context='',
            rules_text=custom_rule,
            user_messages=[{'role': 'user', 'content': '请问我哪年结婚？'}],
            prompt_mode='compact',
        )
        self.assertTrue(bundle2['metrics']['has_custom_rules'])
        self.assertEqual(bundle2['metrics']['custom_rules_mode'], 'replace')
        self.assertEqual(bundle2['metrics']['checklist_chars'], 0)
        self.assertIn('=== 【用户自定义规则（最高优先级，全量生效；全文替换）】 ===', bundle2['system_prompt'])
        self.assertIn(custom_rule, bundle2['system_prompt'])
        self.assertNotIn('[G-01]', bundle2['system_prompt'])
        self.assertNotIn('[B-06]', bundle2['system_prompt'])

        # 3) 传入默认 ziwei_rules.md 且无 custom_rules 时，走标准路由清单，不视为自定义规则
        bundle3 = app_mod._build_prompt_bundle(
            scope='both',
            bazi_text='',
            ziwei_context='',
            rules_text=default_rules,
            user_messages=[{'role': 'user', 'content': '请问我哪年结婚？'}],
            prompt_mode='compact',
        )
        self.assertFalse(bundle3['metrics']['has_custom_rules'])
        self.assertEqual(bundle3['metrics']['custom_rules_mode'], 'none')
        self.assertNotIn('=== 【用户自定义规则', bundle3['system_prompt'])
        self.assertIn('[G-01]', bundle3['system_prompt'])
        self.assertIn('[B-06]', bundle3['system_prompt'])


if __name__ == '__main__':
    unittest.main()
