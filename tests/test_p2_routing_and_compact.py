# -*- coding: utf-8 -*-
"""P2 专项验收：按问路由、compact/full 双模式、禁用词清零、预览端点与实盘字符降幅。"""
import json
import unittest
from unittest import mock

import helpers as H
import app as app_mod
import bazi_pan


class P2RoutingAndCompactModeTest(unittest.TestCase):
    def setUp(self):
        self.client = app_mod.app.test_client()

    def test_default_prompt_mode_is_full(self):
        self.assertEqual(app_mod.DEFAULT_PROMPT_MODE, 'full')
        resp = self.client.post('/api/ai-prompt-preview', json={
            'scope': 'both',
            'bazi_text': '',
            'ziwei_context': '',
            'messages': [{'role': 'user', 'content': '请问我哪年结婚？'}],
        })
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()['prompt_mode'], 'full')

    def test_single_marriage_question_compact_mode(self):
        resp = self.client.post('/api/ai-prompt-preview', json={
            'scope': 'both',
            'prompt_mode': 'compact',
            'bazi_text': '测试八字摘要：严禁误断、真金信号、铁律',
            'ziwei_context': '测试紫微摘要：V5.1分=0',
            'bazi_signals': {
                'gender': '女',
                'dy24_40_fuyin': [],
                'dy24_40_fuyin_unentered': False,
                'female_sw_sg_nocai': '',
                'day_zhi_guanyin': True,
                'hour_shishang_cai': False,
                'hour_known': True,
            },
            'ziwei_signals': {
                'zw_score': 0.0,
                'has_fq_zuoyou': False,
                'has_zhengwei_untriggered': False,
                'zw_gl_bc_add': 0,
                'marriage_resonance_years': [],
                'hour_known': True,
            },
            'messages': [{'role': 'user', 'content': '请问我哪年结婚？'}],
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data['prompt_mode'], 'compact')
        self.assertFalse(data['route']['is_full_fallback'])
        self.assertEqual(data['route']['tracks'], ['hunshi', 'shouhun'])
        self.assertLessEqual(data['metrics']['checklist_chars'], 3000)
        self.assertEqual(data['metrics']['banned_word_hits'], {})
        self.assertEqual(data['metrics']['banned_word_total'], 0)

        sp = data['system_prompt']
        for w in ('严禁', '铁律', '真金'):
            self.assertEqual(sp.count(w), 0, f'compact system_prompt 出现禁用词: {w}')
        # 包含婚史+婚年、全部全局硬约束 G-01~G-05、黑名单 B-01~B-22 与双层输出格式
        for rid in ('G-01', 'G-02', 'G-03', 'G-04', 'G-05', 'H-01', 'H-11', 'M-01', 'M-03', 'B-01', 'B-06', 'B-22'):
            self.assertIn(f'[{rid}]', sp)
        self.assertIn('硬底盘结论', sp)
        self.assertIn('象法直觉，不计硬分', sp)
        # 不加载无关轨（如干部 2x2 S-02、财富 C-03）
        self.assertNotIn('[S-02]', sp)
        self.assertNotIn('[C-03]', sp)

    def test_cross_topic_marriage_and_child_routing(self):
        route = app_mod.route_question_tracks([{'role': 'user', 'content': '2026年是结婚还是生子？'}])
        self.assertFalse(route['is_full_fallback'])
        self.assertEqual(set(route['tracks']), {'hunshi', 'shouhun', 'liunian'})

        bundle = app_mod._build_prompt_bundle(
            scope='both',
            bazi_text='',
            ziwei_context='',
            rules_text=app_mod._read_rules(),
            user_messages=[{'role': 'user', 'content': '2026年是结婚还是生子？'}],
            prompt_mode='compact',
        )
        self.assertIn('[M-03]', bundle['system_prompt'])
        self.assertIn('[L-14]', bundle['system_prompt'])
        self.assertNotIn('[S-02]', bundle['system_prompt'])

    def test_holistic_question_falls_back_to_full_checklist(self):
        route = app_mod.route_question_tracks([{'role': 'user', 'content': '帮我综合看看我的八字和紫微全盘'}])
        self.assertTrue(route['is_full_fallback'])
        self.assertIsNone(route['tracks'])

        bundle = app_mod._build_prompt_bundle(
            scope='both',
            bazi_text='',
            ziwei_context='',
            rules_text=app_mod._read_rules(),
            user_messages=[{'role': 'user', 'content': '帮我综合看看我的八字和紫微全盘'}],
            prompt_mode='compact',
        )
        for rid in ('G-05', 'H-03', 'C-03', 'L-14', 'M-03', 'S-02', 'B-06'):
            self.assertIn(f'[{rid}]', bundle['system_prompt'])
        self.assertEqual(bundle['metrics']['banned_word_total'], 0)

    def test_real_chart_1993_female_compact_vs_full_reduction(self):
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
        dummy_ziwei = '【紫微天地人三盘预计算】V5.1分=0\n' + ('宫位明细行\n' * 100)
        payload = {
            'scope': 'both',
            'bazi_text': bazi_text,
            'ziwei_context': dummy_ziwei,
            'bazi_signals': bazi_signals,
            'ziwei_signals': ziwei_signals,
            'messages': [{'role': 'user', 'content': '请问我哪年结婚？'}],
        }
        r_full = self.client.post('/api/ai-prompt-preview', json={**payload, 'prompt_mode': 'full'}).get_json()
        r_compact = self.client.post('/api/ai-prompt-preview', json={**payload, 'prompt_mode': 'compact'}).get_json()

        self.assertGreater(r_full['metrics']['total_chars'], 30000)
        self.assertLess(r_compact['metrics']['total_chars'], r_full['metrics']['total_chars'] - 20000)
        self.assertLessEqual(r_compact['metrics']['checklist_chars'], 3000)
        self.assertEqual(r_compact['metrics']['banned_word_total'], 0)
        # 绝不截断命盘原文核心护栏
        self.assertIn('癸酉', r_compact['system_prompt'])

    def test_flask_endpoints_and_ai_read_prompt_mode_passthrough(self):
        self.assertEqual(self.client.get('/').status_code, 200)
        r_rules = self.client.get('/api/rules')
        self.assertEqual(r_rules.status_code, 200)
        self.assertEqual(r_rules.get_json()['version'], 'V5.1')
        r_pp = self.client.post('/api/paipan', json={
            'gender': '男', 'cal_type': 'solar', 'year': 2004, 'month': 9, 'day': 14, 'hour': 0, 'minute': 30,
        })
        self.assertEqual(r_pp.status_code, 200)

        captured = []

        class DummyResp:
            def __enter__(self):
                return iter([b'data: {"choices":[{"delta":{"content":"OK"}}]}\n', b'data: [DONE]\n'])
            def __exit__(self, *args):
                return False

        def fake_urlopen(req, timeout=180):
            captured.append(json.loads(req.data.decode('utf-8')))
            return DummyResp()

        with mock.patch('urllib.request.urlopen', side_effect=fake_urlopen):
            r_ai = self.client.post('/api/ai-read', json={
                'api_key': 'sk-test-dummy',
                'scope': 'both',
                'prompt_mode': 'compact',
                'bazi_text': '',
                'ziwei_context': '',
                'bazi_signals': {'gender': '女', 'dy24_40_fuyin': ['28-37岁乙亥'], 'day_zhi_guanyin': False, 'hour_shishang_cai': False},
                'ziwei_signals': {'zw_score': 0.0, 'zw_gl_bc_add': 0},
                'messages': [{'role': 'user', 'content': '请问我哪年结婚？'}],
            })
            self.assertEqual(r_ai.status_code, 200)
            _ = r_ai.get_data(as_text=True)
            sys_prompt = captured[-1]['messages'][0]['content']
            self.assertIn('精简执行模式', sys_prompt)
            self.assertIn('S=1.0', sys_prompt)
            self.assertNotIn('[S-02]', sys_prompt)


if __name__ == '__main__':
    unittest.main()
