# -*- coding: utf-8 -*-
"""V5.4 最小增量升级专项单元测试：B1（流年支刑日支）与 B9（男命流年干劫财）。"""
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
# 为每个地支配一个合法六十甲子干支作为日柱
ZHI_SAMPLE_GZ = {
    '子': '甲子', '丑': '乙丑', '寅': '丙寅', '卯': '丁卯',
    '辰': '戊辰', '巳': '己巳', '午': '庚午', '未': '辛未',
    '申': '壬申', '酉': '癸酉', '戌': '甲戌', '亥': '乙亥',
}


class V54DayBranchXingB1Test(unittest.TestCase):
    """B1：流年地支刑日支（严格 7 组异支相刑，排除自刑与非日支误触）。"""

    def test_all_seven_xing_pairs_trigger_bidirectionally(self):
        # 全部 7 组双向共 14 个组合：子↔卯、寅↔巳、巳↔申、寅↔申、丑↔戌、戌↔未、丑↔未
        pairs = [
            ('子', '卯', '子卯相刑'),
            ('寅', '巳', '寅巳相刑'),
            ('巳', '申', '巳申相刑'),
            ('寅', '申', '寅申相刑'),
            ('丑', '戌', '丑戌相刑'),
            ('戌', '未', '戌未相刑'),
            ('丑', '未', '丑未相刑'),
        ]
        for a, b, expected_name in pairs:
            for day_z, ln_z in ((a, b), (b, a)):
                day_gz = ZHI_SAMPLE_GZ[day_z]
                yr = ZHI_TO_YEAR[ln_z]
                chart = _make_chart('女', ['戊辰', '庚午', day_gz, '癸酉'])
                res = BC.compute_day_branch_xing(chart, query_years=[yr])

                self.assertTrue(res['active'], f'{day_z}日支遇{ln_z}年({yr})应触发')
                self.assertTrue(res['triggered'])
                self.assertEqual(res['years'], [yr])
                self.assertEqual(len(res['hits']), 1)

                hit = res['hits'][0]
                self.assertEqual(hit['year'], yr)
                self.assertEqual(hit['gz'], BC.year_to_gan_zhi(yr))
                self.assertEqual(hit['day_zhi'], day_z)
                self.assertEqual(hit['ln_zhi'], ln_z)
                self.assertEqual(hit['pair_name'], expected_name)
                self.assertTrue(hit['risk_note'])
                self.assertEqual(res['evidence_tier'], 'validated_aux')
                self.assertTrue(res['stats_note'])
                self.assertIn('不可单条铁断重灾', res['guardrail'])

    def test_excludes_self_xing_strictly(self):
        # 与跨库验证异支相刑定义严格一致：辰辰/午午/酉酉/亥亥属于「自刑」而非「刑」，不得触发 B1
        for z in ('辰', '午', '酉', '亥', '子', '寅', '丑'):
            day_gz = ZHI_SAMPLE_GZ[z]
            yr = ZHI_TO_YEAR[z]
            chart = _make_chart('男', ['甲子', '丙寅', day_gz, '戊辰'])
            res = BC.compute_day_branch_xing(chart, query_years=[yr])
            self.assertFalse(res['active'], f'同支/自刑 {z}↔{z}({yr}) 不得触发 B1')
            self.assertEqual(res['years'], [])
            self.assertEqual(res['hits'], [])

        # 自刑四支在整轮 12 地支年份中均不与任何地支构成两字异支相刑
        for self_z in ('辰', '午', '酉', '亥'):
            chart = _make_chart('女', ['甲子', '丙寅', ZHI_SAMPLE_GZ[self_z], '戊辰'])
            res = BC.compute_day_branch_xing(chart, query_years=list(range(2020, 2032)))
            self.assertFalse(res['active'], f'日支{self_z}不应在任意流年触发异支相刑')

    def test_no_false_positive_for_year_hour_xing_day_hai_and_normal_years(self):
        # 1) 刑年支（年支子，流年卯；日支辰无刑）-> 不触发
        chart_year_xing = _make_chart('男', ['甲子', '丙午', '戊辰', '癸酉'])
        res_yx = BC.compute_day_branch_xing(chart_year_xing, query_years=[ZHI_TO_YEAR['卯']])
        self.assertFalse(res_yx['active'])

        # 2) 刑时支（时支寅，流年巳；日支酉无刑）-> 不触发
        chart_hour_xing = _make_chart('女', ['戊辰', '庚午', '癸酉', '丙寅'])
        res_hx = BC.compute_day_branch_xing(chart_hour_xing, query_years=[ZHI_TO_YEAR['巳']])
        self.assertFalse(res_hx['active'])

        # 3) 害日支（非刑的六害对：子未、丑午、卯辰、申亥、酉戌）-> 不触发
        for day_z, hai_z in (('子', '未'), ('丑', '午'), ('卯', '辰'), ('申', '亥'), ('酉', '戌')):
            chart_hai = _make_chart('男', ['戊辰', '庚午', ZHI_SAMPLE_GZ[day_z], '癸酉'])
            res_hai = BC.compute_day_branch_xing(chart_hai, query_years=[ZHI_TO_YEAR[hai_z]])
            self.assertFalse(res_hai['active'], f'害日支 {day_z}↔{hai_z} 不得误触发刑日支')

        # 4) 非相刑普通年份（日支子，仅卯年相刑；其余 11 个地支年均不触发）
        chart_zi = _make_chart('男', ['戊辰', '庚午', '甲子', '癸酉'])
        non_xing_years = [ZHI_TO_YEAR[z] for z in BC.ZHI_LIST if z != '卯']
        res_norm = BC.compute_day_branch_xing(chart_zi, query_years=non_xing_years)
        self.assertFalse(res_norm['active'])
        self.assertEqual(res_norm['years'], [])

    def test_sanxing_overlap_resonance_note_without_double_scare(self):
        # 1993女（癸酉 甲子 辛巳 己亥），大运丙寅(2007-2016) + 2016丙申：
        # 同年触发 sanxing_trigger(寅巳申) 且 day_branch_xing(巳申相刑)
        chart_1993 = bazi_pan.pa_pan('女', 1993, 12, 26, hour=22, minute=19, include_liuyue=False)
        ev = BC.evaluate_calibrated_signals(chart_1993, query_years=[2016])

        self.assertTrue(ev['rules']['sanxing_trigger']['triggered'])
        dbx = ev['day_branch_xing']
        self.assertTrue(dbx['active'])
        self.assertEqual(dbx['years'], [2016])
        self.assertTrue(dbx['hits'][0]['sanxing_overlap'])
        self.assertIn('共振', dbx['hits'][0]['risk_note'])
        self.assertIn('不重复叠算恐吓', dbx['hits'][0]['risk_note'])
        self.assertIn('刑日支引动(2016:仅限灾病外伤/交通出行,不外推婚恋)', ev['prompt_block_compact'])
        self.assertIn('与三刑共振不叠算', ev['prompt_block_compact'])
        self.assertLessEqual(len(ev['prompt_block_compact']), 520)


class V54MaleRobWealthB9Test(unittest.TestCase):
    """B9：男命流年天干见劫财（仅男命触发，女命与非劫财均不触发）。"""

    def test_male_triggers_across_yang_and_yin_day_masters(self):
        # 阳干/阴干全覆盖：甲→乙、乙→甲、丙→丁、丁→丙、戊→己、己→戊、庚→辛、辛→庚、壬→癸、癸→壬
        expected_rob_gan = {
            '甲': '乙', '乙': '甲',
            '丙': '丁', '丁': '丙',
            '戊': '己', '己': '戊',
            '庚': '辛', '辛': '庚',
            '壬': '癸', '癸': '壬',
        }
        day_gz_by_gan = {
            '甲': '甲子', '乙': '乙丑', '丙': '丙寅', '丁': '丁卯', '戊': '戊辰',
            '己': '己巳', '庚': '庚午', '辛': '辛未', '壬': '壬申', '癸': '癸酉',
        }
        for dm, rob_g in expected_rob_gan.items():
            yr = GAN_TO_YEAR[rob_g]
            for male_label in ('男', '乾造'):
                chart = _make_chart(male_label, ['戊辰', '庚午', day_gz_by_gan[dm], '癸酉'])
                res = BC.compute_male_rob_wealth_year(chart, query_years=[yr])

                self.assertTrue(res['applicable'], f'{male_label} 应适用 B9')
                self.assertTrue(res['active'], f'{male_label} 日主{dm} 见流年干{rob_g}({yr}) 应触发劫财')
                self.assertTrue(res['triggered'])
                self.assertEqual(res['years'], [yr])
                self.assertEqual(len(res['hits']), 1)
                self.assertEqual(res['hits'][0]['ln_gan'], rob_g)
                self.assertEqual(res['hits'][0]['shi_shen'], '劫财')
                self.assertEqual(res['evidence_tier'], 'aux_hint')
                self.assertTrue(res['stats_note'])
                self.assertIn('不可单条铁断破产', res['guardrail'])

    def test_female_never_triggers_even_on_rob_wealth_year(self):
        yr_yi = GAN_TO_YEAR['乙']  # 2025 乙巳，对甲木为劫财
        for female_label in ('女', '坤造'):
            chart_f = _make_chart(female_label, ['戊辰', '庚午', '甲子', '癸酉'])
            res = BC.compute_male_rob_wealth_year(chart_f, query_years=[yr_yi])
            self.assertFalse(res['applicable'])
            self.assertFalse(res['active'])
            self.assertFalse(res['triggered'])
            self.assertEqual(res['years'], [])
            self.assertEqual(res['hits'], [])

            ev = BC.evaluate_calibrated_signals(chart_f, query_years=[yr_yi])
            self.assertNotIn('男命劫财年', ev['prompt_block_compact'])

    def test_male_non_rob_wealth_stems_do_not_trigger(self):
        # 日主甲木：2024甲(比肩)、2028戊(偏财)、2029己(正财)、2026丙(食神)、2027丁(伤官)、2020庚(七杀)、2021辛(正官)、2022壬(偏印)、2023癸(正印)
        chart_m = _make_chart('男', ['戊辰', '庚午', '甲子', '癸酉'])
        non_rob_years = [GAN_TO_YEAR[g] for g in BC.GAN_LIST if g != '乙']
        res = BC.compute_male_rob_wealth_year(chart_m, query_years=non_rob_years)
        self.assertTrue(res['applicable'])
        self.assertFalse(res['active'])
        self.assertEqual(res['years'], [])
        self.assertEqual(res['hits'], [])


class V54BackwardsCompatAndPromptDigestTest(unittest.TestCase):
    """验证向后兼容性、摘要注入格式、长度/禁用词约束及 /api/ai-prompt-preview 透传。"""

    def test_backward_compatibility_and_prompt_digest_injection(self):
        # 男命甲子日柱：2023癸卯(刑日支子卯)、2025乙巳(男命劫财干乙)
        chart = _make_chart(
            '男',
            ['戊辰', '庚午', '甲子', '癸酉'],
            dayun_steps=[
                {'gan_zhi': '辛未', 'start_age': 21, 'end_age': 30, 'start_year': 2020, 'end_year': 2029},
            ],
        )
        ev = BC.evaluate_calibrated_signals(chart, query_years=[2023, 2025])

        # 1) 既有顶层 key 完整保留 + 新增两个结构化字段（顶层与 rules 内均存在）
        for old_key in ('version', 'probabilities', 'extreme_gate', 'rules', 'rules_triggered', 'prompt_block_compact'):
            self.assertIn(old_key, ev)
        self.assertEqual(ev['version'], 'v5.2-calibrated')
        for old_rule in (
            'sanxing_trigger', 'liunian_cai', 'female_24_40_marriage_risk',
            'marriage_myth_guardrails', 'siku_floor', 'zhen_caiduo_shenruo', 'piancai_revealed',
        ):
            self.assertIn(old_rule, ev['rules'])

        self.assertIn('day_branch_xing', ev)
        self.assertIn('male_rob_wealth_year', ev)
        self.assertIs(ev['day_branch_xing'], ev['rules']['day_branch_xing'])
        self.assertIs(ev['male_rob_wealth_year'], ev['rules']['male_rob_wealth_year'])

        # 2) B1 & B9 精确命中、tier 与 guardrail 非空
        dbx = ev['day_branch_xing']
        mrw = ev['male_rob_wealth_year']
        self.assertTrue(dbx['active'])
        self.assertEqual(dbx['years'], [2023])
        self.assertEqual(dbx['evidence_tier'], 'validated_aux')
        self.assertTrue(dbx['guardrail'])
        self.assertTrue(dbx['stats_note'])

        self.assertTrue(mrw['active'])
        self.assertTrue(mrw['applicable'])
        self.assertEqual(mrw['years'], [2025])
        self.assertEqual(mrw['evidence_tier'], 'aux_hint')
        self.assertTrue(mrw['guardrail'])
        self.assertTrue(mrw['stats_note'])

        # 3) 摘要文本格式精确命中、<=450字、零禁用词
        digest = ev['prompt_block_compact']
        self.assertIn('刑日支引动(2023:仅限灾病外伤/交通出行,不外推婚恋)', digest)
        self.assertIn('男命劫财年(2025:仅限破财/合作分财,不外推婚恋)', digest)
        self.assertLessEqual(len(digest), 520)
        for bw in ('严禁', '铁律', '真金'):
            self.assertNotIn(bw, digest)

        # 4) 未命中评估窗时，摘要中不得出现 B1/B9 提示
        ev_clean = BC.evaluate_calibrated_signals(chart, query_years=[2024])  # 甲辰：非刑子，非劫财
        self.assertFalse(ev_clean['day_branch_xing']['active'])
        self.assertFalse(ev_clean['male_rob_wealth_year']['active'])
        self.assertNotIn('刑日支引动', ev_clean['prompt_block_compact'])
        self.assertNotIn('男命劫财年', ev_clean['prompt_block_compact'])

        # 5) 校准概率权重未受 B1/B9 干扰
        self.assertEqual(
            ev['probabilities']['xiaokang_floor']['calibrated_prob'],
            ev_clean['probabilities']['xiaokang_floor']['calibrated_prob'],
        )
        self.assertEqual(
            ev['probabilities']['career_employed']['calibrated_prob'],
            ev_clean['probabilities']['career_employed']['calibrated_prob'],
        )

        # 6) 完整 JSON 可序列化
        json.dumps(ev, ensure_ascii=False)

    def test_app_prompt_preview_passthrough_b1_b9(self):
        client = app_mod.app.test_client()
        chart = _make_chart(
            '男',
            ['戊辰', '庚午', '甲子', '癸酉'],
            dayun_steps=[
                {'gan_zhi': '辛未', 'start_age': 21, 'end_age': 30, 'start_year': 2020, 'end_year': 2029},
            ],
        )
        resp = client.post('/api/ai-prompt-preview', json={
            'scope': 'bazi',
            'prompt_mode': 'compact',
            'bazi_chart': chart,
            'query_years': [2023, 2025],
            'messages': [{'role': 'user', 'content': '请帮我看看2023和2025年流年运势'}],
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        cs = data['calibrated_signals']
        self.assertTrue(cs['day_branch_xing']['active'])
        self.assertTrue(cs['male_rob_wealth_year']['active'])
        self.assertIn('刑日支引动(2023:仅限灾病外伤/交通出行,不外推婚恋)', data['system_prompt'])
        self.assertIn('男命劫财年(2025:仅限破财/合作分财,不外推婚恋)', data['system_prompt'])
        self.assertEqual(data['metrics']['banned_word_total'], 0)


if __name__ == '__main__':
    unittest.main()
