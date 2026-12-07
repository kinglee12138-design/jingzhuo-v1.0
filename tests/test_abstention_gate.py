# -*- coding: utf-8 -*-
"""反弃权与灰区放权硬闸测试（对应 568 例事业复验与盲测 Q4/Q1 反逃生门规范）。"""
import unittest

import helpers as H
import app as app_mod


class AbstentionGateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = H.load(H.RULES)
        cls.rules = {r['id']: r for r in cls.data['rules']}
        cls.checklist = H.read(H.CHECKLIST)
        cls.charts_12 = H.load(H.GOLD_CHARTS)

    def test_no_forced_abstention_on_career_gray_zone(self):
        forbidden_phrases = ('中性模糊，不硬断', '严禁仅凭 C=+1 硬断', '中性模糊区')
        for phrase in forbidden_phrases:
            self.assertNotIn(phrase, self.checklist, f'execution_checklist 仍残留封口词: {phrase}')

        for c_target, day_gy in ((0, False), (1, True)):
            bs = {
                'gender': '男',
                'day_zhi_guanyin': day_gy,
                'hour_shishang_cai': False,
                'hour_known': True,
            }
            zs = {'zw_score': 0.0, 'zw_gl_bc_add': 0, 'hour_known': True}
            fusion = app_mod.compute_fusion_scores(bazi_signals=bs, ziwei_signals=zs)
            self.assertEqual(fusion['C'], c_target)
            for line_key in ('career_fusion_line', 'compact_career_fusion_line'):
                line = fusion[line_key]
                for phrase in forbidden_phrases:
                    self.assertNotIn(phrase, line, f'{line_key} (C={c_target}) 残留封口词: {phrase}')
                self.assertIn('不得弃权交白卷', line)
                self.assertIn('明确倾向', line)
                self.assertIn('把握度', line)

            for mode in ('compact', 'full'):
                bundle = app_mod._build_prompt_bundle(
                    scope='both',
                    bazi_text='',
                    ziwei_context='',
                    rules_text=app_mod._read_rules(),
                    bazi_signals=bs,
                    ziwei_signals=zs,
                    user_messages=[{'role': 'user', 'content': '我事业更适合稳定受雇还是自己做市场创业？'}],
                    prompt_mode=mode,
                )
                sp = bundle['system_prompt']
                for phrase in forbidden_phrases:
                    self.assertNotIn(phrase, sp, f'mode={mode} (C={c_target}) 残留封口词: {phrase}')
                self.assertIn('明确倾向', sp)
                self.assertIn('把握度', sp)
                if mode == 'compact':
                    self.assertEqual(bundle['metrics']['banned_word_total'], 0)

    def test_c_plus2_and_guanyin_not_equated_to_employee(self):
        bs = {
            'gender': '男',
            'day_zhi_guanyin': True,
            'hour_shishang_cai': False,
            'hour_known': True,
        }
        zs = {'zw_score': 0.0, 'zw_gl_bc_add': 1, 'hour_known': True}
        fusion = app_mod.compute_fusion_scores(bazi_signals=bs, ziwei_signals=zs)
        self.assertEqual(fusion['C'], 2)

        for line_key in ('career_fusion_line', 'compact_career_fusion_line'):
            line = fusion[line_key]
            self.assertNotIn('高置信偏向【稳定受雇', line)
            self.assertNotIn('高把握稳岗', line)
            self.assertIn('体系管理或带团队掌权倾向', line)
            self.assertIn('不得直接硬断为纯打工稳岗', line)

        # compact 与 full 均不得把 C=+2 标为高置信稳定受雇
        for mode in ('compact', 'full'):
            bundle = app_mod._build_prompt_bundle(
                scope='both',
                bazi_text='',
                ziwei_context='',
                rules_text=app_mod._read_rules(),
                bazi_signals=bs,
                ziwei_signals=zs,
                user_messages=[{'role': 'user', 'content': '请分析我的事业路线与岗位属性'}],
                prompt_mode=mode,
            )
            sp = bundle['system_prompt']
            self.assertNotIn('高置信偏向【稳定受雇', sp)
            self.assertIn('体系管理或带团队掌权倾向', sp)
            self.assertIn('不得直接硬断为纯打工稳岗', sp)

        # S-01 / S-02 / B-21 明确防止把 C=+2 或官印同现等同于稳定上班族
        s01_verdict = self.rules['S-01']['verdict']
        self.assertIn('C=+2', s01_verdict)
        self.assertIn('不等于稳定上班族', s01_verdict)

        s02_blob = self.rules['S-02']['verdict'] + ' ' + ' '.join(self.rules['S-02']['exceptions'])
        self.assertIn('不等于', s02_blob)
        self.assertIn('上班族', s02_blob)
        self.assertIn('官印', s02_blob)

        b21_title = self.rules['B-21']['title']
        self.assertIn('仅凭C=+1断稳岗', b21_title)
        self.assertIn('仅凭机月同梁/杀破狼套词', b21_title)
        self.assertIn('C=-1盖一级用神', b21_title)
        self.assertIn('[B-21]', self.checklist)
        self.assertIn('[S-02]', self.checklist)

    def test_12charts_no_career_silencing_behavior(self):
        # 对 12 张固定盘逐盘实跑 compute_fusion_scores 与 compact prompt（覆盖真实事业问场景）
        gray_count = 0
        silenced_count = 0
        empowered_gray_count = 0
        forbidden_phrases = ('中性模糊，不硬断', '严禁仅凭 C=+1 硬断', '中性模糊区')

        for c in self.charts_12:
            chart = H.run_pa_pan(c)
            ba = dict(chart['bazi_analysis'])
            ba['gender'] = chart['性别']
            ba['hour_known'] = True
            # 以天盘官禄无生年 B/C（默认最常见 0）与有生年 B/C（1）基准实测；此处取 0 作为全盘基线
            zs = {'zw_score': 0.0, 'zw_gl_bc_add': 0, 'hour_known': True}

            fusion = app_mod.compute_fusion_scores(bazi_signals=ba, ziwei_signals=zs)
            bundle = app_mod._build_prompt_bundle(
                scope='both',
                bazi_text=H.B.format_bazi_ai_digest(chart),
                ziwei_context='',
                rules_text=app_mod._read_rules(),
                bazi_signals=ba,
                ziwei_signals=zs,
                user_messages=[{'role': 'user', 'content': '我事业更偏向稳定受雇还是自己做市场？'}],
                prompt_mode='compact',
            )
            sp = bundle['system_prompt']
            self.assertEqual(bundle['metrics']['banned_word_total'], 0, f"{c['label']} compact 出现禁用词")

            if any(p in sp for p in forbidden_phrases):
                silenced_count += 1

            if fusion['C'] in (0, 1):
                gray_count += 1
                has_guidance = (
                    '不得弃权交白卷' in sp
                    and '格局' in sp
                    and '象法' in sp
                    and '明确倾向' in sp
                    and '把握度' in sp
                )
                if has_guidance:
                    empowered_gray_count += 1

        self.assertEqual(len(self.charts_12), 12)
        self.assertGreater(gray_count, 0, '12 盘中应存在 C=0/+1 灰区盘')
        self.assertEqual(empowered_gray_count, gray_count, '100% 灰区盘必须带有放权给格局/象法给倾向的引导')
        self.assertEqual(silenced_count, 0, '0 张盘被逼弃权')

    def test_schema_doc_records_abstention_gate(self):
        doc = H.read(H.SCHEMA_DOC)
        for kw in ('弃权率', '灰区', '强制', '把握度'):
            self.assertIn(kw, doc, f'spec/schema_doc.md 缺少复核硬闸关键词: {kw}')


if __name__ == '__main__':
    unittest.main()
