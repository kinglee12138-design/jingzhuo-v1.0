# -*- coding: utf-8 -*-
"""V5.2 双层校准与现实护栏全面单元测试（6 条八字复验规则、概率标定、极值放行闸、旧标签清理与 HTTP 接口）。"""
import json
import os
import tempfile
import unittest

import helpers as H
import app as app_mod
import bazi_pan
import bazi_calibration as BC


def _make_synthetic_chart(
    gender: str,
    pillars: list,
    dayun_steps: list = None,
    ba_overrides: dict = None,
) -> dict:
    """用四柱字符串列表（如 ['甲辰', '丙戌', '甲子', '戊辰']）构造标准 bazi_chart 字典。"""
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
    if ba_overrides:
        ba.update(ba_overrides)
    return {
        '性别': gender,
        '日主': {'天干': day_gan, '地支': day_zhi},
        'pillars_list': pl,
        '四柱': {p['name']: p for p in pl},
        '大运': {'steps': steps},
        'bazi_analysis': ba,
    }


class BaziCalibrationRulesTest(unittest.TestCase):
    """测试 6 条时间切分复验八字规则（正例、反例与边界排除）。"""

    def test_rule1_sanxing_trigger_positive_negative_and_natal_exclusion(self):
        # 1) 真实命盘正例：1993女（癸酉 甲子 辛巳 己亥），第2步大运丙寅(2007-2016) + 2016丙申 -> 寅巳申动态凑齐
        chart_1993 = bazi_pan.pa_pan('女', 1993, 12, 26, hour=22, minute=19, include_liuyue=False)
        res_pos = BC.compute_sanxing_trigger(chart_1993, query_years=[2016])
        self.assertTrue(res_pos['triggered'])
        self.assertEqual(len(res_pos['hits']), 1)
        self.assertEqual(res_pos['hits'][0]['triplet'], '寅巳申')
        self.assertEqual(res_pos['hits'][0]['year'], 2016)
        self.assertTrue(res_pos['hits'][0]['dayun_contributed'])
        self.assertTrue(res_pos['hits'][0]['liunian_contributed'])

        # 2) 反例：同年盘在 2025乙巳（大运丁卯），缺寅申 -> 不触发
        res_neg = BC.compute_sanxing_trigger(chart_1993, query_years=[2025])
        self.assertFalse(res_neg['triggered'])
        self.assertEqual(res_neg['hits'], [])

        # 3) 丑戌未正例：原局含丑戌 + 2027丁未 -> 凑齐丑戌未
        chart_cxw = _make_synthetic_chart(
            '男',
            ['己丑', '甲戌', '丙午', '庚寅'],
            dayun_steps=[{'gan_zhi': '乙亥', 'start_age': 21, 'end_age': 30, 'start_year': 2020, 'end_year': 2029}],
        )
        res_cxw = BC.compute_sanxing_trigger(chart_cxw, query_years=[2027])
        self.assertTrue(res_cxw['triggered'])
        self.assertEqual(res_cxw['hits'][0]['triplet'], '丑戌未')

        # 4) 原局已全排除测试：原局自带寅巳申全部三支 -> 必须排除，严禁误报动态三刑
        chart_natal_yss = _make_synthetic_chart(
            '男',
            ['甲寅', '己巳', '庚申', '丙子'],
            dayun_steps=[{'gan_zhi': '庚午', 'start_age': 20, 'end_age': 29, 'start_year': 2020, 'end_year': 2029}],
        )
        res_excl_yss = BC.compute_sanxing_trigger(chart_natal_yss, query_years=[2022, 2025, 2028])
        self.assertFalse(res_excl_yss['triggered'])
        self.assertIn('寅巳申', res_excl_yss['excluded_natal_complete'])

        # 5) 原局已全丑戌未同样排除
        chart_natal_cxw = _make_synthetic_chart(
            '女',
            ['乙丑', '丙戌', '丁未', '庚子'],
            dayun_steps=[{'gan_zhi': '丁亥', 'start_age': 20, 'end_age': 29, 'start_year': 2020, 'end_year': 2029}],
        )
        res_excl_cxw = BC.compute_sanxing_trigger(chart_natal_cxw, query_years=[2021, 2027])
        self.assertFalse(res_excl_cxw['triggered'])
        self.assertIn('丑戌未', res_excl_cxw['excluded_natal_complete'])

    def test_rule2_liunian_cai_branch_marriage_and_stem_divorce(self):
        # 日主甲木：财星为土（戊偏财、己正财；辰戌丑未本气为戊/己财星）
        chart_jia = _make_synthetic_chart('男', ['丙寅', '庚寅', '甲子', '丁卯'])

        # 2024 甲辰：支辰本气戊(偏财) -> 婚窗增益；干甲(比肩) -> 无离异缓释
        r_2024 = BC.compute_liunian_cai(chart_jia, query_years=[2024])
        self.assertTrue(r_2024['triggered'])
        self.assertTrue(r_2024['marriage_window_boost'])
        self.assertFalse(r_2024['lower_divorce_risk'])
        self.assertEqual(r_2024['marriage_boost_years'][0]['zhi_main_ss'], '偏财')

        # 2028 戊申：干戊(偏财) -> 离异风险下降；支申本气庚(七杀) -> 无支财婚窗增益
        r_2028 = BC.compute_liunian_cai(chart_jia, query_years=[2028])
        self.assertTrue(r_2028['triggered'])
        self.assertFalse(r_2028['marriage_window_boost'])
        self.assertTrue(r_2028['lower_divorce_risk'])
        self.assertEqual(r_2028['lower_divorce_years'][0]['gan_ss'], '偏财')

        # 2022 壬寅：干壬(偏印)、支寅本气甲(比肩) -> 均不触发
        r_2022 = BC.compute_liunian_cai(chart_jia, query_years=[2022])
        self.assertFalse(r_2022['triggered'])
        self.assertFalse(r_2022['marriage_window_boost'])
        self.assertFalse(r_2022['lower_divorce_risk'])

    def test_rule3_female_24_40_risk_and_modern_marriage_myths(self):
        # 1) 女命 24-40 大运天干透伤官（甲木日主见丁伤官）+ 大运地支伏吟日支（子）
        chart_f = _make_synthetic_chart(
            '女',
            ['丙寅', '庚寅', '甲子', '壬申'],
            dayun_steps=[
                {'gan_zhi': '丁亥', 'start_age': 22, 'end_age': 31, 'start_year': 2018, 'end_year': 2027},
                {'gan_zhi': '戊子', 'start_age': 32, 'end_age': 41, 'start_year': 2028, 'end_year': 2037},
            ],
        )
        f_risk = BC.compute_female_24_40_marriage_risk(chart_f, current_year=2026)
        self.assertTrue(f_risk['applicable'])
        self.assertTrue(f_risk['triggered'])
        self.assertTrue(f_risk['has_dayun_shangguan'])
        self.assertTrue(f_risk['has_dayun_fuyin'])
        self.assertEqual(f_risk['dayun_shangguan_steps'][0]['gan_zhi'], '丁亥')
        self.assertEqual(f_risk['dayun_fuyin_steps'][0]['gan_zhi'], '戊子')
        self.assertTrue(f_risk['dayun_fuyin_steps'][0]['unentered'])  # 2028 > 2026

        # 2) 女命但伤官/伏吟不在 24-40 岁 -> 不触发
        chart_f_out = _make_synthetic_chart(
            '女',
            ['丙寅', '庚寅', '甲子', '壬申'],
            dayun_steps=[
                {'gan_zhi': '丁子', 'start_age': 45, 'end_age': 54, 'start_year': 2041, 'end_year': 2050},
            ],
        )
        self.assertFalse(BC.compute_female_24_40_marriage_risk(chart_f_out)['triggered'])

        # 3) 男命同样大运 + 原局无财星 + 伤官见官双透 + 伤官佩印 -> 女命规则不触发，现代护栏检出全部 5 项伪口诀
        # 日主甲木：年干丁(伤官)、月干辛(正官)、时干癸(正印)，地支寅卯子亥均无财星，大运24-40见戊子伏吟日支子
        chart_m_myths = _make_synthetic_chart(
            '男',
            ['丁卯', '辛亥', '甲子', '癸卯'],
            dayun_steps=[
                {'gan_zhi': '丁子', 'start_age': 26, 'end_age': 35, 'start_year': 2020, 'end_year': 2029},
            ],
        )
        m_f_risk = BC.compute_female_24_40_marriage_risk(chart_m_myths)
        self.assertFalse(m_f_risk['applicable'])
        self.assertFalse(m_f_risk['triggered'])

        myths = BC.compute_marriage_myth_guardrails(chart_m_myths)
        self.assertTrue(myths['triggered'])
        for expected_myth in ('男·原局无财星', '伤官见官双透', '透正官', '伤官佩印', '男·24-40伏吟日支'):
            self.assertIn(expected_myth, myths['patterns_detected'])
        self.assertIn('不得按旧口诀误扣婚分', myths['guardrail_note'])

        # 现代伪口诀绝不提高 marriage_instability raw_score
        ev = BC.evaluate_calibrated_signals(chart_m_myths, query_years=[2022])
        self.assertLessEqual(ev['probabilities']['marriage_instability']['raw_score'], 0.0)

        # 反例：无上述 5 项伪口诀的女命盘 -> myths 不触发
        chart_no_myth = _make_synthetic_chart('女', ['甲寅', '丙寅', '甲午', '戊辰'])
        self.assertFalse(BC.compute_marriage_myth_guardrails(chart_no_myth)['triggered'])

    def test_rule4_siku_floor_positive_negative_and_guard_flags(self):
        # 正例：年辰 + 时戌（2库）+ 月干癸(正印透干)
        chart_2ku = _make_synthetic_chart('男', ['甲辰', '癸酉', '甲子', '甲戌'])
        sk_pos = BC.compute_siku_floor(chart_2ku)
        self.assertTrue(sk_pos['triggered'])
        self.assertEqual(sk_pos['count'], 2)
        self.assertTrue(sk_pos['floor_only'])
        self.assertTrue(sk_pos['cannot_override_yintou_cap'])
        self.assertTrue(sk_pos['yin_tou_present'])

        # 反例：仅 1 库（年辰）
        chart_1ku = _make_synthetic_chart('男', ['甲辰', '丙寅', '甲子', '甲午'])
        sk_neg = BC.compute_siku_floor(chart_1ku)
        self.assertFalse(sk_neg['triggered'])
        self.assertEqual(sk_neg['count'], 1)
        self.assertTrue(sk_neg['floor_only'])
        self.assertTrue(sk_neg['cannot_override_yintou_cap'])

        # 校准概率：四库>=2 显著抬升 xiaokang_floor
        ev_2ku = BC.evaluate_calibrated_signals(chart_2ku)
        ev_1ku = BC.evaluate_calibrated_signals(chart_1ku)
        self.assertGreater(
            ev_2ku['probabilities']['xiaokang_floor']['calibrated_prob'],
            ev_1ku['probabilities']['xiaokang_floor']['calibrated_prob'],
        )

    def test_rule5_zhen_caiduo_shenruo_positive_and_negative(self):
        # 正例：2004-09-14 00:30 男（已知真·财多身弱固定测试盘）
        chart_pos = bazi_pan.pa_pan('男', 2004, 9, 14, hour=0, minute=30, include_liuyue=False)
        r_pos = BC.compute_zhen_caiduo_shenruo(chart_pos)
        self.assertTrue(r_pos['triggered'])
        self.assertTrue(r_pos['favors_employed_career'])
        self.assertTrue(r_pos['caps_high_wealth'])
        self.assertFalse(r_pos['exempts_cashflow_debt_risk'])

        ev_pos = BC.evaluate_calibrated_signals(chart_pos)
        self.assertGreater(
            ev_pos['probabilities']['career_employed']['calibrated_prob'],
            ev_pos['probabilities']['career_employed']['base_rate'],
        )
        self.assertFalse(ev_pos['extreme_gate']['passed'])
        self.assertTrue(any('真·财多身弱' in v for v in ev_pos['extreme_gate']['ceiling_vetoes']))

        # 反例：得令盘（1913男）与多印盘（1970男）均不误触真·财多身弱
        for y, m, d, h in ((1913, 1, 19, 22), (1970, 5, 31, 2)):
            c_neg = bazi_pan.pa_pan('男', y, m, d, hour=h, minute=0, include_liuyue=False)
            self.assertFalse(BC.compute_zhen_caiduo_shenruo(c_neg)['triggered'])

    def test_rule6_piancai_revealed_positive_and_negative(self):
        # 正例：日主甲木，时干透戊(偏财)
        chart_pc = _make_synthetic_chart('男', ['甲寅', '丙寅', '甲子', '戊辰'])
        r_pos = BC.compute_piancai_revealed(chart_pc)
        self.assertTrue(r_pos['triggered'])
        self.assertEqual(r_pos['positions'], ['时干戊'])

        # 反例：日主甲木，仅透己(正财)，不透偏财
        chart_zc = _make_synthetic_chart('男', ['甲寅', '丙寅', '甲子', '己巳'])
        r_neg = BC.compute_piancai_revealed(chart_zc)
        self.assertFalse(r_neg['triggered'])
        self.assertEqual(r_neg['positions'], [])

        ev_pc = BC.evaluate_calibrated_signals(chart_pc)
        ev_zc = BC.evaluate_calibrated_signals(chart_zc)
        self.assertLess(
            ev_pc['probabilities']['edu_bachelor_plus']['calibrated_prob'],
            ev_zc['probabilities']['edu_bachelor_plus']['calibrated_prob'],
        )


class CalibrationProbabilityAndGateTest(unittest.TestCase):
    """测试校准概率 schema、Platt/Isotonic 单调与有界性、以及极值放行闸门。"""

    def test_calibrated_probability_schema_and_platt_isotonic_hooks(self):
        # 1) Platt 单调性与 [0, 1] 边界检验
        grid = [-10.0, -3.0, -1.0, -0.5, 0.0, 0.5, 1.0, 3.0, 10.0]
        platt_vals = [BC.platt_scale(x, a=1.25, b=-0.15) for x in grid]
        for p in platt_vals:
            self.assertGreaterEqual(p, 0.0)
            self.assertLessEqual(p, 1.0)
        for i in range(len(platt_vals) - 1):
            self.assertLessEqual(platt_vals[i], platt_vals[i + 1])

        # 2) Isotonic 分段线性单调性与 [0, 1] 边界检验
        knots = [(-2.0, 0.12), (-0.5, 0.30), (0.0, 0.45), (0.8, 0.68), (2.0, 0.89)]
        iso_vals = [BC.isotonic_lookup(x, knots) for x in (-5.0, -2.0, -1.25, 0.0, 0.4, 0.8, 1.5, 5.0)]
        for p in iso_vals:
            self.assertGreaterEqual(p, 0.0)
            self.assertLessEqual(p, 1.0)
        for i in range(len(iso_vals) - 1):
            self.assertLessEqual(iso_vals[i], iso_vals[i + 1])
        self.assertAlmostEqual(BC.isotonic_lookup(-1.25, knots), 0.21, places=4)

        # 3) evaluate_calibrated_signals 返回结构 + JSON 可序列化 + 外部标定器注入
        chart = bazi_pan.pa_pan('女', 1993, 12, 26, hour=22, minute=19, include_liuyue=False)
        res_default = BC.evaluate_calibrated_signals(chart)
        self.assertEqual(res_default['version'], 'v5.2-calibrated')
        # 必须完全 JSON 可序列化
        json.dumps(res_default, ensure_ascii=False)

        req_domains = ('xiaokang_floor', 'career_employed', 'edu_bachelor_plus', 'marriage_instability')
        req_fields = {'raw_score', 'base_rate', 'calibrated_prob', 'target_scope', 'sample_n', 'calibration_method', 'guardrail'}
        has_disk_params = os.path.isfile(BC.DEFAULT_CALIBRATION_PARAMS_PATH)
        for d in req_domains:
            self.assertIn(d, res_default['probabilities'])
            obj = res_default['probabilities'][d]
            self.assertTrue(req_fields <= set(obj.keys()), f'{d} 缺字段')
            if has_disk_params:
                self.assertIn(obj['calibration_method'], ('platt', 'isotonic'))
            else:
                self.assertEqual(obj['calibration_method'], 'laplace_empirical')
            self.assertGreaterEqual(obj['calibrated_prob'], 0.0)
            self.assertLessEqual(obj['calibrated_prob'], 1.0)

        # 空字典显式回退至 Laplace 平滑经验基准
        res_fallback = BC.evaluate_calibrated_signals(chart, calibrator_params={})
        for d in req_domains:
            self.assertEqual(res_fallback['probabilities'][d]['calibration_method'], 'laplace_empirical')

        # 4) 注入 Platt + Isotonic 标定参数
        custom_params = {
            'xiaokang_floor': {'method': 'platt', 'a': 1.1, 'b': 0.2, 'sample_n': 1567},
            'career_employed': {'method': 'isotonic', 'points': [[-1.0, 0.25], [0.0, 0.50], [1.0, 0.78]], 'sample_n': 683},
        }
        res_cal = BC.evaluate_calibrated_signals(chart, calibrator_params=custom_params)
        self.assertEqual(res_cal['probabilities']['xiaokang_floor']['calibration_method'], 'platt')
        self.assertEqual(res_cal['probabilities']['career_employed']['calibration_method'], 'isotonic')
        self.assertEqual(res_cal['probabilities']['edu_bachelor_plus']['calibration_method'], 'laplace_empirical')

        # 5) 临时 calibration_params.json 文件加载测试
        with tempfile.NamedTemporaryFile('w', suffix='.json', encoding='utf-8', delete=False) as tf:
            json.dump({'domains': custom_params}, tf)
            tmp_path = tf.name
        try:
            loaded = BC.load_calibration_params(tmp_path)
            self.assertIsNotNone(loaded)
            res_file = BC.evaluate_calibrated_signals(chart, calibrator_params=loaded)
            self.assertEqual(res_file['probabilities']['xiaokang_floor']['calibration_method'], 'platt')
            self.assertEqual(res_file['probabilities']['career_employed']['calibration_method'], 'isotonic')
        finally:
            os.unlink(tmp_path)

        # 6) prompt_block_compact 长度 <= 450 且零禁用词
        self.assertLessEqual(len(res_default['prompt_block_compact']), 450)
        for bw in ('严禁', '铁律', '真金'):
            self.assertNotIn(bw, res_default['prompt_block_compact'])

    def test_extreme_gate_blocks_single_weak_with_yintou_and_unlocks_multi_strong(self):
        # 场景 A：四库>=2（仅托底弱信号） + 印透压上限 -> 必须拦截，落常规档
        chart_weak_yintou = _make_synthetic_chart(
            '男',
            ['甲辰', '癸酉', '甲子', '甲戌'],
            ba_overrides={'shishang_shengcai_3': False, 'yin_tou_gan': True, 'cai_duo_shen_ruo': False},
        )
        ev_a = BC.evaluate_calibrated_signals(chart_weak_yintou)
        gate_a = ev_a['extreme_gate']
        self.assertFalse(gate_a['passed'])
        self.assertTrue(any('印透' in v for v in gate_a['ceiling_vetoes']))
        self.assertTrue(any('四库' in w for w in gate_a['weak_or_floor_excluded']))
        self.assertIn('常规档', gate_a['verdict'])

        # 场景 B：单条强信号（仅食伤生财三条件，无紫微共振，无否决）-> 不足 2 条仍拦截
        chart_one_strong = _make_synthetic_chart(
            '男',
            ['甲寅', '丙寅', '甲子', '戊辰'],
            ba_overrides={'shishang_shengcai_3': True, 'yin_tou_gan': False, 'guanyin_both_tou': False, 'cai_duo_shen_ruo': False},
        )
        ev_b = BC.evaluate_calibrated_signals(chart_one_strong, ziwei_summary={})
        self.assertFalse(ev_b['extreme_gate']['passed'])
        self.assertEqual(len(ev_b['extreme_gate']['independent_strong_signals']), 1)

        # 场景 C：>=2 条独立强信号（八字食伤生财三条件 + 紫微长连环忌终落六内）且无否决 -> 放行！
        ev_c = BC.evaluate_calibrated_signals(
            chart_one_strong,
            ziwei_summary={'long_chain_ji_nei': True},
        )
        gate_c = ev_c['extreme_gate']
        self.assertTrue(gate_c['passed'])
        self.assertGreaterEqual(len(gate_c['independent_strong_signals']), 2)
        self.assertEqual(gate_c['ceiling_vetoes'], [])
        self.assertIn('放行通过', gate_c['verdict'])

        # 场景 D：>=2 条独立强信号，但存在未化解的印透压上限 -> 仍被封顶否决拦截
        chart_two_strong_vetoed = _make_synthetic_chart(
            '男',
            ['癸卯', '丙寅', '甲子', '戊辰'],
            ba_overrides={'shishang_shengcai_3': True, 'yin_tou_gan': True, 'cai_duo_shen_ruo': False},
        )
        ev_d = BC.evaluate_calibrated_signals(
            chart_two_strong_vetoed,
            ziwei_summary={'long_chain_ji_nei': True},
        )
        self.assertFalse(ev_d['extreme_gate']['passed'])
        self.assertTrue(any('印透' in v for v in ev_d['extreme_gate']['ceiling_vetoes']))


class ProductionCleanupAndPreviewIntegrationTest(unittest.TestCase):
    """验证旧伪标签已清除、紫微三盘规则完好、/api/ai-prompt-preview 双模式完整接入。"""

    def setUp(self):
        self.client = app_mod.app.test_client()

    def test_falsified_legacy_tag_absent_in_static_and_rules_while_ziwei_intact(self):
        app_js = H.read(os.path.join(H.PROJ, 'static', 'app.js'))
        ziwei_md = H.read(os.path.join(H.PROJ, 'ziwei_rules.md'))
        rules_json = H.read(H.RULES)
        evidence_md = H.read(H.EVIDENCE)

        for fname, content in (
            ('static/app.js', app_js),
            ('ziwei_rules.md', ziwei_md),
            ('spec/rules.json', rules_json),
            ('evidence.md', evidence_md),
        ):
            self.assertNotIn('地盘本夫冲共宗', content, f'{fname} 仍残留证伪标签 地盘本夫冲共宗')
            self.assertNotIn('本夫冲共宗', content, f'{fname} 仍残留证伪标签 本夫冲共宗')
            self.assertNotIn('未婚37', content, f'{fname} 仍残留证伪标签 未婚37')

        # 确认核心紫微三盘已验证规则完好未削弱
        self.assertIn('天盘非壬真CD', app_js)
        self.assertIn('人盘福德飞D入夫官护婚', app_js)
        self.assertIn('本夫冲归魂', app_js)

    def test_ai_prompt_preview_both_modes_include_calibrated_signals_and_guardrails(self):
        chart = bazi_pan.pa_pan('女', 1993, 12, 26, hour=22, minute=19, include_liuyue=False)
        bazi_text = bazi_pan.format_result(chart) + '\n\n' + bazi_pan.format_bazi_ai_digest(chart)
        bazi_signals = dict(chart['bazi_analysis'])
        bazi_signals['gender'] = chart['性别']
        bazi_signals['hour_known'] = True
        ziwei_signals = {
            'zw_score': 0.0,
            'has_fq_zuoyou': False,
            'has_zhengwei_untriggered': False,
            'zw_gl_bc_add': 0,
            'marriage_resonance_years': [],
            'hour_known': True,
        }
        dummy_ziwei = '【紫微天地人三盘预计算】V5.1分=0\n- 财富真金: 天盘长连环忌终[命宫](六内✅)\n' + ('宫位明细行\n' * 60)

        payload_base = {
            'scope': 'both',
            'bazi_text': bazi_text,
            'bazi_chart': chart,
            'ziwei_context': dummy_ziwei,
            'bazi_signals': bazi_signals,
            'ziwei_signals': ziwei_signals,
            'query_years': [2016, 2026],
            'messages': [{'role': 'user', 'content': '请问我哪年结婚？'}],
        }

        res_compact = self.client.post('/api/ai-prompt-preview', json={**payload_base, 'prompt_mode': 'compact'})
        res_full = self.client.post('/api/ai-prompt-preview', json={**payload_base, 'prompt_mode': 'full'})
        self.assertEqual(res_compact.status_code, 200)
        self.assertEqual(res_full.status_code, 200)

        d_compact = res_compact.get_json()
        d_full = res_full.get_json()

        for mode_name, data in (('compact', d_compact), ('full', d_full)):
            # 向后兼容全部旧键 + 新增 calibrated_signals
            for key in ('prompt_mode', 'route', 'system_prompt', 'metrics', 'fusion', 'calibrated_signals'):
                self.assertIn(key, data, f'{mode_name} 响应缺少键 {key}')
            cs = data['calibrated_signals']
            self.assertIsNotNone(cs)
            self.assertEqual(cs['version'], 'v5.2-calibrated')
            self.assertTrue(cs['rules']['sanxing_trigger']['triggered'])  # 2016 丙申触发寅巳申

            sp = data['system_prompt']
            # 确认旧伪标签绝不出现在 Prompt 中
            self.assertNotIn('地盘本夫冲共宗', sp)
            self.assertNotIn('本夫冲共宗', sp)
            self.assertNotIn('未婚37', sp)

            # 确认注入校准块与核心现实护栏
            self.assertIn('【V5.2 校准八字实证信号】', sp)
            self.assertIn('婚险S=0仅表示未检出高危离异硬象，绝不等于「必然已婚或不离」', sp)
            self.assertIn('极值放行门槛', sp)
            self.assertIn('四库≥2仅托底线', sp)
            self.assertIn('印透压上限', sp)
            self.assertIn('食伤生财防负债', sp)
            self.assertIn('奥卡姆剃刀', sp)

        # compact 模式保持零禁用词且精简紧凑
        self.assertEqual(d_compact['metrics']['banned_word_total'], 0)
        self.assertLessEqual(d_compact['metrics']['checklist_chars'], 3000)
        self.assertLess(d_compact['metrics']['total_chars'], d_full['metrics']['total_chars'] - 20000)

    def test_scope_bazi_and_scope_ziwei_behavior(self):
        chart = bazi_pan.pa_pan('男', 2004, 9, 14, hour=0, minute=30, include_liuyue=False)
        r_bazi = self.client.post('/api/ai-prompt-preview', json={
            'scope': 'bazi',
            'prompt_mode': 'compact',
            'bazi_chart': chart,
            'messages': [{'role': 'user', 'content': '我适合上班还是创业？'}],
        })
        self.assertEqual(r_bazi.status_code, 200)
        db = r_bazi.get_json()
        self.assertIsNotNone(db['calibrated_signals'])
        self.assertTrue(db['calibrated_signals']['rules']['zhen_caiduo_shenruo']['triggered'])
        self.assertIn('【V5.2 校准八字实证信号】', db['system_prompt'])
        self.assertEqual(db['metrics']['banned_word_total'], 0)

        r_zw = self.client.post('/api/ai-prompt-preview', json={
            'scope': 'ziwei',
            'prompt_mode': 'compact',
            'ziwei_context': '【紫微】测试摘要',
            'messages': [{'role': 'user', 'content': '帮我看婚姻'}],
        })
        self.assertEqual(r_zw.status_code, 200)
        dz = r_zw.get_json()
        self.assertIsNone(dz['calibrated_signals'])
        self.assertNotIn('【V5.2 校准八字实证信号】', dz['system_prompt'])


if __name__ == '__main__':
    unittest.main()
