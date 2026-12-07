# -*- coding: utf-8 -*-
"""灰区放权闸门：防止规则再次把事业题逼成「弃权」。
对应 2026-12-02 事故：C=0/+1 被判为中性、模型 8 题全弃权 → 事业 0/8。
"""
import unittest
import helpers as H
import app as app_mod

OLD_ABSTAIN = '中性模糊，不硬断'


class GrayZoneGateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = H.load(H.RULES)
        cls.rules = {r['id']: r for r in cls.data['rules']}
        cls.checklist = H.read(H.CHECKLIST)

    def test_s01_releases_gray_zone(self):
        v = self.rules['S-01']['verdict']
        self.assertIn('灰区', v)
        self.assertIn('不得以', v)          # 不得弃权
        self.assertIn('二选一', v)
        self.assertTrue('中/低' in v or '中低' in v)
        self.assertIn('象法', v)
        self.assertNotIn(OLD_ABSTAIN, v)
        # 568 例数据：C=+2 大多为老板，不得再标成“高把握稳岗”
        self.assertNotIn('C≥+2 高把握', v)
        self.assertTrue(('管理' in v) or ('老板' in v))
        self.assertIn('C=+2', v)

    def test_no_rule_claims_c2_or_cadre_is_salaried(self):
        # 数据一致性：任何 shiye tier-1 规则都不得把 C=+2 / 官印2×2 断言为“稳岗/上班族”
        for r in self.data['rules']:
            if r['track'] == 'shiye' and r['tier'] == 1:
                txt = r['verdict'] + ' ' + ' '.join(r['exceptions'])
                if 'C≥+2' in txt or '官印' in txt:
                    self.assertNotIn('高把握稳岗', txt, f"{r['id']} 仍把 C≥+2 标稳岗")
                    self.assertNotIn('必为稳定上班族', txt, f"{r['id']} 仍把官印标上班族")

    def test_s02_separates_cadre_from_employment(self):
        blob = self.rules['S-02']['verdict'] + ' ' + ' '.join(self.rules['S-02']['exceptions'])
        self.assertIn('不等于', blob)
        self.assertTrue(('受雇' in blob) or ('上班族' in blob))

    def test_no_shiye_rule_reintroduces_forced_abstain(self):
        self.assertNotIn(OLD_ABSTAIN, self.checklist)
        for r in self.data['rules']:
            if r['track'] == 'shiye' and r['tier'] == 1:
                txt = r['verdict'] + ' ' + ' '.join(r['exceptions'])
                self.assertNotIn('不硬断', txt, f"{r['id']} 仍含封口")

    def test_compact_prompt_orders_commit_in_gray_zone(self):
        # C=+1 灰区样例：日支官杀/印 +1，天盘官禄 B/C = 0，时柱食伤财 0
        bs = {'gender': '男', 'day_zhi_guanyin': True, 'hour_shishang_cai': False, 'hour_known': True}
        zs = {'zw_score': 0.0, 'zw_gl_bc_add': 0, 'hour_known': True}
        fusion = app_mod.compute_fusion_scores(bazi_signals=bs, ziwei_signals=zs)
        self.assertEqual(fusion['C'], 1)
        bundle = app_mod._build_prompt_bundle(
            scope='both', bazi_text='', ziwei_context='', rules_text='',
            bazi_signals=bs, ziwei_signals=zs,
            user_messages=[{'role': 'user', 'content': '我适合稳定上班还是自己创业？'}],
            prompt_mode='compact',
        )
        sp = bundle['system_prompt']
        self.assertNotIn(OLD_ABSTAIN, sp)
        self.assertIn('灰区', sp)
        self.assertIn('二选一', sp)

    def test_gray_zone_career_score_is_not_dropped(self):
        bs = {'gender': '男', 'day_zhi_guanyin': True, 'hour_shishang_cai': False, 'hour_known': True}
        zs = {'zw_score': 0.0, 'zw_gl_bc_add': 0, 'hour_known': True}
        r = app_mod.compute_fusion_scores(bazi_signals=bs, ziwei_signals=zs)
        self.assertTrue(r['has_career_score'])
        self.assertEqual(r['C'], 1)


if __name__ == '__main__':
    unittest.main()
