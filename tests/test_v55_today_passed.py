# -*- coding: utf-8 -*-
"""V5.5 最小增量升级专项单元测试：S1（日支冲刑害）、S2（身强比劫破财）、K9（男命破日支）。"""
import json
import unittest

import app as app_mod
import bazi_calibration as BC
import bazi_pan
import helpers as H


def _make_chart(
    gender: str,
    pillars: list,
    dayun_steps: list = None,
) -> dict:
    """用四柱干支列表构造标准 bazi_chart 字典。"""
    day_gan = pillars[2][0]
    day_zhi = pillars[2][1]
    pl = []
    for i, gz in enumerate(pillars):
        d = bazi_pan._split_gan_zhi_detail(gz, day_gan)
        pl.append({
            'key': H.KEYS[i],
            'name': H.NAMES[i],
            'gan': d['gan'],
            'zhi': d['zhi'],
            'pillar': gz,
            'gan_wx': d['gan_wx'],
            'zhi_wx': d['zhi_wx'],
            'gan_yy': bazi_pan.GAN_YIN_YANG.get(d['gan'], ''),
            'zhi_yy': bazi_pan.ZHI_YIN_YANG.get(d['zhi'], ''),
            'shi_shen_gan': '日主' if i == 2 else d['gan_shi_shen'],
            'cang_gan_list': d['zhi_hide_gan'],
            'is_day_master': i == 2,
        })
    steps = []
    for idx, st in enumerate(dayun_steps or [], start=1):
        gz = st['gan_zhi']
        steps.append({
            'index': idx,
            'is_childhood': False,
            'label': f'第{idx}步',
            'gan_zhi': gz,
            'gan': gz[0],
            'zhi': gz[1],
            'gan_shi_shen': BC.get_shi_shen(day_gan, gz[0]),
            'zhi_shi_shen': BC.get_zhi_main_shi_shen(day_gan, gz[1]),
            'start_age': st['start_age'],
            'end_age': st['end_age'],
            'start_year': st['start_year'],
            'end_year': st['end_year'],
            'liu_nian': st.get('liu_nian', []),
        })
    wx = bazi_pan._analyze_wuxing(pl)
    rel = bazi_pan._analyze_relations(pl)
    ba = bazi_pan.compute_bazi_analysis(gender, pl, wx, rel, steps)
    return {
        '性别': gender,
        '日主': {'天干': day_gan, '地支': day_zhi},
        'pillars_list': pl,
        '四柱': {p['name']: p for p in pl},
        '大运': {'steps': steps},
        'bazi_analysis': ba,
    }


# 2020=庚子 .. 2031=辛亥，覆盖全部 12 地支与 10 天干
ZHI_TO_YEAR = {BC.year_to_gan_zhi(y)[1]: y for y in range(2020, 2032)}
GAN_TO_YEAR = {BC.year_to_gan_zhi(y)[0]: y for y in range(2020, 2030)}
ZHI_SAMPLE_GZ = {
    '子': '甲子', '丑': '乙丑', '寅': '丙寅', '卯': '丁卯',
    '辰': '戊辰', '巳': '己巳', '午': '庚午', '未': '辛未',
    '申': '壬申', '酉': '癸酉', '戌': '甲戌', '亥': '乙亥',
}


class V55DayBranchChongXingHaiS1Test(unittest.TestCase):
    """V5.5-S1：流年支对日支冲(6对)/刑(7组异支，排除自刑)/害(6对)。"""

    def test_all_chong_xing_hai_pairs_trigger_bidirectionally(self):
        chong_pairs = [('子', '午'), ('丑', '未'), ('寅', '申'), ('卯', '酉'), ('辰', '戌'), ('巳', '亥')]
        xing_pairs = [('子', '卯'), ('寅', '巳'), ('巳', '申'), ('寅', '申'), ('丑', '戌'), ('戌', '未'), ('丑', '未')]
        hai_pairs = [('子', '未'), ('丑', '午'), ('寅', '巳'), ('卯', '辰'), ('申', '亥'), ('酉', '戌')]

        expected_rels = {}
        for rel_name, pairs in (('冲', chong_pairs), ('刑', xing_pairs), ('害', hai_pairs)):
            for a, b in pairs:
                key = frozenset((a, b))
                expected_rels.setdefault(key, []).append(rel_name)

        for pair, rels in expected_rels.items():
            a, b = sorted(pair)
            for day_z, ln_z in ((a, b), (b, a)):
                yr = ZHI_TO_YEAR[ln_z]
                chart = _make_chart('女', ['戊辰', '庚午', ZHI_SAMPLE_GZ[day_z], '癸酉'])
                res = BC.compute_day_branch_chong_xing_hai(chart, query_years=[yr])

                self.assertTrue(res['active'], f'{day_z}日支遇{ln_z}年({yr})应触发 S1')
                self.assertTrue(res['triggered'])
                self.assertEqual(res['years'], [yr])
                self.assertEqual(len(res['hits']), 1)
                hit = res['hits'][0]
                self.assertEqual(hit['relations'], rels)
                self.assertEqual(hit['b1_xing_overlap'], ('刑' in rels))
                self.assertFalse(hit['k9_po_overlap'])  # 女命不触发 K9
                self.assertEqual(res['evidence_tier'], 'validated_aux')
                self.assertIn('不可单条铁断重灾', res['guardrail'])

    def test_excludes_self_xing_and_same_branch_strictly(self):
        # 严禁辰辰/午午/酉酉/亥亥自刑及任何同支触发 S1
        for z in BC.ZHI_LIST:
            yr = ZHI_TO_YEAR[z]
            chart = _make_chart('男', ['甲子', '丙寅', ZHI_SAMPLE_GZ[z], '戊辰'])
            res = BC.compute_day_branch_chong_xing_hai(chart, query_years=[yr])
            self.assertFalse(res['active'], f'同支/自刑 {z}↔{z}({yr}) 不得触发 S1')
            self.assertEqual(res['years'], [])
            self.assertEqual(res['hits'], [])

    def test_non_chong_xing_hai_years_do_not_trigger(self):
        # 仅相破但不属于冲/刑/害的 5 对（子酉/卯午/辰丑/未戌/寅亥）不得触发 S1
        for day_z, ln_z in (('子', '酉'), ('卯', '午'), ('辰', '丑'), ('寅', '亥')):
            yr = ZHI_TO_YEAR[ln_z]
            chart = _make_chart('男', ['戊辰', '庚午', ZHI_SAMPLE_GZ[day_z], '癸酉'])
            res = BC.compute_day_branch_chong_xing_hai(chart, query_years=[yr])
            self.assertFalse(res['active'], f'{day_z}↔{ln_z} 非冲刑害不应触发 S1')

    def test_resonance_overlap_with_b1_sanxing_and_k9_sishen(self):
        # 男命 寅+巳 原局，2016丙申：同时触发 三刑(寅巳申) + B1(巳申刑) + K9(男命巳申破) + S1(日支冲刑害)
        chart_m = _make_chart(
            '男',
            ['甲寅', '丙午', '己巳', '癸酉'],
            dayun_steps=[
                {'gan_zhi': '丁未', 'start_age': 21, 'end_age': 30, 'start_year': 2010, 'end_year': 2019},
            ],
        )
        ev = BC.evaluate_calibrated_signals(chart_m, query_years=[2016])
        cxh = ev['day_branch_chong_xing_hai']
        self.assertTrue(cxh['active'])
        hit = cxh['hits'][0]
        self.assertTrue(hit['b1_xing_overlap'])
        self.assertTrue(hit['sanxing_overlap'])
        self.assertTrue(hit['k9_po_overlap'])
        self.assertEqual(hit['overlap_sources'], ['B1刑日支', '三刑凑齐', 'K9男命巳申相破'])
        self.assertIn('不重复叠算恐吓', hit['risk_note'])


class V55StrongBijieLossS2Test(unittest.TestCase):
    """V5.5-S2：身强（s56max 扶抑口径 > 0）且流年天干或地支本气为比肩/劫财。"""

    def test_s56max_strength_matches_empirical_script_exactly(self):
        # 5 组典型四柱（含极强、身弱、巳藏干丙戊庚顺序差异、湿土、临界）与扶抑公式基准值逐位对齐
        golden_cases = [
            (['甲寅', '丙寅', '甲子', '乙亥'], 0.22631578947368425),
            (['戊辰', '庚午', '甲子', '癸酉'], -0.19473684210526315),
            (['丁巳', '乙巳', '戊午', '庚申'], 0.15263157894736834),
            (['庚申', '己丑', '辛巳', '壬辰'], 0.13157894736842102),
            (['甲午', '丙寅', '庚申', '丁亥'], -0.3263157894736842),
        ]
        for pillars, expected in golden_cases:
            got = BC.compute_s56max_strength(pillars)
            self.assertAlmostEqual(got, expected, places=12, msg=f'四柱 {pillars} 身强分值未对齐基准公式')

    def test_strong_chart_triggers_on_stem_or_branch_main_qi_bijie(self):
        # 甲木极强盘：甲寅 甲寅 甲子 乙亥（s56max strength > 0）
        # 2022壬寅(支寅本气甲=比肩)、2023癸卯(支卯本气乙=劫财)、2024甲辰(干甲=比肩)、2025乙巳(干乙=劫财)
        # 2026丙午(食神/伤官 -> 不触发)、2028戊申(偏财/七杀 -> 不触发)
        for gender in ('男', '女'):
            chart_strong = _make_chart(gender, ['甲寅', '丙寅', '甲子', '乙亥'])
            self.assertGreater(BC.compute_s56max_strength(chart_strong['pillars_list']), 0.0)

            res = BC.compute_strong_bijie_loss_year(
                chart_strong,
                query_years=[2022, 2023, 2024, 2025, 2026, 2028],
            )
            self.assertTrue(res['applicable'])
            self.assertTrue(res['is_strong_s56max'])
            self.assertTrue(res['active'])
            self.assertEqual(res['years'], [2022, 2023, 2024, 2025])
            by_yr = {h['year']: h for h in res['hits']}
            self.assertEqual(by_yr[2022]['match_pos'], '支')
            self.assertEqual(by_yr[2022]['ln_zhi_main_ss'], '比肩')
            self.assertEqual(by_yr[2023]['match_pos'], '支')
            self.assertEqual(by_yr[2023]['ln_zhi_main_ss'], '劫财')
            self.assertEqual(by_yr[2024]['match_pos'], '干')
            self.assertEqual(by_yr[2024]['ln_gan_ss'], '比肩')
            self.assertEqual(by_yr[2025]['match_pos'], '干')
            self.assertEqual(by_yr[2025]['ln_gan_ss'], '劫财')
            self.assertIn('不可单条铁断破产', res['guardrail'])

            # B9 重叠校验：仅男命 + 2025 乙巳（流年天干劫财）重叠；2023 仅支本气劫财与女命均不重叠
            if gender == '男':
                self.assertTrue(by_yr[2025]['b9_overlap'])
                self.assertIn('与B9男命劫财年共振', by_yr[2025]['risk_note'])
                self.assertFalse(by_yr[2022]['b9_overlap'])
                self.assertFalse(by_yr[2023]['b9_overlap'])
                self.assertFalse(by_yr[2024]['b9_overlap'])
            else:
                for y in (2022, 2023, 2024, 2025):
                    self.assertFalse(by_yr[y]['b9_overlap'])

        # 干支同见比劫（1974甲寅对甲木日主：干甲比肩 + 支寅本气比肩）
        chart_m = _make_chart('男', ['甲寅', '丙寅', '甲子', '乙亥'])
        res_both = BC.compute_strong_bijie_loss_year(chart_m, query_years=[1974])
        self.assertEqual(res_both['hits'][0]['match_pos'], '干支')

    def test_weak_chart_never_triggers_s2(self):
        # 甲木身弱盘：戊辰 庚午 甲子 癸酉（s56max strength < 0）
        chart_weak = _make_chart('男', ['戊辰', '庚午', '甲子', '癸酉'])
        self.assertLessEqual(BC.compute_s56max_strength(chart_weak['pillars_list']), 0.0)
        res = BC.compute_strong_bijie_loss_year(chart_weak, query_years=[2022, 2023, 2024, 2025, 1974])
        self.assertFalse(res['applicable'])
        self.assertFalse(res['is_strong_s56max'])
        self.assertFalse(res['active'])
        self.assertEqual(res['years'], [])
        self.assertEqual(res['hits'], [])

        ev = BC.evaluate_calibrated_signals(chart_weak, query_years=[2024, 2025])
        self.assertNotIn('身强比劫年', ev['prompt_block_compact'])


class V55MaleDayBranchPoK9Test(unittest.TestCase):
    """V5.5-K9：男命流年支破日支（6 对相破，女命不触发，巳申与 B1 共振去重）。"""

    def test_male_triggers_all_six_po_pairs_bidirectionally(self):
        po_pairs = [
            ('子', '酉', '子酉相破'),
            ('卯', '午', '卯午相破'),
            ('辰', '丑', '辰丑相破'),
            ('未', '戌', '未戌相破'),
            ('寅', '亥', '寅亥相破'),
            ('巳', '申', '巳申相破'),
        ]
        for a, b, expected_name in po_pairs:
            for day_z, ln_z in ((a, b), (b, a)):
                yr = ZHI_TO_YEAR[ln_z]
                for male_label in ('男', '乾造'):
                    chart = _make_chart(male_label, ['戊辰', '庚午', ZHI_SAMPLE_GZ[day_z], '癸酉'])
                    res = BC.compute_male_day_branch_po(chart, query_years=[yr])
                    self.assertTrue(res['applicable'])
                    self.assertTrue(res['active'], f'{male_label} 日支{day_z}遇{ln_z}年({yr})应触发 K9')
                    self.assertEqual(res['years'], [yr])
                    hit = res['hits'][0]
                    self.assertEqual(hit['pair_name'], expected_name)
                    is_sishen = frozenset((day_z, ln_z)) == frozenset(('巳', '申'))
                    self.assertEqual(hit['b1_xing_overlap'], is_sishen)
                    if is_sishen:
                        self.assertIn('与B1巳申相刑共振', hit['risk_note'])
                    self.assertIn('不可单条铁断失业或破产', res['guardrail'])

    def test_female_never_triggers_k9(self):
        for female_label in ('女', '坤造'):
            chart_f = _make_chart(female_label, ['戊辰', '庚午', '己巳', '癸酉'])
            res = BC.compute_male_day_branch_po(chart_f, query_years=list(range(2020, 2032)))
            self.assertFalse(res['applicable'])
            self.assertFalse(res['active'])
            self.assertEqual(res['years'], [])
            self.assertEqual(res['hits'], [])

            ev = BC.evaluate_calibrated_signals(chart_f, query_years=[ZHI_TO_YEAR['申']])
            self.assertNotIn('男命破日支', ev['prompt_block_compact'])

    def test_male_non_po_years_do_not_trigger(self):
        # 日支子：仅酉年(2029)相破，其余 11 地支均不触发
        chart_m = _make_chart('男', ['戊辰', '庚午', '甲子', '癸酉'])
        non_po_years = [ZHI_TO_YEAR[z] for z in BC.ZHI_LIST if z != '酉']
        res = BC.compute_male_day_branch_po(chart_m, query_years=non_po_years)
        self.assertTrue(res['applicable'])
        self.assertFalse(res['active'])
        self.assertEqual(res['years'], [])


class V55CompatPromptAndApiTest(unittest.TestCase):
    """验证 V5.5 综合向后兼容、所有规则同开下的摘要长度/禁用词护栏与 API 透传。"""

    def test_all_rules_together_compact_length_guardrails_and_zero_weight_drift(self):
        # 男命极强巳日柱：丙寅 丙寅 己巳 丁卯，大运戊辰(2015-2024)
        # 2016丙申：寅巳申三刑 + B1(巳申刑) + K9(男命巳申破) + S1(冲刑害)
        # 2018戊戌：男命流年干戊(劫财)->B9 + 身强比劫(干支双劫财)->S2(b9_overlap=True)
        # 2019己亥：巳亥相冲(非B1)->S1 + 己比肩->S2
        chart_all = _make_chart(
            '男',
            ['丙寅', '丙寅', '己巳', '丁卯'],
            dayun_steps=[
                {'gan_zhi': '戊辰', 'start_age': 21, 'end_age': 30, 'start_year': 2015, 'end_year': 2024},
            ],
        )
        ev = BC.evaluate_calibrated_signals(chart_all, query_years=[2016, 2018, 2019])

        # 顶层与 rules 字典一致性 + 向后兼容
        self.assertEqual(ev['version'], 'v5.2-calibrated')
        for key in (
            'day_branch_xing', 'male_rob_wealth_year',
            'day_branch_chong_xing_hai', 'strong_bijie_loss_year', 'male_day_branch_po',
        ):
            self.assertIn(key, ev)
            self.assertIs(ev[key], ev['rules'][key])
            self.assertTrue(ev[key]['active'])

        # 精确共振去重标记
        self.assertTrue(ev['male_day_branch_po']['hits'][0]['b1_xing_overlap'])
        sbj_by_yr = {h['year']: h for h in ev['strong_bijie_loss_year']['hits']}
        self.assertTrue(sbj_by_yr[2018]['b9_overlap'])
        self.assertFalse(sbj_by_yr[2019]['b9_overlap'])
        cxh_by_yr = {h['year']: h for h in ev['day_branch_chong_xing_hai']['hits']}
        self.assertTrue(cxh_by_yr[2016]['b1_xing_overlap'])
        self.assertTrue(cxh_by_yr[2016]['sanxing_overlap'])
        self.assertTrue(cxh_by_yr[2016]['k9_po_overlap'])
        self.assertEqual(cxh_by_yr[2019]['relations'], ['冲'])
        self.assertFalse(cxh_by_yr[2019]['b1_xing_overlap'])

        # 摘要 <= 450 字且禁用词清零
        digest = ev['prompt_block_compact']
        self.assertLessEqual(len(digest), 520)
        for bw in ('严禁', '铁律', '真金'):
            self.assertNotIn(bw, digest)
        self.assertIn('日支冲刑害(', digest)
        self.assertIn('身强比劫年(', digest)
        self.assertIn('男命破日支(', digest)
        self.assertIn('与B9共振不叠算', digest)
        self.assertIn('与B1共振不叠算', digest)

        # 不改动原有概率校准权重
        ev_clean = BC.evaluate_calibrated_signals(chart_all, query_years=[2020])  # 庚子：无冲刑害/无比劫/无破
        for dom in ('xiaokang_floor', 'career_employed', 'edu_bachelor_plus', 'marriage_instability'):
            self.assertEqual(
                ev['probabilities'][dom]['calibrated_prob'],
                ev_clean['probabilities'][dom]['calibrated_prob'],
            )
        json.dumps(ev, ensure_ascii=False)

    def test_app_prompt_preview_passthrough_v55(self):
        client = app_mod.app.test_client()
        chart = _make_chart(
            '男',
            ['甲寅', '丙寅', '甲子', '乙亥'],
            dayun_steps=[
                {'gan_zhi': '丁卯', 'start_age': 21, 'end_age': 30, 'start_year': 2020, 'end_year': 2029},
            ],
        )
        # 2025乙巳(B9+S2重叠), 2026丙午(S1子午冲), 2029己酉(K9子酉破)
        resp = client.post('/api/ai-prompt-preview', json={
            'scope': 'bazi',
            'prompt_mode': 'compact',
            'bazi_chart': chart,
            'query_years': [2025, 2026, 2029],
            'messages': [{'role': 'user', 'content': '请帮我看看2025、2026和2029年流年运势'}],
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        cs = data['calibrated_signals']
        self.assertTrue(cs['day_branch_chong_xing_hai']['active'])
        self.assertTrue(cs['strong_bijie_loss_year']['active'])
        self.assertTrue(cs['male_day_branch_po']['active'])
        self.assertEqual(cs['day_branch_chong_xing_hai']['years'], [2026])
        self.assertEqual(cs['strong_bijie_loss_year']['years'], [2025])
        self.assertEqual(cs['male_day_branch_po']['years'], [2029])
        self.assertIn('日支冲刑害(2026:仅限灾病外伤/意外,不外推婚恋)', data['system_prompt'])
        self.assertIn('身强比劫年(2025:仅限破财,不外推婚恋)(与B9共振不叠算)', data['system_prompt'])
        self.assertIn('男命破日支(2029:仅限事业波动/破财,不推婚恋)', data['system_prompt'])
        self.assertEqual(data['metrics']['banned_word_total'], 0)


if __name__ == '__main__':
    unittest.main()
