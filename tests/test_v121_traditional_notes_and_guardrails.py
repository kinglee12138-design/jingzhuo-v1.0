# -*- coding: utf-8 -*-
"""V1.2.1 双层明牌后端单测：annual_traditional_notes、hour_known=False 隔离、risk_timeline 精简文案与 AI 证据分级约束。"""
import json
import os
import sys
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


REQUIRED_NOTE_KEYS = {
    'year', 'ganzhi', 'age', 'theme', 'summary', 'action_hint', 'details', 'evidence_tag', 'hour_note',
}
FORBIDDEN_TRADITIONAL_WORDS = (
    '%', '几成', '几倍', '概率', '央企', '考公上岸', '铁定', '高发',
    '必成', '必凶', '3.08', '肯定发财', '高发升职', '铁定录用',
    '传统上主', '身心负担偏重', '亦不可单凭', '普通人群', '婚恋候选收窄参考',
)
FORBIDDEN_THEME_JARGON = (
    '比肩', '劫财', '食神', '伤官', '正印', '偏印', '正官', '七杀',
    '正财', '偏财', '印比', '助身', '十神',
)
EXPECTED_EVIDENCE_TAG = '传统视角 · 未经统计验证'
EXPECTED_HOUR_NOTE = '没填出生时辰，跳过需要看时辰的那部分解读'


def _collect_expected_liunian(chart: dict) -> dict:
    expected = {}
    for step in (chart.get('大运') or {}).get('steps') or []:
        for ln in step.get('liu_nian') or []:
            yr = int(ln['year'])
            if yr not in expected:
                expected[yr] = (str(ln['gan_zhi']), int(ln['age']))
    return expected


def _assert_traditional_notes_contract(testcase: unittest.TestCase, notes: list, *, hour_known: bool):
    testcase.assertIsInstance(notes, list)
    testcase.assertTrue(notes)

    raw_json = json.dumps(notes, ensure_ascii=False)
    for bad in FORBIDDEN_TRADITIONAL_WORDS:
        testcase.assertNotIn(bad, raw_json, f'annual_traditional_notes 严禁出现 {bad!r}')

    years = [it['year'] for it in notes]
    testcase.assertEqual(years, sorted(years), 'year 必须严格升序')
    testcase.assertEqual(len(years), len(set(years)), 'year 必须去重')

    for item in notes:
        testcase.assertEqual(set(item.keys()), REQUIRED_NOTE_KEYS)
        testcase.assertIsInstance(item['year'], int)
        testcase.assertIsInstance(item['ganzhi'], str)
        testcase.assertEqual(len(item['ganzhi']), 2)
        testcase.assertIsInstance(item['age'], int)
        testcase.assertIsInstance(item['theme'], str)
        testcase.assertGreaterEqual(len(item['theme']), 2)
        testcase.assertLessEqual(len(item['theme']), 4)
        for jargon in FORBIDDEN_THEME_JARGON:
            testcase.assertNotIn(jargon, item['theme'], f'theme 必须为纯大白话，严禁含十神术语 {jargon!r}: {item["theme"]!r}')
        testcase.assertIsInstance(item['summary'], str)
        testcase.assertTrue(item['summary'].strip())
        testcase.assertIsInstance(item['details'], list)
        testcase.assertTrue(item['details'], 'details 至少应包含流年干支十神客观依据')
        for d in item['details']:
            testcase.assertIsInstance(d, str)
            testcase.assertTrue(d.strip())
        testcase.assertEqual(item['evidence_tag'], EXPECTED_EVIDENCE_TAG)
        if hour_known:
            testcase.assertEqual(item['hour_note'], '')
        else:
            testcase.assertEqual(item['hour_note'], EXPECTED_HOUR_NOTE)


class V121TraditionalAnnualNotesTest(unittest.TestCase):
    """验证 build_traditional_annual_notes 离线纯本地契约、十神映射与 hour_known 隔离。"""

    def test_schema_sorted_unique_and_age_matches_liunian(self):
        cases = [
            ('男', 2004, 9, 14, 0, 30),
            ('男', 1990, 2, 2, 4, 0),
            ('男', 1996, 2, 10, 10, 0),
            ('女', 1996, 1, 20, 9, 30),
        ]
        for gender, y, m, d, hh, mm in cases:
            with self.subTest(gender=gender, y=y, m=m, d=d):
                chart = bazi_pan.pa_pan(gender, y, m, d, hour=hh, minute=mm, include_liuyue=False)
                expected = _collect_expected_liunian(chart)
                notes_1 = BC.build_traditional_annual_notes(chart, gender=gender, hour_known=True)
                notes_2 = BC.build_traditional_annual_notes(chart, gender=gender, hour_known=True)
                self.assertEqual(notes_1, notes_2, '重复运行必须 100% 确定性一致')

                _assert_traditional_notes_contract(self, notes_1, hour_known=True)
                self.assertEqual([it['year'] for it in notes_1], sorted(expected.keys()))
                for it in notes_1:
                    exp_gz, exp_age = expected[it['year']]
                    self.assertEqual(it['ganzhi'], exp_gz)
                    self.assertEqual(it['age'], exp_age)

    def test_different_ten_gods_produce_corresponding_themes_and_strength_guidance(self):
        # 1) 2004-09-14 00:30 男（丙火日主·身弱）：连续 10 年覆盖十天干全部十神
        chart_weak = bazi_pan.pa_pan('男', 2004, 9, 14, hour=0, minute=30, include_liuyue=False)
        notes_weak = BC.build_traditional_annual_notes(chart_weak, gender='男', hour_known=True)
        _assert_traditional_notes_contract(self, notes_weak, hour_known=True)
        by_yr_weak = {it['year']: it for it in notes_weak}

        # 2024 甲辰(偏印) .. 2033 癸丑(正官) 覆盖十干
        themes_10 = {by_yr_weak[y]['theme'] for y in range(2024, 2034)}
        self.assertEqual(len(themes_10), 10, f'连续10年不同十神应映射不同主题，实际: {themes_10}')
        self.assertEqual(by_yr_weak[2024]['theme'], '埋头琢磨')
        self.assertEqual(by_yr_weak[2025]['theme'], '学习攒劲')
        self.assertEqual(by_yr_weak[2026]['theme'], '单干竞争')
        self.assertEqual(by_yr_weak[2027]['theme'], '搭伙互助')
        self.assertEqual(by_yr_weak[2028]['theme'], '产出放松')
        self.assertEqual(by_yr_weak[2029]['theme'], '点子口舌')
        self.assertEqual(by_yr_weak[2030]['theme'], '门路起伏')
        self.assertEqual(by_yr_weak[2031]['theme'], '挣钱算账')
        self.assertEqual(by_yr_weak[2032]['theme'], '顶压闯关')
        self.assertEqual(by_yr_weak[2033]['theme'], '扛事守规')
        self.assertIn('外头帮衬多一点，扛事会轻松些', by_yr_weak[2026]['summary'])
        self.assertIn('读书或工作平台', by_yr_weak[2026]['summary'])
        self.assertIn('具体好坏还得看自己怎么选', by_yr_weak[2026]['summary'])
        # 每条都是往好里看 / 要留心两面各一句，生活建议已去掉，主卡不含十神术语
        for y in range(2024, 2034):
            self.assertIn('往好里看：', by_yr_weak[y]['summary'])
            self.assertIn('要留心：', by_yr_weak[y]['summary'])
            self.assertEqual(by_yr_weak[y]['action_hint'], '')
            for jargon in FORBIDDEN_THEME_JARGON:
                self.assertNotIn(jargon, by_yr_weak[y]['summary'])

        # 2) 1990-02-02 04:00 男（戊戌日柱·身旺）：比劫年给出边界提醒而非身弱帮身文案
        chart_strong = bazi_pan.pa_pan('男', 1990, 2, 2, hour=4, minute=0, include_liuyue=False)
        notes_strong = BC.build_traditional_annual_notes(chart_strong, gender='男', hour_known=True)
        _assert_traditional_notes_contract(self, notes_strong, hour_known=True)
        by_yr_strong = {it['year']: it for it in notes_strong}
        # 2018 戊戌：戊为比肩
        self.assertEqual(by_yr_strong[2018]['theme'], '竞争守界')
        self.assertIn('分寸和边界', by_yr_strong[2018]['summary'])
        self.assertNotIn('外头帮衬多一点', by_yr_strong[2018]['summary'])

    def test_hour_known_false_skips_strength_and_hour_branch_relations(self):
        # 2004-09-14 00:30 男：四柱 甲申/癸酉/丙申/戊子；2026 丙午 冲时支子（子午相冲），2025 乙巳 合年/日支申（巳申合）
        chart_known = bazi_pan.pa_pan('男', 2004, 9, 14, hour=0, minute=30, include_liuyue=False, hour_known=True)
        notes_known = BC.build_traditional_annual_notes(chart_known, gender='男', hour_known=True)
        n2026_known = next(it for it in notes_known if it['year'] == 2026)
        self.assertTrue(any('时支子' in d and '子午相冲' in d for d in n2026_known['details']))
        self.assertTrue(any('原局旺衰参考' in d for d in n2026_known['details']))
        # 括号里已写明冲/合，句尾不再重复“相冲/相合”
        for it in notes_known:
            for d in it['details']:
                self.assertNotIn('相冲）相冲', d)
                self.assertNotIn('合）相合', d)

        # 两种未知时辰入口：1) pa_pan(hour_known=False)  2) 完整四柱显式传 hour_known=False
        chart_unknown = bazi_pan.pa_pan('男', 2004, 9, 14, hour=12, minute=0, include_liuyue=False, hour_known=False)
        for label, notes_unk in (
            ('pa_pan_hour_unknown', BC.build_traditional_annual_notes(chart_unknown, gender='男', hour_known=False)),
            ('pa_pan_hour_unknown_default_arg', BC.build_traditional_annual_notes(chart_unknown, gender='男')),
            ('explicit_false_on_full_chart', BC.build_traditional_annual_notes(chart_known, gender='男', hour_known=False)),
        ):
            with self.subTest(case=label):
                _assert_traditional_notes_contract(self, notes_unk, hour_known=False)
                # 仅检查主题/正文/依据（hour_note 本身明确写「已跳过依赖时柱的强弱与时支冲合解读」）
                content_joined = json.dumps(
                    [
                        {'theme': it['theme'], 'summary': it['summary'], 'details': it['details']}
                        for it in notes_unk
                    ],
                    ensure_ascii=False,
                )
                for forbidden in ('原局旺衰', '身弱', '身旺', '身强', '极弱', '时支', '子午相冲'):
                    self.assertNotIn(forbidden, content_joined, f'{label} 在 hour_known=False 时严禁泄露 {forbidden!r}')
                # 已知年月日支客观冲合仍正常保留（2025 乙巳 与年支申/日支申六合）
                n2025_unk = next(it for it in notes_unk if it['year'] == 2025)
                self.assertTrue(any('年支申' in d and '巳申合' in d for d in n2025_unk['details']))
                self.assertTrue(any('日支申' in d and '巳申合' in d for d in n2025_unk['details']))

    def test_bazi_pan_hour_known_false_clean_labels_no_duplication(self):
        cases = [
            ('solar', dict(year=2004, month=9, day=14, is_lunar=False)),
            ('lunar', dict(year=2004, month=8, day=1, is_lunar=True, lunar_month=8, lunar_day=1)),
        ]
        for label, kw in cases:
            with self.subTest(cal=label):
                chart = bazi_pan.pa_pan('男', hour=12, minute=0, hour_known=False, include_liuyue=False, **kw)
                text = bazi_pan.format_result(chart)
                digest = bazi_pan.format_bazi_ai_digest(chart)
                for field_name, val in (
                    ('公历', chart['公历']),
                    ('农历', chart['农历']),
                    ('meta.solar_str', chart['meta']['solar_str']),
                    ('meta.lunar_str', chart['meta']['lunar_str']),
                    ('meta.lunar_full', chart['meta']['lunar_full']),
                    ('format_result', text),
                    ('ai_digest', digest),
                ):
                    self.assertIn('时辰未提供', val, f'{field_name} 应含单一表述「时辰未提供」')
                    self.assertNotIn('时辰未提供） 时辰不确定', val, f'{field_name} 严禁重复表述')
                    self.assertNotIn('时辰未提供 时辰不确定', val, f'{field_name} 严禁重复表述')
                    self.assertNotIn('时辰不确定', val, f'{field_name} 文本中不应出现重复的「时辰不确定」')

    def test_risk_timeline_streamlined_copy_and_b9_guardrail_no_confusion(self):
        # 1) 2004-09-14 00:30 男（身弱）：2027 丁未 仅触发 B9，无 S2/K9，B9 guardrail 不得提 S2/K9 制造混乱
        chart_weak = bazi_pan.pa_pan('男', 2004, 9, 14, hour=0, minute=30, include_liuyue=False)
        tl_weak = BC.build_risk_timeline(chart_weak, gender='男', hour_known=True)
        sigs_2027 = {s['id']: s for s in next(x for x in tl_weak if x['year'] == 2027)['signals']}
        self.assertEqual(list(sigs_2027.keys()), ['B9'])
        self.assertEqual(sigs_2027['B9']['overlap_ids'], [])
        self.assertNotIn('S2', sigs_2027['B9']['guardrail'])
        self.assertNotIn('K9', sigs_2027['B9']['guardrail'])

        # 2) 1990-02-02 04:00 男（身强）：2019 己亥 B9+S2 重叠、2039 己未 B9+S2+K9 重叠时正常注明重叠合并
        chart_strong = bazi_pan.pa_pan('男', 1990, 2, 2, hour=4, minute=0, include_liuyue=False)
        tl_strong = BC.build_risk_timeline(chart_strong, gender='男', hour_known=True)
        b9_2019 = next(s for s in next(x for x in tl_strong if x['year'] == 2019)['signals'] if s['id'] == 'B9')
        self.assertIn('S2', b9_2019['guardrail'])
        b9_2039 = next(s for s in next(x for x in tl_strong if x['year'] == 2039)['signals'] if s['id'] == 'B9')
        self.assertIn('S2/K9', b9_2039['guardrail'])

        # 3) 所有规则 basis 不再重复冗余的「界面仅在成年/适龄窗口展示」，且严格零 % / 几成 / 概率为 / 3.08
        for tl in (tl_weak, tl_strong):
            raw = json.dumps(tl, ensure_ascii=False)
            for bad in ('%', '几成', '概率为', '3.08'):
                self.assertNotIn(bad, raw)
            for it in tl:
                for sig in it['signals']:
                    self.assertNotIn('界面仅在成年/适龄窗口展示', sig['basis'])


class V121DesktopApiAndPromptAlignmentTest(unittest.TestCase):
    """验证桌面版 /、/api/paipan 离线零 Key 正常返回及 AI 提示词证据分级硬约束。"""

    def test_offline_index_and_paipan_include_annual_traditional_notes(self):
        if not hasattr(app_mod, 'build_traditional_annual_notes'):
            self.skipTest('仅桌面版 app.py 在 /api/paipan 顶层返回 annual_traditional_notes')

        client = app_mod.app.test_client()
        clean_env = {
            k: '' for k in ('DASHSCOPE_API_KEY', 'TOKEN_PLAN_API_KEY', 'QWEN_API_KEY', 'OPENAI_API_KEY')
        }
        with mock.patch.dict(os.environ, clean_env, clear=False), \
             mock.patch('urllib.request.urlopen', side_effect=AssertionError('严禁发生外部网络请求')):
            resp_idx = client.get('/')
            self.assertEqual(resp_idx.status_code, 200)

            for hk in (True, False):
                with self.subTest(hour_known=hk):
                    resp = client.post('/api/paipan', json={
                        'gender': '男', 'cal_type': 'solar',
                        'year': 2004, 'month': 9, 'day': 14,
                        'hour': 0 if hk else 12, 'minute': 30 if hk else 0,
                        'hour_known': hk,
                    })
                    self.assertEqual(resp.status_code, 200)
                    body = resp.get_json()
                    self.assertIn('risk_timeline', body)
                    self.assertIn('annual_traditional_notes', body)
                    _assert_traditional_notes_contract(self, body['annual_traditional_notes'], hour_known=hk)
                    self.assertEqual(
                        [x['year'] for x in body['annual_traditional_notes']],
                        [x['year'] for x in body['risk_timeline']],
                    )
                    if not hk:
                        self.assertNotIn('时辰不确定', body['data']['公历'])
                        self.assertNotIn('时辰不确定', body['data']['农历'])
                        self.assertNotIn('时辰不确定', body['data']['meta']['lunar_full'])

    def test_ai_prompt_contains_evidence_tier_hard_constraint_in_both_modes(self):
        if not hasattr(app_mod, 'EVIDENCE_TIER_HARD_CONSTRAINT_BLOCK'):
            self.skipTest('仅桌面版 app.py 注入时间轴与 AI 证据分级硬约束')

        client = app_mod.app.test_client()
        chart = bazi_pan.pa_pan('男', 2004, 9, 14, hour=0, minute=30, include_liuyue=False)
        for pmode in ('full', 'compact'):
            with self.subTest(prompt_mode=pmode):
                resp = client.post('/api/ai-prompt-preview', json={
                    'scope': 'both',
                    'prompt_mode': pmode,
                    'bazi_chart': chart,
                    'bazi_text': bazi_pan.format_result(chart),
                    'ziwei_context': '紫微天地人三盘摘要测试',
                    'messages': [{'role': 'user', 'content': '帮我看看 2026 年事业与财运趋势'}],
                })
                self.assertEqual(resp.status_code, 200)
                bundle = resp.get_json()
                sp = bundle['system_prompt']
                for token in (
                    'S1', 'S2', 'K9', 'B9', 'liunian_cai_branch', 'M-02', 'M-05',
                    '传统视角 / 未复现参考',
                    '0.92 / 1.06 / 0.81',
                    '大官飞权/禄',
                    '流命向心财田',
                    '高发升职',
                    '铁定录用',
                    '肯定发财',
                ):
                    self.assertIn(token, sp, f'{pmode} 模式 system_prompt 缺少证据分级约束要素 {token!r}')
                # 紫微规则未被删除
                self.assertIn('紫微天地人三盘', sp)
                # compact 模式零禁用词
                if pmode == 'compact':
                    self.assertEqual(bundle['metrics']['banned_word_total'], 0, f'compact 禁用词命中: {bundle["metrics"]["banned_word_hits"]}')


if __name__ == '__main__':
    unittest.main()
