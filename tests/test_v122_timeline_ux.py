# -*- coding: utf-8 -*-
"""V1.2.2 时间轴体验升级后端单测：cross_corpus_note、annual_traditional_notes 升级、annual_dayun_bands 与 static_myth_busters。"""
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


EXPECTED_CROSS_CORPUS_NOTES = {
    'S2': '两千多份老数据和吕氏库里都偏高，但之前看过吕氏资料，不算全新考试；把存疑的人去掉后就没那么稳了，当个参考就行。',
    'K9': '两千多份老数据和吕氏库里都偏高，但之前看过吕氏资料，不算全新考试；把存疑的人去掉后剩的样本偏少，当个参考就行。',
    'S1': '两千多份老数据里偏高，换到吕氏新库方向也偏高但没那么稳，平时多留个心就行。',
    'B9': '两千多份老数据里略偏高，换到吕氏新库波动比较大、不算稳，随便参考一下就行。',
    'M-02': '两千多份老数据里偏高，换到吕氏新库没再测出来，当个温和参考就行。',
    'liunian_cai_branch': '两千多份老数据里偏高，换到吕氏新库没再测出来，当个温和参考就行。',
}

FORBIDDEN_GLOBAL_TERMS = (
    '%', 'q=', 'O/E', '几成', '几倍', '概率为', '3.08',
    '央企', '高发', '绝对安全', '铁定', '必成', '必凶', '肯定发财', '大赛', '比赛分',
    '普通人群', '婚恋候选收窄参考', '身心负担偏重', '亦不可单凭', '传统上主', '实测显示', '并非逻辑冲突',
)

FORBIDDEN_PLAIN_JARGON = (
    '比肩', '劫财', '食神', '伤官', '正印', '偏印', '正官', '七杀',
    '正财', '偏财', '印比', '助身', '十神', '日主', '日支', '流年',
    '大运', '原局', '身弱', '身旺', '身强', '极弱', '旺衰', '时支',
)

FORBIDDEN_DAYUN_THEME_JARGON = (
    '比肩', '劫财', '食神', '伤官', '正印', '偏印', '正官', '七杀',
    '正财', '偏财', '印比', '助身', '十神',
)

REQUIRED_BAND_KEYS = {
    'year', 'age', 'dayun_ganzhi', 'dayun_start_year', 'dayun_end_year',
    'is_dayun_switch', 'theme', 'summary', 'hour_note',
}

REQUIRED_MYTH_KEYS = {
    'id', 'label', 'myth', 'truth', 'scope_note', 'dynamic_distinction', 'source_ref',
}

EXPECTED_SCOPE_NOTE = '这里只查了这一句老话本身准不准，不代替看整个盘，也不是打包票说不会遇事。'
EXPECTED_DAYUN_HOUR_NOTE = '时辰没填，换大运的年份只是按节气大概估的，实际可能差几个月。'
EXPECTED_SANXING_DISTINCTION = '这里查的是出生盘里本来就带三刑；如果是走到某一年正好冲到、刑到或害到，看上面的年度统计提示。'


def _make_synth_chart(pillars_gz, *, gender='男', hour_known=True):
    """按 4 柱干支快速构造最小合法命盘，便于精准测试静态规则边界。"""
    names = ('年柱', '月柱', '日柱', '时柱')
    day_gan = pillars_gz[2][0]
    day_zhi = pillars_gz[2][1]
    pillars_list = []
    for idx, gz in enumerate(pillars_gz):
        if idx == 3 and not hour_known:
            pillars_list.append({
                'name': names[idx],
                'gan': '未知',
                'zhi': '未知',
                'pillar': '未知',
                'unknown': True,
            })
            continue
        g, z = gz[0], gz[1]
        pillars_list.append({
            'name': names[idx],
            'gan': g,
            'zhi': z,
            'pillar': g + z,
            'shi_shen_gan': '日主' if idx == 2 else BC.get_shi_shen(day_gan, g),
            'cang_gan_list': [
                {'gan': hg, 'shi_shen': BC.get_shi_shen(day_gan, hg)}
                for hg in BC.ZHI_HIDE_GANS[z]
            ],
        })
    return {
        '性别': gender,
        'hour_known': hour_known,
        '日主': {'天干': day_gan, '地支': day_zhi},
        'pillars_list': pillars_list,
        '大运': {'steps': []},
        'bazi_analysis': {'hour_known': hour_known},
        'meta': {'gender': gender, 'hour_known': hour_known},
    }


class V122CrossCorpusNoteTest(unittest.TestCase):
    """验证 risk_timeline 6 条后端规则均带诚实 cross_corpus_note 且零禁用词、零逻辑漂移。"""

    def test_all_six_rules_have_exact_cross_corpus_note_and_clean_wording(self):
        self.assertEqual(set(BC.RISK_TIMELINE_WHITELIST_SPECS.keys()), set(EXPECTED_CROSS_CORPUS_NOTES.keys()))
        for rule_id, expected_note in EXPECTED_CROSS_CORPUS_NOTES.items():
            note = BC.RISK_TIMELINE_WHITELIST_SPECS[rule_id]['cross_corpus_note']
            self.assertEqual(note, expected_note)
            for bad in FORBIDDEN_GLOBAL_TERMS:
                self.assertNotIn(bad, note, f'{rule_id}.cross_corpus_note 严禁含 {bad!r}')

        # 用两张真实命盘覆盖全部 6 条规则实际产出
        chart_strong = bazi_pan.pa_pan('男', 1990, 2, 2, hour=4, minute=0, include_liuyue=False)
        chart_weak = bazi_pan.pa_pan('男', 2004, 9, 14, hour=0, minute=30, include_liuyue=False)
        seen_ids = set()
        for chart in (chart_strong, chart_weak):
            tl = BC.build_risk_timeline(chart, gender='男', hour_known=True)
            for yr_item in tl:
                for sig in yr_item['signals']:
                    sid = sig['id']
                    seen_ids.add(sid)
                    self.assertEqual(sig['cross_corpus_note'], EXPECTED_CROSS_CORPUS_NOTES[sid])
        self.assertEqual(seen_ids, set(EXPECTED_CROSS_CORPUS_NOTES.keys()))


class V122TraditionalAnnualNotesUpgradeTest(unittest.TestCase):
    """验证 annual_traditional_notes 歧义句修复与纯大白话 action_hint。"""

    def test_weak_chart_helps_self_copy_removes_ambiguity_in_both_branches(self):
        chart_weak = bazi_pan.pa_pan('男', 2004, 9, 14, hour=0, minute=30, include_liuyue=False)
        notes = BC.build_traditional_annual_notes(chart_weak, gender='男', hour_known=True)
        by_yr = {it['year']: it for it in notes}

        # 2026 丙午（乙亥大运：印运 + 丙火比肩帮身 -> if 分支）
        self.assertIn('外头帮衬多一点，扛事会轻松些', by_yr[2026]['summary'])
        self.assertNotIn('传统上视为自身底气和承压能力更足的一年', by_yr[2026]['summary'])

        # 2036 丙辰（丙子大运：非印运 + 丙火比肩帮身 -> else 分支）
        self.assertIn('外头帮衬多一点，扛事会轻松些', by_yr[2036]['summary'])
        self.assertNotIn('传统上视为自身底气和承压能力更足的一年', by_yr[2036]['summary'])

        # 全局绝不出现旧歧义句
        all_summaries = '\n'.join(it['summary'] for it in notes)
        self.assertNotIn('传统上视为自身底气和承压能力更足的一年', all_summaries)

    def test_action_hint_plain_language_zero_jargon_and_hour_unknown_isolation(self):
        cases = [
            ('男', 2004, 9, 14, 0, 30, True),
            ('男', 2004, 9, 14, 12, 0, False),
            ('男', 1990, 2, 2, 4, 0, True),
            ('女', 1996, 1, 20, 9, 30, True),
        ]
        for gender, y, m, d, hh, mm, hk in cases:
            with self.subTest(gender=gender, y=y, m=m, d=d, hk=hk):
                chart = bazi_pan.pa_pan(gender, y, m, d, hour=hh, minute=mm, include_liuyue=False, hour_known=hk)
                notes = BC.build_traditional_annual_notes(chart, gender=gender, hour_known=hk)
                self.assertTrue(notes)
                for it in notes:
                    hint = it['action_hint']
                    self.assertIsInstance(hint, str)
                    self.assertEqual(hint.strip(), '', '生活建议已去掉，字段保留为空')
                    for bad in FORBIDDEN_GLOBAL_TERMS + ('一定', '必定', '保证', '概率'):
                        self.assertNotIn(bad, hint, f'action_hint 严禁含 {bad!r}: {hint!r}')
                    for jargon in FORBIDDEN_PLAIN_JARGON:
                        self.assertNotIn(jargon, hint, f'action_hint 严禁含命理术语 {jargon!r}: {hint!r}')

        # hour_known=False 时不依赖时柱/旺衰：真时辰显式传 False 与 pa_pan(hour_known=False) 必须完全一致
        chart_known = bazi_pan.pa_pan('男', 2004, 9, 14, hour=0, minute=30, include_liuyue=False, hour_known=True)
        chart_unk = bazi_pan.pa_pan('男', 2004, 9, 14, hour=12, minute=0, include_liuyue=False, hour_known=False)
        n_unk_1 = BC.build_traditional_annual_notes(chart_unk, gender='男', hour_known=False)
        n_unk_2 = BC.build_traditional_annual_notes(chart_known, gender='男', hour_known=False)
        self.assertEqual(
            [(x['year'], x['action_hint']) for x in n_unk_1],
            [(x['year'], x['action_hint']) for x in n_unk_2],
        )


class V122AnnualDayunBandsTest(unittest.TestCase):
    """验证 build_annual_dayun_bands 契约、逐年对齐、切换标识与未知时辰处理。"""

    def test_dayun_bands_alignment_switch_theme_and_determinism(self):
        chart = bazi_pan.pa_pan('男', 2004, 9, 14, hour=0, minute=30, include_liuyue=False, hour_known=True)
        tl = BC.build_risk_timeline(chart, gender='男', hour_known=True)
        years = [x['year'] for x in tl]

        bands_1 = BC.build_annual_dayun_bands(chart, '男', years, hour_known=True)
        bands_2 = BC.build_annual_dayun_bands(chart, '男', years, hour_known=True)
        self.assertEqual(bands_1, bands_2, '重复调用必须 100% 确定性一致')
        self.assertEqual([b['year'] for b in bands_1], years)
        self.assertEqual([b['age'] for b in bands_1], [x['age'] for x in tl])

        raw_json = json.dumps(bands_1, ensure_ascii=False)
        for bad in FORBIDDEN_GLOBAL_TERMS + ('一定', '必定', '保证', '概率', '这一十年节奏'):
            self.assertNotIn(bad, raw_json, f'annual_dayun_bands 严禁含 {bad!r}')

        by_yr = {b['year']: b for b in bands_1}
        for b in bands_1:
            self.assertEqual(set(b.keys()), REQUIRED_BAND_KEYS)
            self.assertIsInstance(b['year'], int)
            self.assertIsInstance(b['age'], int)
            self.assertIsInstance(b['dayun_ganzhi'], str)
            self.assertIsInstance(b['is_dayun_switch'], bool)
            self.assertIsInstance(b['theme'], str)
            self.assertGreaterEqual(len(b['theme']), 2)
            self.assertLessEqual(len(b['theme']), 6)
            for jargon in FORBIDDEN_DAYUN_THEME_JARGON:
                self.assertNotIn(jargon, b['theme'], f'大运 theme 严禁含十神术语 {jargon!r}: {b["theme"]!r}')
            self.assertIsInstance(b['summary'], str)
            self.assertTrue(b['summary'].strip())
            if b['dayun_ganzhi']:
                self.assertIn('这十年大概围绕', b['summary'])
                self.assertIn('往好里看：', b['summary'])
                self.assertIn('要留心：', b['summary'])
            self.assertEqual(b['hour_note'], '')

        # 起运前童限（2004..2011）
        self.assertEqual(by_yr[2004]['dayun_ganzhi'], '')
        self.assertFalse(by_yr[2004]['is_dayun_switch'])
        self.assertEqual(by_yr[2011]['dayun_ganzhi'], '')
        self.assertFalse(by_yr[2011]['is_dayun_switch'])

        # 正式大运切换年：2012 甲戌、2022 乙亥、2032 丙子...
        self.assertEqual(by_yr[2012]['dayun_ganzhi'], '甲戌')
        self.assertEqual(by_yr[2012]['dayun_start_year'], 2012)
        self.assertEqual(by_yr[2012]['dayun_end_year'], 2021)
        self.assertTrue(by_yr[2012]['is_dayun_switch'])
        self.assertIn('翻篇', by_yr[2012]['summary'])
        self.assertIn('好坏都不提前下定论', by_yr[2012]['summary'])

        self.assertFalse(by_yr[2013]['is_dayun_switch'])
        self.assertEqual(by_yr[2022]['dayun_ganzhi'], '乙亥')
        self.assertTrue(by_yr[2022]['is_dayun_switch'])
        self.assertFalse(by_yr[2026]['is_dayun_switch'])
        self.assertEqual(by_yr[2032]['dayun_ganzhi'], '丙子')
        self.assertTrue(by_yr[2032]['is_dayun_switch'])

        # 子集 timeline_years 精准对齐
        sub_years = [2021, 2022, 2026]
        sub_bands = BC.build_annual_dayun_bands(chart, '男', sub_years, hour_known=True)
        self.assertEqual([b['year'] for b in sub_bands], sub_years)
        self.assertEqual([b['is_dayun_switch'] for b in sub_bands], [False, True, False])

    def test_dayun_bands_hour_known_false_note_and_no_hour_leak(self):
        chart_unk = bazi_pan.pa_pan('男', 2004, 9, 14, hour=12, minute=0, include_liuyue=False, hour_known=False)
        years = [x['year'] for x in BC.build_risk_timeline(chart_unk, gender='男', hour_known=False)]
        bands = BC.build_annual_dayun_bands(chart_unk, '男', years, hour_known=False)
        self.assertEqual(len(bands), len(years))
        for b in bands:
            self.assertEqual(b['hour_note'], EXPECTED_DAYUN_HOUR_NOTE)
            self.assertNotIn('12:00', json.dumps(b, ensure_ascii=False))
            self.assertNotIn('时柱', b['summary'])
            self.assertNotIn('身弱', b['summary'])
            self.assertNotIn('身旺', b['summary'])


FORBIDDEN_MYTH_INTERNAL_AND_UNVERIFIED = (
    'A5', 'A6', 'A7', 'B-07', 'B-09',
    '2.7 万', '2.7万', '5,546', '3,146',
    '跨库统计实测显示', '大样本统计对照显示', '普通人群', '绝不会',
)
ALLOWED_MYTH_IDS = {'static_sanxing', 'static_jie_chuan_spouse', 'static_no_wealth_tomb'}


class V122StaticMythBustersTest(unittest.TestCase):
    """验证 build_static_myth_busters 仅保留 3 张亲测原局静态辟谣卡、零内部编号/夸大表述、外部研究诚实注明未复核与 hour_known=False 隔离。"""

    def _assert_busters_contract(self, busters):
        self.assertIsInstance(busters, list)
        raw = json.dumps(busters, ensure_ascii=False)
        for bad in FORBIDDEN_GLOBAL_TERMS + FORBIDDEN_MYTH_INTERNAL_AND_UNVERIFIED + ('一定', '必然', '必定', '保证', '概率', '注定', '稳赚', '必离', '必富'):
            self.assertNotIn(bad, raw, f'static_myth_busters 严禁含 {bad!r}')
        for item in busters:
            self.assertEqual(set(item.keys()), REQUIRED_MYTH_KEYS)
            self.assertIn(item['id'], ALLOWED_MYTH_IDS)
            self.assertNotEqual(item['id'], 'static_no_wealth')
            for k in REQUIRED_MYTH_KEYS:
                self.assertIsInstance(item[k], str)
                self.assertTrue(item[k].strip(), f'{item["id"]}.{k} 不能为空')
            self.assertEqual(item['scope_note'], EXPECTED_SCOPE_NOTE)
            self.assertIn('咱们拿自己两千多份样本查过', item['truth'])
            self.assertIn('另外也有外部公开研究', item['truth'])
            self.assertIn('精琢自己两千多份样本查验结果', item['source_ref'])
            self.assertIn('对方原始数据暂未复核', item['source_ref'])
            if item['id'] != 'static_sanxing':
                self.assertNotIn('上万人', item['truth'], '仅三刑外部样本达上万人，其余两张严禁虚标上万人')

    def test_static_sanxing_all_six_pairs_excludes_self_xing_and_zimaoxing(self):
        # 全部 6 组异支三刑对均应命中
        for b1, b2 in (('寅', '巳'), ('巳', '申'), ('寅', '申'), ('丑', '戌'), ('戌', '未'), ('丑', '未')):
            with self.subTest(pair=(b1, b2)):
                c = _make_synth_chart([f'甲{b1}', f'乙{b2}', '甲子', '戊午'], hour_known=True)
                res = BC.build_static_myth_busters(c, '男', hour_known=True)
                self._assert_busters_contract(res)
                by_id = {x['id']: x for x in res}
                self.assertIn('static_sanxing', by_id)
                self.assertEqual(by_id['static_sanxing']['dynamic_distinction'], EXPECTED_SANXING_DISTINCTION)

        # 排除自刑（辰辰/午午/酉酉/亥亥）与子卯相刑
        for z1, z2 in (('辰', '辰'), ('午', '午'), ('酉', '酉'), ('亥', '亥'), ('子', '卯')):
            with self.subTest(non_hit=(z1, z2)):
                c = _make_synth_chart([f'甲{z1}', f'乙{z2}', '甲子', '戊午'], hour_known=True)
                res = BC.build_static_myth_busters(c, '男', hour_known=True)
                self.assertNotIn('static_sanxing', [x['id'] for x in res])

        # hour_known=False 时：仅查年月日三柱（单调成立安全）
        c_hour_only = _make_synth_chart(['甲寅', '乙子', '甲午', '丙巳'], hour_known=True)
        self.assertIn('static_sanxing', [x['id'] for x in BC.build_static_myth_busters(c_hour_only, '男', hour_known=True)])
        self.assertNotIn('static_sanxing', [x['id'] for x in BC.build_static_myth_busters(c_hour_only, '男', hour_known=False)])

        c_ymd = _make_synth_chart(['甲寅', '乙巳', '甲午', '丙子'], hour_known=False)
        self.assertIn('static_sanxing', [x['id'] for x in BC.build_static_myth_busters(c_ymd, '男', hour_known=False)])

    def test_static_jie_chuan_spouse_and_hour_unknown_safety(self):
        # 甲木日主、日支巳：年支寅（本气甲=比肩，寅巳六害）-> 命中
        c_hit_year = _make_synth_chart(['甲寅', '丙子', '甲巳', '戊辰'], hour_known=True)
        res = BC.build_static_myth_busters(c_hit_year, '男', hour_known=True)
        self._assert_busters_contract(res)
        by_id = {x['id']: x for x in res}
        self.assertIn('static_jie_chuan_spouse', by_id)
        # 未知时辰时年支仍安全命中
        self.assertIn('static_jie_chuan_spouse', [x['id'] for x in BC.build_static_myth_busters(c_hit_year, '男', hour_known=False)])

        # 仅时支比劫穿日支（丙火日主、日支丑、时支午本气丁=劫财、丑午六害）：hour_known=True 命中，False 不命中
        c_hit_hour = _make_synth_chart(['甲申', '癸酉', '丙丑', '甲午'], hour_known=True)
        self.assertIn('static_jie_chuan_spouse', [x['id'] for x in BC.build_static_myth_busters(c_hit_hour, '男', hour_known=True)])
        self.assertNotIn('static_jie_chuan_spouse', [x['id'] for x in BC.build_static_myth_busters(c_hit_hour, '男', hour_known=False)])

        # 六害但本气非比劫（丙火日主、日支申、年支亥本气壬=七杀，申亥害但不属于比劫）-> 不命中
        c_non_bijie = _make_synth_chart(['甲亥', '癸酉', '丙申', '戊丑'], hour_known=True)
        self.assertNotIn('static_jie_chuan_spouse', [x['id'] for x in BC.build_static_myth_busters(c_non_bijie, '男', hour_known=True)])

    def test_static_no_wealth_removed_never_emitted(self):
        # 即使原局天干+四支本气完全无财星，也不得再输出已删除的 static_no_wealth 卡
        c_no_cai = _make_synth_chart(['甲寅', '乙卯', '甲子', '壬亥'], hour_known=True)
        res = BC.build_static_myth_busters(c_no_cai, '男', hour_known=True)
        self._assert_busters_contract(res)
        self.assertEqual(res, [])

    def test_static_no_wealth_tomb_mapping_jia_yi_skip_and_hour_unknown_suppression(self):
        # 戊己无辰、壬癸无戌、丙丁无丑、庚辛无未 -> 命中；有对应墓支 -> 不命中
        tomb_cases = [
            ('戊', '辰'), ('己', '辰'),
            ('壬', '戌'), ('癸', '戌'),
            ('丙', '丑'), ('丁', '丑'),
            ('庚', '未'), ('辛', '未'),
        ]
        for dg, tomb in tomb_cases:
            with self.subTest(day_gan=dg, tomb=tomb):
                # 无四库（四支全是子卯午酉）
                c_miss = _make_synth_chart(['甲子', '乙卯', f'{dg}午', '癸酉'], hour_known=True)
                res_miss = BC.build_static_myth_busters(c_miss, '男', hour_known=True)
                self._assert_busters_contract(res_miss)
                by_id = {x['id']: x for x in res_miss}
                self.assertIn('static_no_wealth_tomb', by_id)

                # hour_known=False 严禁输出 static_no_wealth_tomb
                res_unk = BC.build_static_myth_busters(c_miss, '男', hour_known=False)
                self.assertNotIn('static_no_wealth_tomb', [x['id'] for x in res_unk])

                # 四支含对应财库 -> 不命中
                c_has = _make_synth_chart([f'甲{tomb}', '乙卯', f'{dg}午', '癸酉'], hour_known=True)
                self.assertNotIn('static_no_wealth_tomb', [x['id'] for x in BC.build_static_myth_busters(c_has, '男', hour_known=True)])

        # 甲乙严格跳过不误报（即使四支全无辰戌丑未）
        for dg in ('甲', '乙'):
            c_wood = _make_synth_chart(['戊子', '乙卯', f'{dg}午', '癸酉'], hour_known=True)
            self.assertNotIn('static_no_wealth_tomb', [x['id'] for x in BC.build_static_myth_busters(c_wood, '男', hour_known=True)])

    def test_clean_chart_with_no_hits_returns_empty_list(self):
        # 丙火日主、有财(酉)、有财库(丑)、无三刑、无比劫穿日支
        c_clean = _make_synth_chart(['甲子', '癸酉', '丙子', '己丑'], hour_known=True)
        self.assertEqual(BC.build_static_myth_busters(c_clean, '男', hour_known=True), [])


class V122DesktopPaipanApiTest(unittest.TestCase):
    """验证桌面版 /api/paipan 离线零 Key 正确暴露全部 v1.2.2 增量字段。"""

    def test_paipan_exposes_v122_fields_offline_for_hour_known_true_and_false(self):
        if not hasattr(app_mod, 'build_annual_dayun_bands'):
            self.skipTest('仅桌面版 app.py 在 /api/paipan 暴露 v1.2.2 增量字段')

        client = app_mod.app.test_client()
        clean_env = {
            k: '' for k in ('DASHSCOPE_API_KEY', 'TOKEN_PLAN_API_KEY', 'QWEN_API_KEY', 'OPENAI_API_KEY')
        }
        with mock.patch.dict(os.environ, clean_env, clear=False), \
             mock.patch('urllib.request.urlopen', side_effect=AssertionError('严禁发生外部网络请求')):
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

                    # 原有顶层字段全部保留
                    for key in ('data', 'text', 'result', 'ai_digest', 'hour_known', 'risk_timeline', 'annual_traditional_notes'):
                        self.assertIn(key, body)
                    # 新增顶层字段
                    self.assertIn('annual_dayun_bands', body)
                    self.assertIn('static_myth_busters', body)

                    tl_years = [x['year'] for x in body['risk_timeline']]
                    self.assertEqual([x['year'] for x in body['annual_dayun_bands']], tl_years)
                    self.assertEqual([x['year'] for x in body['annual_traditional_notes']], tl_years)

                    # 2004-09-14 00:30 男（甲申 癸酉 丙申 戊子）：丙火无丑库
                    buster_ids = [x['id'] for x in body['static_myth_busters']]
                    if hk:
                        self.assertEqual(buster_ids, ['static_no_wealth_tomb'])
                        self.assertTrue(all(b['hour_note'] == '' for b in body['annual_dayun_bands']))
                    else:
                        self.assertEqual(buster_ids, [])
                        self.assertTrue(all(b['hour_note'] == EXPECTED_DAYUN_HOUR_NOTE for b in body['annual_dayun_bands']))
                        # S2 仍严禁出现
                        all_sig_ids = {s['id'] for yr in body['risk_timeline'] for s in yr['signals']}
                        self.assertNotIn('S2', all_sig_ids)

                    # 每条 risk_timeline signal 都有 cross_corpus_note，每条 note 都有 action_hint
                    for yr in body['risk_timeline']:
                        for sig in yr['signals']:
                            self.assertEqual(sig['cross_corpus_note'], EXPECTED_CROSS_CORPUS_NOTES[sig['id']])
                    for note in body['annual_traditional_notes']:
                        self.assertEqual(note['action_hint'], '')


if __name__ == '__main__':
    unittest.main()
