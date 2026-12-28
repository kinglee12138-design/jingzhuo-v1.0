# -*- coding: utf-8 -*-
"""V5.6 Phase 2C/2D 专项单元测试：两档 6 规则契约、年龄展示过滤、纯大白话 plain、hour_known=False 完整链路与通讯录存取。"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_TESTS_DIR = Path(__file__).resolve().parent
_CANDIDATE_APP = _TESTS_DIR.parent / 'app'
_ROOT_DIR = _CANDIDATE_APP if (_CANDIDATE_APP / 'bazi_calibration.py').is_file() else _TESTS_DIR.parent
if str(_ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(_ROOT_DIR))

import app as app_mod  # noqa: E402
import bazi_calibration as BC  # noqa: E402
import bazi_pan  # noqa: E402


PRIMARY_IDS = {'S1', 'S2', 'K9'}
AUX_IDS = {'liunian_cai_branch', 'M-02', 'B9'}
ALLOWED_IDS = PRIMARY_IDS | AUX_IDS
FORBIDDEN_TOP_IDS = {'B1', 'R2', 'sanxing', 'sanxing_trigger', 'liunian_cai', 'L16', 'L-16', 'M-01'}
FORBIDDEN_GLOBAL_WORDS = ('%', '几成', '概率为', '3.08')
FORBIDDEN_PLAIN_JARGON_AND_PROB = (
    '日支', '比劫', '劫财', '冲刑害', '破日支', '男命', '流年',
    '身强', '身弱', '财星', '官星', '本气', '群体统计', '群体记录', '复现',
    '%', '倍', '成', '概率', '一定', '必定', '保证',
)
EXPECTED_PLAIN_MAP = {
    'S1': '以前老数据里，碰上这种年份，生病或磕碰受伤的记录多一点。',
    'S2': '以前老数据里，碰上这种年份，花大钱或破财的记录多一点（只针对一部分命盘格局）。',
    'K9': '以前老数据里，对男性来说，碰上这种年份，换岗丢工作、降职或破财的记录多一点。',
    'B9': '以前老数据里，对男性来说，碰上这种年份，合伙分钱或意外花钱的记录多一点；不过这条证据比较弱，也有可能只是巧合。',
    'liunian_cai_branch': '以前老数据里，这种年份结婚的人多一点；但只数了有没有结婚，分不出过得好不好，换一批新数据也没再测出来。',
    'M-02': '以前老数据里，18–42 岁碰上这种年份，头一回结婚的人多一点；但只数了有没有结婚，分不出过得好不好，换一批新数据也没再测出来。',
}
REQUIRED_SIGNAL_KEYS = {
    'id', 'tier', 'domain', 'plain', 'ratio', 'ratio_label',
    'ci', 'sample_n', 'scope', 'basis', 'guardrail', 'cross_corpus_note',
    'trigger_detail', 'overlap_ids', 'sub_notes',
}


def _collect_expected_liunian(chart: dict) -> dict:
    expected = {}
    for step in (chart.get('大运') or {}).get('steps') or []:
        for ln in step.get('liu_nian') or []:
            yr = int(ln['year'])
            if yr not in expected:
                expected[yr] = (str(ln['gan_zhi']), int(ln['age']))
    return expected


def _assert_phase2d_contract(testcase: unittest.TestCase, timeline: list):
    raw_json = json.dumps(timeline, ensure_ascii=False)
    for bad in FORBIDDEN_GLOBAL_WORDS:
        testcase.assertNotIn(bad, raw_json, f'risk_timeline 任意字符串中严禁出现 {bad!r}')

    for item in timeline:
        testcase.assertEqual(set(item.keys()), {'year', 'ganzhi', 'age', 'signals'})
        testcase.assertIsInstance(item['year'], int)
        testcase.assertIsInstance(item['ganzhi'], str)
        testcase.assertEqual(len(item['ganzhi']), 2)
        testcase.assertIsInstance(item['age'], int)
        testcase.assertIsInstance(item['signals'], list)

        age = item['age']
        sig_ids_in_year = [s['id'] for s in item['signals']]
        testcase.assertEqual(len(sig_ids_in_year), len(set(sig_ids_in_year)), f'{item["year"]}年不得重复规则')
        sig_by_id = {s['id']: s for s in item['signals']}

        for sig in item['signals']:
            testcase.assertEqual(set(sig.keys()), REQUIRED_SIGNAL_KEYS)
            sid = sig['id']
            testcase.assertIn(sid, ALLOWED_IDS)
            testcase.assertNotIn(sid, FORBIDDEN_TOP_IDS)
            expected_tier = 'primary' if sid in PRIMARY_IDS else 'aux'
            testcase.assertEqual(sig['tier'], expected_tier)

            # 年龄展示过滤硬断言
            if sid in ('liunian_cai_branch', 'M-02'):
                testcase.assertGreaterEqual(age, 18, f'{sid} 严禁在 {age} 岁出现')
                testcase.assertLessEqual(age, 42, f'{sid} 严禁在 {age} 岁出现')
            elif sid in ('S2', 'B9', 'K9'):
                testcase.assertGreaterEqual(age, 18, f'{sid} 严禁在 {age} 岁出现')

            # 纯净大白话 plain 硬断言
            testcase.assertEqual(sig['plain'], EXPECTED_PLAIN_MAP[sid])
            for bad_word in FORBIDDEN_PLAIN_JARGON_AND_PROB:
                testcase.assertNotIn(bad_word, sig['plain'], f'plain 严禁包含 {bad_word!r}: {sig["plain"]!r}')

            testcase.assertIsInstance(sig['ratio_label'], str)
            testcase.assertTrue(sig['ratio_label'].strip())
            if sig['ratio'] is not None:
                testcase.assertIsInstance(sig['ratio'], (int, float))
            if sig['ci'] is not None:
                testcase.assertIsInstance(sig['ci'], list)
                testcase.assertEqual(len(sig['ci']), 2)
            testcase.assertIsInstance(sig['sub_notes'], list)
            testcase.assertIsInstance(sig['overlap_ids'], list)
            # overlap_ids 严格对称且指向同年另一条实际输出的规则
            for oid in sig['overlap_ids']:
                testcase.assertIn(oid, ALLOWED_IDS)
                testcase.assertNotEqual(oid, sid)
                testcase.assertIn(oid, sig_by_id)
                testcase.assertIn(sid, sig_by_id[oid]['overlap_ids'])


class V56Phase2DRiskTimelineTest(unittest.TestCase):
    """全面核验 Phase 2C/2D 两档 6 规则、年龄展示过滤、纯白话 plain、B1 折叠、重叠互标与确定性。"""

    def test_schema_sorted_unique_and_lichun_spring_boundary_age(self):
        boundary_dates = [
            ('男', 1996, 2, 10, 10, 0),
            ('女', 1996, 1, 20, 9, 30),
            ('男', 1993, 12, 26, 22, 19),
        ]
        for gender, y, m, d, hh, mm in boundary_dates:
            with self.subTest(gender=gender, y=y, m=m, d=d):
                chart = bazi_pan.pa_pan(gender, y, m, d, hour=hh, minute=mm, include_liuyue=False)
                expected = _collect_expected_liunian(chart)
                tl = BC.build_risk_timeline(chart, gender=gender)

                self.assertTrue(tl)
                years = [item['year'] for item in tl]
                self.assertEqual(years, sorted(expected.keys()))
                self.assertEqual(len(years), len(set(years)))

                for item in tl:
                    exp_gz, exp_age = expected[item['year']]
                    self.assertEqual(item['ganzhi'], exp_gz)
                    self.assertEqual(item['age'], exp_age)

                _assert_phase2d_contract(self, tl)

                # M-02 命中年份与 bazi_pan.marriage_spouse_tou_years 100% 一致
                m02_years = {it['year'] for it in tl if any(s['id'] == 'M-02' for s in it['signals'])}
                expected_m02 = {int(x['year']) for x in chart['bazi_analysis']['marriage_spouse_tou_years']}
                self.assertEqual(m02_years, expected_m02)

        chart_boundary = bazi_pan.pa_pan('男', 1996, 2, 10, hour=10, minute=0, include_liuyue=False)
        tl_boundary = BC.build_risk_timeline(chart_boundary, gender='男')
        self.assertEqual(tl_boundary[0]['year'], 1996)
        self.assertEqual(tl_boundary[0]['age'], 1)

    def test_age_display_filters_exact_boundaries_17_18_42_43(self):
        # 1) 1990-02-02 04:00 男命（戊戌日柱·身强）：
        #    17岁=2006丙戌（支戌比肩 -> 若不过滤会触发S2；过滤后 S2 严禁出现）
        #    18岁=2007丁亥（支亥水财 -> liunian_cai_branch + M-02 均应出现）
        #    19岁=2008戊子（干戊比肩 -> S2 应出现；支子正财 -> liunian_cai_branch + M-02）
        #    42岁=2031辛亥（支亥偏财 -> liunian_cai_branch + M-02 均应出现）
        #    43岁=2032壬子（干支皆水财 -> liunian_cai_branch 与 M-02 均严禁出现！）
        #    1岁..17岁内（如 2003癸未 14岁：支未破戌/刑戌/劫财 -> 仅 S1 保留，S2/K9 严禁出现；1999己卯 10岁：干己劫财 -> B9 严禁出现）
        chart_m = bazi_pan.pa_pan('男', 1990, 2, 2, hour=4, minute=0, include_liuyue=False)
        tl_m = BC.build_risk_timeline(chart_m, gender='男')
        _assert_phase2d_contract(self, tl_m)
        by_age_m = {it['age']: it for it in tl_m}

        # 17岁(2006丙戌)：S2/B9/K9/liunian_cai_branch/M-02 全部不出现
        self.assertEqual([s['id'] for s in by_age_m[17]['signals']], [])
        # 14岁(2003癸未)：S1 保留（全年龄），但 K9/S2 被成年过滤掉且 S1.overlap_ids 必须为空
        sigs_14 = {s['id']: s for s in by_age_m[14]['signals']}
        self.assertEqual(list(sigs_14.keys()), ['S1'])
        self.assertEqual(sigs_14['S1']['overlap_ids'], [])
        # 10岁(1999己卯，干己劫财)：B9 与 S2 均被成年过滤掉
        self.assertNotIn('B9', [s['id'] for s in by_age_m[10]['signals']])
        self.assertNotIn('S2', [s['id'] for s in by_age_m[10]['signals']])

        # 18岁(2007丁亥) 与 42岁(2031辛亥)：liunian_cai_branch 与 M-02 均出现且互标
        for age_hit in (18, 19, 42):
            sigs = {s['id']: s for s in by_age_m[age_hit]['signals']}
            self.assertIn('liunian_cai_branch', sigs)
            self.assertIn('M-02', sigs)
            self.assertEqual(sigs['liunian_cai_branch']['overlap_ids'], ['M-02'])
            self.assertEqual(sigs['M-02']['overlap_ids'], ['liunian_cai_branch'])

        # 43岁(2032壬子，支子财)：超出 42 岁，liunian_cai_branch 与 M-02 均严禁出现
        sigs_43 = {s['id']: s for s in by_age_m[43]['signals']}
        self.assertNotIn('liunian_cai_branch', sigs_43)
        self.assertNotIn('M-02', sigs_43)

        # 2) 验证 S2 / B9 / K9 在 17 岁不出现、18 岁正好出现（寻找 18 岁触发 K9/B9/S2 的真实命盘）
        #    1998-02-02 04:00? 简单直接：1999-02-05 男命 18岁=2016丙申；构造 1998/1999 边界直接校验：
        #    1999-12-26 22:19（或 2000 庚辰）——直接检查已知 18 岁命盘：
        #    对于 1990-02-02 男命：19岁(2008戊子)触发 S2，20岁(2009己丑)触发 B9+S2，26岁(2015乙未)触发 K9+S1+S2；
        #    再验证一张恰好 17 岁触发干支条件、18 岁触发 S2/B9/K9 的命盘：
        #    男命 2002-02-06 04:00 -> 17岁=2018戊戌, 18岁=2019己亥
        chart_18 = bazi_pan.pa_pan('男', 1991, 2, 10, hour=4, minute=0, include_liuyue=False)
        tl_18 = BC.build_risk_timeline(chart_18, gender='男')
        _assert_phase2d_contract(self, tl_18)
        for it in tl_18:
            if it['age'] < 18:
                for sid in ('S2', 'B9', 'K9', 'liunian_cai_branch', 'M-02'):
                    self.assertNotIn(sid, [s['id'] for s in it['signals']])

        # 显式验证恰好 age==17 不出、age==18 出的合成 liu_nian 边界（同干支放 17 岁与 18 岁对比）
        chart_exact = bazi_pan.pa_pan('男', 1990, 2, 2, hour=4, minute=0, include_liuyue=False)
        # 己未干支对戊戌日柱同时触发 S1(未戌刑) + S2(干支劫财) + K9(未戌破) + B9(干己劫财)
        # 丁亥干支对戊戌日柱触发 liunian_cai_branch + M-02
        synth_chart = dict(chart_exact)
        synth_chart['大运'] = {
            'steps': [{
                'index': 1,
                'is_childhood': False,
                'gan_zhi': '戊寅',
                'start_age': 17,
                'end_age': 43,
                'start_year': 2006,
                'end_year': 2032,
                'liu_nian': [
                    {'year': 2006, 'age': 17, 'gan_zhi': '己未'},  # 17岁：S2/B9/K9 必须过滤，仅留 S1
                    {'year': 2007, 'age': 18, 'gan_zhi': '己未'},  # 18岁：S1/S2/K9/B9 全部出现
                    {'year': 2008, 'age': 17, 'gan_zhi': '丁亥'},  # 17岁：支财/M-02 必须过滤
                    {'year': 2009, 'age': 18, 'gan_zhi': '丁亥'},  # 18岁：支财/M-02 出现
                    {'year': 2031, 'age': 42, 'gan_zhi': '丁亥'},  # 42岁：支财/M-02 出现
                    {'year': 2032, 'age': 43, 'gan_zhi': '丁亥'},  # 43岁：支财/M-02 必须过滤
                ],
            }]
        }
        tl_s = BC.build_risk_timeline(synth_chart, gender='男')
        _assert_phase2d_contract(self, tl_s)
        s_by_yr = {it['year']: [s['id'] for s in it['signals']] for it in tl_s}
        self.assertEqual(s_by_yr[2006], ['S1'])
        self.assertEqual(set(s_by_yr[2007]), {'S1', 'S2', 'K9', 'B9'})
        self.assertEqual(s_by_yr[2008], [])
        self.assertEqual(set(s_by_yr[2009]), {'liunian_cai_branch', 'M-02'})
        self.assertEqual(set(s_by_yr[2031]), {'liunian_cai_branch', 'M-02'})
        self.assertEqual(s_by_yr[2032], [])

    def test_gender_splits_overlaps_b1_sub_notes_and_self_xing(self):
        # 1) 男命仅干财(无支财) vs 女命仅支财(无官) vs 女命仅官(无支财)
        chart_m = bazi_pan.pa_pan('男', 1990, 2, 2, hour=4, minute=0, include_liuyue=False)
        tl_m = BC.build_risk_timeline(chart_m, gender='男')
        by_yr_m = {it['year']: it for it in tl_m}
        for yr_stem_only in (2012, 2013, 2022, 2023):
            sigs = {s['id']: s for s in by_yr_m[yr_stem_only]['signals']}
            self.assertIn('M-02', sigs)
            self.assertNotIn('liunian_cai_branch', sigs)

        # 2019 己亥：S2 + B9 互标
        sigs_2019 = {s['id']: s for s in by_yr_m[2019]['signals']}
        self.assertIn('B9', sigs_2019['S2']['overlap_ids'])
        self.assertIn('S2', sigs_2019['B9']['overlap_ids'])

        # 2039 己未（50岁）：S1/S2/K9/B9 四重互标
        sigs_2039 = {s['id']: s for s in by_yr_m[2039]['signals']}
        self.assertEqual(sigs_2039['S1']['overlap_ids'], ['K9'])
        self.assertEqual(sigs_2039['S2']['overlap_ids'], ['B9'])
        self.assertEqual(set(sigs_2039['K9']['overlap_ids']), {'S1', 'B9'})
        self.assertEqual(set(sigs_2039['B9']['overlap_ids']), {'S2', 'K9'})
        self.assertEqual(sigs_2039['S1']['sub_notes'][0]['id'], 'B1')

        # 女命同日主：仅支财年(2007/2008/2019/2020)无 M-02；仅官年(2010/2011/2014/2015)无支财；绝无 B9/K9
        chart_f = bazi_pan.pa_pan('女', 1990, 2, 2, hour=4, minute=0, include_liuyue=False)
        tl_f = BC.build_risk_timeline(chart_f, gender='女')
        _assert_phase2d_contract(self, tl_f)
        all_ids_f = {s['id'] for it in tl_f for s in it['signals']}
        self.assertNotIn('K9', all_ids_f)
        self.assertNotIn('B9', all_ids_f)
        by_yr_f = {it['year']: it for it in tl_f}
        for yr_bc in (2007, 2008, 2019, 2020):
            self.assertIn('liunian_cai_branch', {s['id'] for s in by_yr_f[yr_bc]['signals']})
            self.assertNotIn('M-02', {s['id'] for s in by_yr_f[yr_bc]['signals']})
        for yr_g in (2010, 2011, 2014, 2015):
            self.assertIn('M-02', {s['id'] for s in by_yr_f[yr_g]['signals']})
            self.assertNotIn('liunian_cai_branch', {s['id'] for s in by_yr_f[yr_g]['signals']})

        # 2) 男命巳日支（1993-12-26）：2016 丙申（24岁）S1/K9 互标 + B1 仅在 S1 sub_notes；2019 己亥纯冲无 B1
        chart_si = bazi_pan.pa_pan('男', 1993, 12, 26, hour=22, minute=19, include_liuyue=False)
        tl_si = BC.build_risk_timeline(chart_si, gender='男')
        _assert_phase2d_contract(self, tl_si)
        by_yr_si = {it['year']: it for it in tl_si}
        sigs_2016 = {s['id']: s for s in by_yr_si[2016]['signals']}
        self.assertEqual(sigs_2016['S1']['overlap_ids'], ['K9'])
        self.assertEqual(sigs_2016['K9']['overlap_ids'], ['S1'])
        self.assertEqual(sigs_2016['S1']['sub_notes'][0]['id'], 'B1')
        self.assertEqual({s['id']: s for s in by_yr_si[2019]['signals']}['S1']['sub_notes'], [])

        # 3) 自刑支（辰/午/酉/亥）绝不触发 S1
        for expected_zhi, (y, m, d, hh, mm) in {
            '辰': (1990, 6, 8, 10, 0),
            '午': (1990, 6, 10, 10, 0),
            '酉': (1990, 6, 1, 10, 0),
            '亥': (1990, 6, 3, 10, 0),
        }.items():
            ch = bazi_pan.pa_pan('女', y, m, d, hour=hh, minute=mm, include_liuyue=False)
            self.assertEqual(ch['日主']['地支'], expected_zhi)
            tl = BC.build_risk_timeline(ch, gender='女')
            for it in tl:
                if it['ganzhi'][1] == expected_zhi:
                    self.assertNotIn('S1', [s['id'] for s in it['signals']])

    def test_deterministic_repeated_runs_and_hour_known_false_end_to_end(self):
        # 1) 已知时辰：1990-02-02 12:00（午时，先查出 12:00 算出的真实时柱干支作为反泄露基准）
        chart_known_noon = bazi_pan.pa_pan('男', 1990, 2, 2, hour=12, minute=0, include_liuyue=False, hour_known=True)
        noon_p = chart_known_noon['pillars_list'][3]
        fake_noon_gz = noon_p['pillar']  # 12:00 对应的占位午时干支（戊午）
        fake_noon_table = f"{noon_p['gan']}({noon_p['gan_wx']}) {noon_p['zhi']}({noon_p['zhi_wx']})"
        fake_minggong = next(ep['gan_zhi'] for ep in chart_known_noon['extra_palaces'] if ep['label'] == '命宫')
        fake_shengong = next(ep['gan_zhi'] for ep in chart_known_noon['extra_palaces'] if ep['label'] == '身宫')
        self.assertTrue(chart_known_noon['hour_known'])
        self.assertFalse(chart_known_noon['时辰不确定'])
        self.assertIn(fake_noon_table, bazi_pan.format_result(chart_known_noon))
        self.assertIn(fake_noon_gz, bazi_pan.format_bazi_ai_digest(chart_known_noon))

        # 2) 时辰未知 hour_known=False（传入占位 hour=12, minute=0）
        chart_unknown = bazi_pan.pa_pan('男', 1990, 2, 2, hour=12, minute=0, include_liuyue=False, hour_known=False)
        self.assertIs(chart_unknown['hour_known'], False)
        self.assertIs(chart_unknown['时辰不确定'], True)
        self.assertIs(chart_unknown['meta']['hour_known'], False)
        self.assertTrue(chart_unknown['pillars_list'][3].get('unknown'))
        self.assertEqual(chart_unknown['pillars_list'][3]['pillar'], '未知')

        text_out = bazi_pan.format_result(chart_unknown)
        digest_out = bazi_pan.format_bazi_ai_digest(chart_unknown)
        # 截取 ai_digest 原局静态部分（排除 15-78 岁流年列表自然轮转到 2038戊午 等 60 甲子年份）
        natal_digest = digest_out.split('- 大运与 V5.1 去噪锁年触发链')[0]

        # text / result 与 ai_digest 原局部分绝不可泄露 12:00 占位午时干支、表格行、12:00、午时、时干、时支
        for out_label, out_str in (('format_result', text_out), ('ai_digest_natal', natal_digest)):
            self.assertIn('不确定', out_str, f'{out_label} 须标明不确定')
            self.assertIn('未提供', out_str, f'{out_label} 须标明未提供')
            self.assertNotIn(fake_noon_gz, out_str, f'{out_label} 严禁泄露12:00占位时柱 {fake_noon_gz}')
            self.assertNotIn(fake_noon_table, out_str, f'{out_label} 严禁泄露12:00占位时柱表格 {fake_noon_table}')
            self.assertNotIn('午时', out_str, f'{out_label} 严禁泄露占位午时字样')
            self.assertNotIn('12:00', out_str, f'{out_label} 严禁泄露占位12:00')
            self.assertNotIn('时干', out_str, f'{out_label} 严禁泄露时干引用')
            self.assertNotIn('时支', out_str, f'{out_label} 严禁泄露时支引用')
        self.assertNotIn(f'命宫:{fake_minggong}', text_out)
        self.assertNotIn(f'身宫:{fake_shengong}', text_out)
        self.assertIn('命宫:不确定（时辰未提供）', text_out)
        self.assertIn('身宫:不确定（时辰未提供）', text_out)

        # 3) build_risk_timeline(hour_known=False) 绝不输出 S2，其余 5 项保留并附晚子时护栏
        tl_unknown_1 = BC.build_risk_timeline(chart_unknown, gender='男', hour_known=False)
        tl_unknown_2 = BC.build_risk_timeline(chart_unknown, gender='男', hour_known=False)
        self.assertEqual(tl_unknown_1, tl_unknown_2)
        _assert_phase2d_contract(self, tl_unknown_1)

        seen_ids_unknown = {s['id'] for it in tl_unknown_1 for s in it['signals']}
        self.assertNotIn('S2', seen_ids_unknown)
        self.assertEqual(seen_ids_unknown, {'S1', 'K9', 'liunian_cai_branch', 'M-02', 'B9'})
        for it in tl_unknown_1:
            for s in it['signals']:
                self.assertIn('没填出生时辰：要是晚上23点后出生的，出生日那一柱可能会往后推一天', s['guardrail'])

        # 4) 同出生日 hour_known=True 正常含 S2，行为零退步
        tl_known = BC.build_risk_timeline(chart_known_noon, gender='男', hour_known=True)
        _assert_phase2d_contract(self, tl_known)
        self.assertIn('S2', {s['id'] for it in tl_known for s in it['signals']})


class V56ApiPaipanAndContactsHourKnownTest(unittest.TestCase):
    """验证桌面版 /api/paipan（含 hour_known=False/"false"/"0"）与 /api/contacts 存取 hour_known。"""

    def test_api_paipan_hour_known_false_and_true_offline(self):
        if not hasattr(app_mod, 'build_risk_timeline'):
            self.skipTest('仅桌面版 app.py 在 /api/paipan 顶层透出 risk_timeline')

        client = app_mod.app.test_client()
        clean_env = {
            k: '' for k in ('DASHSCOPE_API_KEY', 'TOKEN_PLAN_API_KEY', 'QWEN_API_KEY', 'OPENAI_API_KEY')
        }
        with mock.patch.dict(os.environ, clean_env, clear=False), \
             mock.patch('urllib.request.urlopen', side_effect=AssertionError('严禁发生外部网络请求')):
            r_true = client.post('/api/paipan', json={
                'gender': '男', 'cal_type': 'solar',
                'year': 1990, 'month': 2, 'day': 2, 'hour': 12, 'minute': 0,
                'hour_known': True,
            })
            self.assertEqual(r_true.status_code, 200)
            b_true = r_true.get_json()
            self.assertIs(b_true['hour_known'], True)
            self.assertIs(b_true['data']['hour_known'], True)
            fake_noon_gz = b_true['data']['pillars_list'][3]['pillar']
            self.assertIn('S2', {s['id'] for it in b_true['risk_timeline'] for s in it['signals']})

            # 测试 bool False 与字符串 'false' / '0'
            for hk_val in (False, 'false', '0'):
                with self.subTest(hour_known=hk_val):
                    r_false = client.post('/api/paipan', json={
                        'gender': '男', 'cal_type': 'solar',
                        'year': 1990, 'month': 2, 'day': 2, 'hour': 12, 'minute': 0,
                        'hour_known': hk_val,
                    })
                    self.assertEqual(r_false.status_code, 200)
                    b_false = r_false.get_json()
                    self.assertIs(b_false['hour_known'], False)
                    self.assertIs(b_false['data']['hour_known'], False)
                    _assert_phase2d_contract(self, b_false['risk_timeline'])
                    self.assertNotIn('S2', {s['id'] for it in b_false['risk_timeline'] for s in it['signals']})
                    for txt_field in ('text', 'result', 'ai_digest'):
                        check_txt = (
                            b_false[txt_field].split('- 大运与 V5.1 去噪锁年触发链')[0]
                            if txt_field == 'ai_digest'
                            else b_false[txt_field]
                        )
                        self.assertNotIn(fake_noon_gz, check_txt)
                        self.assertNotIn('午时', check_txt)
                        self.assertNotIn('12:00', check_txt)
                        self.assertIn('不确定', check_txt)

    def test_contacts_post_get_put_patch_and_legacy_default_hour_known(self):
        if not hasattr(app_mod, '_contacts_dir'):
            self.skipTest('仅桌面版 app.py 包含 /api/contacts 路由')

        tmp_dir = tempfile.mkdtemp(prefix='jingzhuo_hk_contacts_')
        old_data_dir = os.environ.get('JINGZHUO_DATA_DIR')
        old_attr = getattr(app_mod, 'DATA_DIR', '')
        os.environ['JINGZHUO_DATA_DIR'] = tmp_dir
        app_mod.DATA_DIR = tmp_dir
        try:
            client = app_mod.app.test_client()

            # 1) 老记录缺少 hour_known 字段时，GET 列表与单条查询默认返回 hour_known=True
            legacy_record = [{
                'id': 'legacy-contact-1',
                'name': '老联系人',
                'gender': 'male',
                'mode': 'solar',
                'year': 1992,
                'month': 5,
                'day': 10,
                'hour': 8,
                'minute': 0,
                'is_leap': False,
                'sect': 2,
                'yun_sect': 1,
                'sizhu_text': '',
                'bazi_summary': '',
                'group': '',
                'note': '',
                'notes': [],
                'created_at': '2026-12-01T00:00:00Z',
                'updated_at': '2026-12-01T00:00:00Z',
            }]
            with open(os.path.join(tmp_dir, 'contacts.json'), 'w', encoding='utf-8') as f:
                json.dump(legacy_record, f, ensure_ascii=False)

            r_list = client.get('/api/contacts')
            self.assertEqual(r_list.status_code, 200)
            self.assertIs(r_list.get_json()['contacts'][0]['hour_known'], True)

            r_single = client.get('/api/contacts/legacy-contact-1')
            self.assertEqual(r_single.status_code, 200)
            self.assertIs(r_single.get_json()['contact']['hour_known'], True)

            # 2) POST 保存 hour_known=False 并通过 GET 回读确认仍为 False
            r_post = client.post('/api/contacts', json={
                'name': '时辰未知测试',
                'gender': 'female',
                'mode': 'solar',
                'year': 1995,
                'month': 8,
                'day': 12,
                'hour': 12,
                'minute': 0,
                'hour_known': False,
            })
            self.assertEqual(r_post.status_code, 200)
            created = r_post.get_json()['contact']
            cid = created['id']
            self.assertIs(created['hour_known'], False)

            r_get = client.get(f'/api/contacts/{cid}')
            self.assertEqual(r_get.status_code, 200)
            self.assertIs(r_get.get_json()['contact']['hour_known'], False)

            # 3) PUT 更新 hour_known=True 再改回 False 并回读校验
            r_put_true = client.put(f'/api/contacts/{cid}', json={'hour_known': True, 'hour': 9, 'minute': 30})
            self.assertEqual(r_put_true.status_code, 200)
            self.assertIs(r_put_true.get_json()['contact']['hour_known'], True)
            self.assertEqual(r_put_true.get_json()['contact']['hour'], 9)

            r_put_false = client.put(f'/api/contacts/{cid}', json={'hour_known': False})
            self.assertEqual(r_put_false.status_code, 200)
            self.assertIs(r_put_false.get_json()['contact']['hour_known'], False)

            r_list2 = client.get('/api/contacts').get_json()['contacts']
            matched = next(c for c in r_list2 if c['id'] == cid)
            self.assertIs(matched['hour_known'], False)
        finally:
            if old_data_dir is None:
                os.environ.pop('JINGZHUO_DATA_DIR', None)
            else:
                os.environ['JINGZHUO_DATA_DIR'] = old_data_dir
            app_mod.DATA_DIR = old_attr
            shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
