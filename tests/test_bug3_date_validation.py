# -*- coding: utf-8 -*-
"""Bug 3 后端根治专项单元测试：公历/农历日期时间合法性校验与英文异常中文化。"""
import os
import re
import sys
import unittest
from pathlib import Path

# 兼容正式引擎仓（bazi排盘/tests）与桌面仓（jingzhuo-v1-desktop/tests -> ../app）
_TESTS_DIR = Path(__file__).resolve().parent
_CANDIDATE_APP = _TESTS_DIR.parent / 'app'
_ROOT_DIR = _CANDIDATE_APP if (_CANDIDATE_APP / 'bazi_pan.py').is_file() else _TESTS_DIR.parent
if str(_ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(_ROOT_DIR))

import app as app_mod  # noqa: E402
import bazi_pan  # noqa: E402


FORBIDDEN_ENGLISH_TOKENS = (
    'wrong day',
    'wrong month',
    'wrong year',
    'wrong hour',
    'wrong minute',
    'wrong second',
    'wrong solar',
    'wrong lunar',
    'lunar day must',
    'only 29 days',
    'only 30 days',
    'invalid literal',
)


def _assert_clean_chinese_error(testcase: unittest.TestCase, message: str):
    testcase.assertIsInstance(message, str)
    testcase.assertTrue(message.strip(), '错误信息不能为空')
    testcase.assertRegex(message, r'[\u4e00-\u9fff]', f'错误信息须为中文: {message!r}')
    low = message.lower()
    for token in FORBIDDEN_ENGLISH_TOKENS:
        testcase.assertNotIn(token, low, f'错误信息不得泄露英文原词 {token!r}: {message!r}')


class Bug3DateValidationUnitTest(unittest.TestCase):
    """直接校验 bazi_pan.pa_pan() 对公历/农历非法与合法边界的处理。"""

    def test_solar_invalid_dates_raise_chinese_value_error(self):
        invalid_cases = [
            # (year, month, day, hour, minute, expected_substr)
            (1996, 2, 30, 10, 0, '1996年2月没有30日'),
            (1997, 2, 29, 10, 0, '1997年2月没有29日'),
            (1996, 13, 1, 10, 0, '月份'),
            (1996, 0, 1, 10, 0, '月份'),
            (1996, 5, 0, 10, 0, '日期'),
            (1996, 4, 31, 10, 0, '1996年4月没有31日'),
            (1996, 5, 18, 24, 0, '小时'),
            (1996, 5, 18, -1, 0, '小时'),
            (1996, 5, 18, 10, 60, '分钟'),
            (1996, 5, 18, 10, -1, '分钟'),
            (1582, 10, 10, 10, 0, '1582年10月'),
        ]
        for y, m, d, hh, mm, expected in invalid_cases:
            with self.subTest(y=y, m=m, d=d, hh=hh, mm=mm):
                with self.assertRaises(ValueError) as ctx:
                    bazi_pan.pa_pan('男', y, m, d, hour=hh, minute=mm, is_lunar=False, include_liuyue=False)
                msg = str(ctx.exception)
                _assert_clean_chinese_error(self, msg)
                self.assertIn(expected, msg)

    def test_solar_valid_leap_year_feb29_succeeds(self):
        for leap_year in (1996, 2000, 2024):
            with self.subTest(leap_year=leap_year):
                chart = bazi_pan.pa_pan('女', leap_year, 2, 29, hour=10, minute=30, is_lunar=False, include_liuyue=False)
                self.assertIn('公历', chart)
                self.assertIn(f'{leap_year}年02月29日', chart['公历'])
                self.assertEqual(len(chart['pillars_list']), 4)

    def test_lunar_invalid_dates_raise_chinese_value_error(self):
        # 2023年农历有闰二月，农历正月为小月（只有29天）
        # 2021年农历无闰月
        invalid_lunar_cases = [
            # (year, month, day, is_leap, expected_substr)
            (2021, 4, 10, True, '没有闰月'),
            (2023, 5, 10, True, '闰2月'),
            (2023, 1, 30, False, '只有29天'),
            (2023, 1, 31, False, '农历日期无效'),
            (2023, 13, 1, False, '月份'),
            (2023, 1, 0, False, '日期'),
        ]
        for y, m, d, is_leap, expected in invalid_lunar_cases:
            with self.subTest(y=y, m=m, d=d, is_leap=is_leap):
                with self.assertRaises(ValueError) as ctx:
                    bazi_pan.pa_pan(
                        '男', y, m, d,
                        hour=10, minute=0,
                        is_lunar=True, lunar_month=m, lunar_day=d,
                        is_leap_month=is_leap, include_liuyue=False,
                    )
                msg = str(ctx.exception)
                _assert_clean_chinese_error(self, msg)
                self.assertIn(expected, msg)

    def test_lunar_valid_leap_month_succeeds(self):
        # 2023年农历闰二月十五合法
        chart = bazi_pan.pa_pan(
            '男', 2023, 2, 15,
            hour=8, minute=0,
            is_lunar=True, lunar_month=2, lunar_day=15,
            is_leap_month=True, include_liuyue=False,
        )
        self.assertEqual(len(chart['pillars_list']), 4)
        self.assertIn('闰二月', chart['农历'])


class Bug3ApiPaipanErrorLocalizationTest(unittest.TestCase):
    """通过 Flask test_client 验证 /api/paipan 返回 HTTP 400 + 纯中文 error 且不破坏既有成功契约。"""

    def setUp(self):
        self.client = app_mod.app.test_client()

    def test_api_paipan_invalid_solar_and_lunar_return_chinese_400(self):
        bad_payloads = [
            {'gender': '男', 'cal_type': 'solar', 'year': 1996, 'month': 2, 'day': 30, 'hour': 10, 'minute': 0},
            {'gender': '女', 'cal_type': 'solar', 'year': 1997, 'month': 2, 'day': 29, 'hour': 10, 'minute': 0},
            {'gender': '男', 'cal_type': 'solar', 'year': 1996, 'month': 13, 'day': 1, 'hour': 10, 'minute': 0},
            {'gender': '男', 'cal_type': 'solar', 'year': 1996, 'month': 5, 'day': 0, 'hour': 10, 'minute': 0},
            {'gender': '男', 'cal_type': 'solar', 'year': 1996, 'month': 5, 'day': 18, 'hour': 25, 'minute': 0},
            {'gender': '男', 'cal_type': 'solar', 'year': 1996, 'month': 5, 'day': 18, 'hour': 10, 'minute': 75},
            {'gender': '男', 'cal_type': 'lunar', 'year': 2021, 'month': 4, 'day': 10, 'is_leap_month': True},
            {'gender': '男', 'cal_type': 'lunar', 'year': 2023, 'month': 1, 'day': 30, 'is_leap_month': False},
        ]
        for payload in bad_payloads:
            with self.subTest(payload=payload):
                resp = self.client.post('/api/paipan', json=payload)
                self.assertEqual(resp.status_code, 400)
                body = resp.get_json()
                self.assertIn('error', body)
                _assert_clean_chinese_error(self, body['error'])

    def test_api_paipan_valid_leap_day_preserves_response_contract(self):
        resp = self.client.post('/api/paipan', json={
            'gender': '女',
            'cal_type': 'solar',
            'year': 1996,
            'month': 2,
            'day': 29,
            'hour': 10,
            'minute': 30,
        })
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        for key in ('data', 'text', 'result', 'ai_digest'):
            self.assertIn(key, body)
        self.assertIn('1996年02月29日', body['data']['公历'])

    def test_api_paipan_desktop_fallback_for_non_integer_and_missing_fields(self):
        if not hasattr(app_mod, '_localize_paipan_error'):
            self.skipTest('仅桌面版 app.py 包含 /api/paipan 兜底参数解析器')
        for bad in (
            {'gender': '男', 'cal_type': 'solar', 'year': 'abc', 'month': 5, 'day': 18},
            {'gender': '男', 'cal_type': 'solar', 'year': 1996, 'month': 5},
            {'gender': '男', 'cal_type': 'unknown', 'year': 1996, 'month': 5, 'day': 18},
        ):
            with self.subTest(bad=bad):
                resp = self.client.post('/api/paipan', json=bad)
                self.assertEqual(resp.status_code, 400)
                body = resp.get_json()
                self.assertIn('error', body)
                _assert_clean_chinese_error(self, body['error'])
        # 兜底转译函数本身对英文原句有效
        _assert_clean_chinese_error(self, app_mod._localize_paipan_error(Exception('wrong day 30')))
        _assert_clean_chinese_error(self, app_mod._localize_paipan_error(Exception('wrong month 13')))
        _assert_clean_chinese_error(self, app_mod._localize_paipan_error(Exception('wrong hour 25')))


if __name__ == '__main__':
    unittest.main()
