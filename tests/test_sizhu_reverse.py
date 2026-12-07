# -*- coding: utf-8 -*-
"""四柱反推公历 / 双盘功能完整单元测试（后端解析校验、边界日期、子时流派、Flask API、100例实盘回算）。"""
import json
import os
import unittest

import helpers as H  # noqa: F401 - ensures project root is on sys.path
import app as app_mod
import bazi_pan
import sizhu_reverse as sr

PILLAR_KEYS = ('年柱', '月柱', '日柱', '时柱')
TIEKOULU_PATH = os.environ.get('JINGZHUO_TIEKOULU_CASES', '')


class SizhuReverseTest(unittest.TestCase):
    def setUp(self):
        self.client = app_mod.app.test_client()

    def _assert_round_trip(self, candidate, expected_pillars, gender='男'):
        chart = bazi_pan.pa_pan(
            gender=gender,
            year=candidate['year'],
            month=candidate['month'],
            day=candidate['day'],
            hour=candidate['hour'],
            minute=candidate['minute'],
            is_lunar=False,
            sect=candidate['sect'],
            include_liuyue=False,
        )
        got = [chart['四柱'][k]['pillar'] for k in PILLAR_KEYS]
        self.assertEqual(
            got,
            expected_pillars,
            f"往返核验失败：候选 {candidate['solar']} {candidate['hour']:02d}:{candidate['minute']:02d} "
            f"(sect={candidate['sect']}) 回算得 {got} != {expected_pillars}",
        )
        self.assertEqual(candidate['lunar'], chart['农历'])

    # 1. 标准反推与 60 年多候选及排序
    def test_standard_reverse_and_60yr_multi_candidates(self):
        # 丙寅 庚子 壬寅 庚戌 -> 1986-12-24（且扩至 2050 可得 2046-12-09）
        res = sr.reverse_sizhu('丙寅', '庚子', '壬寅', '庚戌')
        self.assertTrue(res['ok'])
        self.assertEqual(res['pillars'], ['丙寅', '庚子', '壬寅', '庚戌'])
        solars = [c['solar'] for c in res['candidates']]
        self.assertIn('1986-12-24', solars)
        c1986 = next(c for c in res['candidates'] if c['solar'] == '1986-12-24')
        self.assertEqual(c1986['shichen'], '戌时')
        self.assertEqual(c1986['time_range'], '19:00-20:59')
        self.assertTrue(c1986['is_modern_preferred'])
        self.assertFalse(c1986['is_leap_month'])
        self._assert_round_trip(c1986, res['pillars'])

        res_ext = sr.reverse_sizhu('丙寅', '庚子', '壬寅', '庚戌', start_year=1900, end_year=2050)
        self.assertTrue(res_ext['ok'])
        ext_solars = [c['solar'] for c in res_ext['candidates']]
        self.assertIn('1986-12-24', ext_solars)
        self.assertIn('2046-12-09', ext_solars)
        self.assertEqual(res_ext['candidates'][0]['solar'], '1986-12-24')
        for c in res_ext['candidates']:
            self._assert_round_trip(c, res_ext['pillars'])

        # 1926 & 1986 同在默认 1900–2040 内的双候选：丙寅 庚子 丁亥 庚戌 -> 1986-12-09 & 1926-12-24
        res_multi = sr.reverse_sizhu('丙寅', '庚子', '丁亥', '庚戌')
        self.assertTrue(res_multi['ok'])
        multi_solars = [c['solar'] for c in res_multi['candidates']]
        self.assertIn('1986-12-09', multi_solars)
        self.assertIn('1926-12-24', multi_solars)
        # 默认常用年代 1986 排在 1926 前
        self.assertEqual(res_multi['candidates'][0]['solar'], '1986-12-09')
        self.assertTrue(res_multi['candidates'][0]['is_modern_preferred'])
        c1926 = next(c for c in res_multi['candidates'] if c['solar'] == '1926-12-24')
        self.assertFalse(c1926['is_modern_preferred'])

        # 指定 year_hint=1926 时 1926-12-24 排第一
        res_hint = sr.reverse_sizhu('丙寅', '庚子', '丁亥', '庚戌', year_hint=1926)
        self.assertEqual(res_hint['candidates'][0]['solar'], '1926-12-24')

        # 超出当前年份（至 2040）的未来周期反推
        res_future = sr.reverse_sizhu('丙辰', '甲午', '癸丑', '丁巳', start_year=1900, end_year=2040)
        self.assertTrue(res_future['ok'])
        fut_solars = [c['solar'] for c in res_future['candidates']]
        self.assertIn('1976-06-30', fut_solars)
        self.assertIn('2036-06-15', fut_solars)
        for c in res_future['candidates']:
            self._assert_round_trip(c, res_future['pillars'])

    # 2. 多种字符串格式灵活解析
    def test_flexible_string_parsing(self):
        expected = ['丙寅', '庚子', '壬寅', '庚戌']
        samples = [
            '丙寅 庚子 壬寅 庚戌',
            '丙寅：庚子：壬寅：庚戌',
            '丙寅:庚子:壬寅:庚戌',
            '丙寅,庚子,壬寅,庚戌',
            '丙寅/庚子/壬寅/庚戌',
            '丙寅\n庚子\n壬寅\n庚戌',
            '丙寅庚子壬寅庚戌',
            '乾造：丙寅 庚子 壬寅 庚戌',
            '年柱：丙寅 月柱：庚子 日柱：壬寅 时柱：庚戌',
            '丙寅年 庚子月 壬寅日 庚戌时',
        ]
        for s in samples:
            pillars, err = sr.parse_sizhu_input(sizhu_text=s)
            self.assertEqual(err, '', f'格式「{s}」解析失败：{err}')
            self.assertEqual(pillars, expected, f'格式「{s}」解析结果不符')

        # 4 个独立参数
        pillars, err = sr.parse_sizhu_input(
            year_gz='丙寅', month_gz='庚子', day_gz='壬寅', hour_gz='庚戌'
        )
        self.assertEqual(err, '')
        self.assertEqual(pillars, expected)

    # 3. 非法八字校验拦截（六十甲子、五虎遁、五鼠遁、残缺格式）
    def test_invalid_bazi_rejection(self):
        # 非法六十甲子（阳干配阴支）
        p, err = sr.parse_sizhu_input('甲丑 庚子 壬寅 庚戌')
        self.assertEqual(p, [])
        self.assertIn('六十甲子', err)

        # 五虎遁错误：丙年子月应为庚子，而非戊子
        p, err = sr.parse_sizhu_input('丙寅 戊子 壬寅 庚戌')
        self.assertEqual(p, [])
        self.assertIn('五虎遁', err)
        self.assertIn('庚', err)

        # 五鼠遁错误（非子时）：壬日戌时应为庚戌，而非甲戌
        p, err = sr.parse_sizhu_input('丙寅 庚子 壬寅 甲戌')
        self.assertEqual(p, [])
        self.assertIn('五鼠遁', err)
        self.assertIn('庚', err)

        # 五鼠遁错误（子时）：壬日子时仅可为早子庚子或晚子壬子，甲子非法
        p, err = sr.parse_sizhu_input('丙寅 庚子 壬寅 甲子', sect=2)
        self.assertEqual(p, [])
        self.assertIn('五鼠遁', err)

        # 残缺输入 / 空输入
        p, err = sr.parse_sizhu_input('丙寅 庚子 壬寅')
        self.assertEqual(p, [])
        self.assertTrue(bool(err))

        p, err = sr.parse_sizhu_input('')
        self.assertEqual(p, [])
        self.assertTrue(bool(err))

        # 独立字段缺失
        p, err = sr.parse_sizhu_input(year_gz='丙寅', month_gz='庚子', day_gz='壬寅')
        self.assertEqual(p, [])
        self.assertIn('时柱', err)

    # 4. 跨农历年命盘（壬辰 癸丑 戊寅 乙卯 -> 1953-01-27 卯时）
    def test_cross_lunar_year_chart(self):
        res = sr.reverse_sizhu('壬辰', '癸丑', '戊寅', '乙卯', year_hint=1953)
        self.assertTrue(res['ok'])
        self.assertGreaterEqual(res['count'], 2)
        first = res['candidates'][0]
        self.assertEqual(first['solar'], '1953-01-27')
        self.assertEqual(first['shichen'], '卯时')
        self.assertEqual(first['time_range'], '05:00-06:59')
        # 公历 1953 年但农历仍为 1952 壬辰年腊月
        self.assertTrue(first['lunar'].startswith('1952年'))
        for c in res['candidates']:
            self._assert_round_trip(c, res['pillars'])

    # 5. 早子时 vs 晚子时（sect=2 vs sect=1）与 pa_pan 100% 往返一致
    def test_early_zi_vs_late_zi_sect1_and_sect2(self):
        # sect=2 早子时：丙寅 庚子 壬寅 庚子 -> 1986-12-24 00:xx
        r_early2 = sr.reverse_sizhu('丙寅', '庚子', '壬寅', '庚子', sect=2)
        self.assertTrue(r_early2['ok'])
        self.assertEqual(len(r_early2['candidates']), 1)
        c_e2 = r_early2['candidates'][0]
        self.assertEqual(c_e2['solar'], '1986-12-24')
        self.assertEqual(c_e2['hour'], 0)
        self.assertEqual(c_e2['shichen'], '早子时')
        self.assertEqual(c_e2['time_range'], '00:00-00:59')
        self.assertTrue(any('子时' in w for w in c_e2['warnings']))
        self._assert_round_trip(c_e2, r_early2['pillars'])

        # sect=2 晚子时：丙寅 庚子 壬寅 壬子 -> 1986-12-24 23:xx
        r_late2 = sr.reverse_sizhu('丙寅', '庚子', '壬寅', '壬子', sect=2)
        self.assertTrue(r_late2['ok'])
        self.assertEqual(len(r_late2['candidates']), 1)
        c_l2 = r_late2['candidates'][0]
        self.assertEqual(c_l2['solar'], '1986-12-24')
        self.assertEqual(c_l2['hour'], 23)
        self.assertEqual(c_l2['shichen'], '晚子时')
        self.assertEqual(c_l2['time_range'], '23:00-23:59')
        self.assertTrue(any('晚子时' in w for w in c_l2['warnings']))
        self._assert_round_trip(c_l2, r_late2['pillars'])

        # sect=1 子时：丙寅 庚子 癸卯 壬子 -> 同时匹配 1986-12-25 早子时 与 1986-12-24 晚子时
        r_sect1 = sr.reverse_sizhu('丙寅', '庚子', '癸卯', '壬子', sect=1)
        self.assertTrue(r_sect1['ok'])
        pairs = {(c['solar'], c['shichen']) for c in r_sect1['candidates']}
        self.assertIn(('1986-12-25', '早子时'), pairs)
        self.assertIn(('1986-12-24', '晚子时'), pairs)
        for c in r_sect1['candidates']:
            self.assertEqual(c['sect'], 1)
            self.assertTrue(any('sect=1' in w for w in c['warnings']))
            self._assert_round_trip(c, r_sect1['pillars'])

        # sect=1 拒绝晚子时未进日干的组合（丙寅 庚子 壬寅 壬子）
        r_bad1 = sr.reverse_sizhu('丙寅', '庚子', '壬寅', '壬子', sect=1)
        self.assertFalse(r_bad1['ok'])
        self.assertIn('sect=1', r_bad1['error'])

    # 6. 交节气日边界探测与警告 + 农历闰月标记与警告
    def test_jieqi_boundary_day_and_leap_month_flags(self):
        # 1952-02-05 04:52:54 立春（寅时内交节）：节后（04:55）与节前（04:00）须各自精准命中
        c_after = bazi_pan.pa_pan('男', 1952, 2, 5, 4, 55, sect=2, include_liuyue=False)
        p_after = [c_after['四柱'][k]['pillar'] for k in PILLAR_KEYS]
        r_after = sr.reverse_sizhu(*p_after, start_year=1950, end_year=1955)
        self.assertTrue(r_after['ok'])
        self.assertEqual(r_after['count'], 1)
        cand_after = r_after['candidates'][0]
        self.assertEqual(cand_after['solar'], '1952-02-05')
        self.assertEqual(cand_after['hour'], 4)
        self.assertGreaterEqual(cand_after['minute'], 53)
        self.assertTrue(cand_after['is_jieqi_day'])
        self.assertTrue(any('交节气日' in w for w in cand_after['warnings']))
        self.assertTrue(any('真太阳时' in w for w in cand_after['warnings']))
        self._assert_round_trip(cand_after, p_after)

        c_before = bazi_pan.pa_pan('男', 1952, 2, 5, 4, 10, sect=2, include_liuyue=False)
        p_before = [c_before['四柱'][k]['pillar'] for k in PILLAR_KEYS]
        r_before = sr.reverse_sizhu(*p_before, start_year=1950, end_year=1955)
        self.assertTrue(r_before['ok'])
        self.assertEqual(r_before['count'], 1)
        cand_before = r_before['candidates'][0]
        self.assertEqual(cand_before['solar'], '1952-02-05')
        self.assertTrue(cand_before['is_jieqi_day'])
        self.assertTrue(any('交节气日' in w for w in cand_before['warnings']))
        self._assert_round_trip(cand_before, p_before)

        # 农历闰月检测：1976-10-05（农历 1976年 闰八月十二 申时）
        r_leap = sr.reverse_sizhu('丙辰', '丁酉', '庚寅', '甲申', year_hint=1976)
        self.assertTrue(r_leap['ok'])
        c1976 = next(c for c in r_leap['candidates'] if c['solar'] == '1976-10-05')
        self.assertTrue(c1976['is_leap_month'])
        self.assertIn('闰八', c1976['lunar'])
        self.assertTrue(any('农历闰月' in w for w in c1976['warnings']))
        self._assert_round_trip(c1976, r_leap['pillars'])

    # 7. Flask POST /api/reverse-sizhu 契约测试（HTTP 200 / count==0 / HTTP 400）及页面集成
    def test_flask_api_reverse_sizhu_contract(self):
        # 正常 200（sizhu_text）
        resp = self.client.post('/api/reverse-sizhu', json={
            'sizhu_text': '丙寅：庚子：壬寅：庚戌',
            'gender': '女',
            'sect': 2,
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data['ok'])
        self.assertEqual(data['pillars'], ['丙寅', '庚子', '壬寅', '庚戌'])
        self.assertEqual(data['sect'], 2)
        self.assertEqual(data['count'], len(data['candidates']))
        self.assertGreaterEqual(data['count'], 1)
        self.assertEqual(data['candidates'][0]['solar'], '1986-12-24')

        # 正常 200（4 字段 + year_hint）
        resp2 = self.client.post('/api/reverse-sizhu', json={
            'year_gz': '壬辰',
            'month_gz': '癸丑',
            'day_gz': '戊寅',
            'hour_gz': '乙卯',
            'year_hint': 1953,
        })
        self.assertEqual(resp2.status_code, 200)
        data2 = resp2.get_json()
        self.assertTrue(data2['ok'])
        self.assertEqual(data2['candidates'][0]['solar'], '1953-01-27')

        # 合法四柱但在指定年份区间无匹配 -> HTTP 200 且 count == 0 + 清晰提示
        resp_zero = self.client.post('/api/reverse-sizhu', json={
            'sizhu_text': '丙寅 庚子 壬寅 庚戌',
            'start_year': 1990,
            'end_year': 2000,
        })
        self.assertEqual(resp_zero.status_code, 200)
        data_zero = resp_zero.get_json()
        self.assertTrue(data_zero['ok'])
        self.assertEqual(data_zero['count'], 0)
        self.assertEqual(data_zero['candidates'], [])
        self.assertIn('1990', data_zero['message'])

        # 非法四柱（五虎遁 / 五鼠遁 / 六十甲子）-> HTTP 400
        for bad_text in ('甲丑 庚子 壬寅 庚戌', '丙寅 戊子 壬寅 庚戌', '丙寅 庚子 壬寅 甲戌', ''):
            r_bad = self.client.post('/api/reverse-sizhu', json={'sizhu_text': bad_text})
            self.assertEqual(r_bad.status_code, 400, f'应拒绝非法四柱: {bad_text!r}')
            dj = r_bad.get_json()
            self.assertFalse(dj['ok'])
            self.assertTrue(bool(dj.get('error')))

        # 非法参数（sect / gender）-> HTTP 400
        r_bad_sect = self.client.post('/api/reverse-sizhu', json={
            'sizhu_text': '丙寅 庚子 壬寅 庚戌',
            'sect': 3,
        })
        self.assertEqual(r_bad_sect.status_code, 400)
        self.assertFalse(r_bad_sect.get_json()['ok'])

        r_bad_gender = self.client.post('/api/reverse-sizhu', json={
            'sizhu_text': '丙寅 庚子 壬寅 庚戌',
            'gender': '未知',
        })
        self.assertEqual(r_bad_gender.status_code, 400)
        self.assertFalse(r_bad_gender.get_json()['ok'])

        # 首页 HTML 包含「四柱反推」标签页与关键控件
        page = self.client.get('/')
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        for token in ('calReverse', '四柱反推', 'reverseInputPanel', 'btnReverseSizhu', 'reverseResultsPanel'):
            self.assertIn(token, html)

    # 8. 真实 100 例铁口录往返验证（可选：需以 JINGZHUO_TIEKOULU_CASES 指向本地数据集）
    def test_tiekoulu100_real_world_round_trip(self):
        if not TIEKOULU_PATH or not os.path.exists(TIEKOULU_PATH):
            self.skipTest('可选实盘验证集未配置（设置环境变量 JINGZHUO_TIEKOULU_CASES 指向本地 cases JSON 后启用）')

        with open(TIEKOULU_PATH, 'r', encoding='utf-8') as f:
            cases = json.load(f)

        self.assertEqual(len(cases), 100)
        matched_count = 0
        for case in cases:
            pillars = case['pillars']
            gender = case.get('gender', '男')
            res = sr.reverse_sizhu(
                pillars[0], pillars[1], pillars[2], pillars[3],
                gender=gender,
                sect=2,
                start_year=1900,
                end_year=2040,
            )
            self.assertTrue(res['ok'], f"Case #{case.get('idx')} 失败: {res}")

            exp_solar = case['solar']
            exp_hour = int(case['hour'])
            hour_zhi = pillars[3][1]
            exp_shichen = ('早子时' if exp_hour == 0 else '晚子时') if hour_zhi == '子' else f'{hour_zhi}时'

            hits = [
                c for c in res['candidates']
                if c['solar'] == exp_solar and c['shichen'] == exp_shichen
            ]
            self.assertEqual(
                len(hits),
                1,
                f"Case #{case.get('idx')} {pillars} 未精准命中 {exp_solar} {exp_shichen}，候选={res['candidates']}",
            )
            self._assert_round_trip(hits[0], pillars, gender=gender)
            matched_count += 1

        self.assertEqual(matched_count, 100)


if __name__ == '__main__':
    unittest.main()
