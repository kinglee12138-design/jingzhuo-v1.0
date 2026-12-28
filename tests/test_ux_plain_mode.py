# -*- coding: utf-8 -*-
"""Item 58 UX 专项测试：前端移除专业依据切换、仅大白话输出 + /api/ai-read 强制 plain（/api/ai-prompt-preview 保持向后兼容）。"""
import json
import os
import re
import unittest
from unittest import mock

import helpers as H
import app as app_mod
import bazi_pan
from spec import build_prompt as BP


class UxPlainModeBackendTest(unittest.TestCase):
    def setUp(self):
        self.client = app_mod.app.test_client()
        self.chart = bazi_pan.pa_pan('女', 1993, 12, 26, hour=22, minute=19, include_liuyue=False)
        self.base_payload = {
            'scope': 'both',
            'bazi_chart': self.chart,
            'bazi_text': bazi_pan.format_result(self.chart) + '\n\n' + bazi_pan.format_bazi_ai_digest(self.chart),
            'ziwei_context': '【紫微天地人三盘预计算】V5.1分=0\n- 丙午 迁移(65-74岁): [天同] 辅禄[禄存]\n',
            'bazi_signals': dict(self.chart['bazi_analysis'], gender=self.chart['性别'], hour_known=True),
            'ziwei_signals': {'zw_score': 0.0, 'zw_gl_bc_add': 0, 'hour_known': True},
            'messages': [{'role': 'user', 'content': '请帮我看看事业财运与未来两年要注意什么？'}],
        }

    def test_backend_defaults_and_normalization_backward_compatible(self):
        self.assertEqual(app_mod.DEFAULT_PROMPT_MODE, 'full')
        self.assertEqual(app_mod.DEFAULT_RESPONSE_STYLE, 'pro')
        self.assertEqual(app_mod._normalize_response_style(None), 'pro')
        self.assertEqual(app_mod._normalize_response_style(''), 'pro')
        self.assertEqual(app_mod._normalize_response_style('invalid'), 'pro')
        self.assertEqual(app_mod._normalize_response_style('PRO'), 'pro')
        self.assertEqual(app_mod._normalize_response_style(' plain '), 'plain')
        self.assertEqual(app_mod._normalize_response_style('PLAIN'), 'plain')

        for mode in ('full', 'compact'):
            r_omitted = self.client.post(
                '/api/ai-prompt-preview',
                json={**self.base_payload, 'prompt_mode': mode},
            )
            r_pro = self.client.post(
                '/api/ai-prompt-preview',
                json={**self.base_payload, 'prompt_mode': mode, 'response_style': 'pro'},
            )
            self.assertEqual(r_omitted.status_code, 200)
            self.assertEqual(r_pro.status_code, 200)
            d_omitted = r_omitted.get_json()
            d_pro = r_pro.get_json()

            self.assertEqual(d_omitted['response_style'], 'pro')
            self.assertEqual(d_pro['response_style'], 'pro')
            self.assertEqual(d_omitted['system_prompt'], d_pro['system_prompt'])
            self.assertNotIn(app_mod.PLAIN_RESPONSE_STYLE_HEADER, d_pro['system_prompt'])

    def test_plain_mode_appends_block_without_degrading_v53_rigor_both_modes(self):
        for mode in ('compact', 'full'):
            r_pro = self.client.post(
                '/api/ai-prompt-preview',
                json={**self.base_payload, 'prompt_mode': mode, 'response_style': 'pro'},
            )
            r_plain = self.client.post(
                '/api/ai-prompt-preview',
                json={**self.base_payload, 'prompt_mode': mode, 'response_style': 'plain'},
            )
            self.assertEqual(r_pro.status_code, 200)
            self.assertEqual(r_plain.status_code, 200)
            d_pro = r_pro.get_json()
            d_plain = r_plain.get_json()

            self.assertEqual(d_plain['prompt_mode'], mode)
            self.assertEqual(d_plain['response_style'], 'plain')

            sp_pro = d_pro['system_prompt']
            sp_plain = d_plain['system_prompt']

            # plain 模式仅在末尾追加表达层约束，原有全部 V5.3 规则与命盘预计算零删减
            self.assertTrue(sp_plain.startswith(sp_pro))
            self.assertTrue(sp_plain.endswith(app_mod.PLAIN_RESPONSE_STYLE_BLOCK))
            self.assertIn(app_mod.PLAIN_RESPONSE_STYLE_HEADER, sp_plain)

            # 验证核心约束措辞完整
            for required_token in (
                '内部推演不降标',
                'V5.3',
                'life_anchors',
                '500–800 字',
                '飞D',
                '向心',
                '离心',
                '归魂',
                '共宗',
                'O/E',
                '2.54x',
                'S=1.5',
                '来因宫',
                '四化链路',
                'p值',
                '留出集',
                '长连环忌',
                '一句话定调',
                '核心走向与风险提醒',
                '主概率走向',
                '同源备选风险分支',
                '近期关键节点',
                '务实建议（有依据才给）',
            ):
                self.assertIn(required_token, sp_plain, f'mode={mode} 缺少大白话关键约束: {required_token}')

            # compact + plain 必须保持 0 口号禁用词且不破坏旧伪标签防线
            self.assertNotIn('本夫冲共宗', sp_plain)
            if mode == 'compact':
                self.assertEqual(d_plain['metrics']['banned_word_total'], 0)
                self.assertEqual(d_plain['metrics']['banned_word_hits'], {})
                self.assertIn('【V5.2 校准八字实证信号】', sp_plain)
                self.assertIn('极值软降权', sp_plain)

    def test_plain_mode_combined_with_compact_and_life_anchors(self):
        anchors = {
            'education': '本科',
            'career_stage': '民企/外企上班族',
            'family_tier': '小康中产',
            'marriage_status': '恋爱中',
            'note': '正在考虑2026年是否跳槽',
        }
        resp = self.client.post('/api/ai-prompt-preview', json={
            **self.base_payload,
            'prompt_mode': 'compact',
            'response_style': 'plain',
            'life_anchors': anchors,
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data['prompt_mode'], 'compact')
        self.assertEqual(data['response_style'], 'plain')
        self.assertEqual(data['life_anchors_used'], anchors)
        self.assertEqual(data['metrics']['banned_word_total'], 0)

        sp = data['system_prompt']
        anchor_pos = sp.find('【命主现实起点锚点')
        plain_pos = sp.find(app_mod.PLAIN_RESPONSE_STYLE_HEADER)
        self.assertGreater(anchor_pos, -1)
        self.assertGreater(plain_pos, anchor_pos)
        self.assertIn('学历：本科 | 当前职业：民企/外企上班族 | 经济起点：小康中产 | 婚恋现状：恋爱中 | 补充：正在考虑2026年是否跳槽', sp)
        self.assertTrue(sp.endswith(app_mod.PLAIN_RESPONSE_STYLE_BLOCK))

    def test_ai_read_always_enforces_plain_and_keeps_token_plan_intact(self):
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
            # 1) compact + plain + life_anchors + token-plan preset (mock server key)
            with mock.patch.object(app_mod, '_token_plan_api_key', return_value='sk-token-plan-mock'):
                r_plain = self.client.post('/api/ai-read', json={
                    **self.base_payload,
                    'preset_id': app_mod.TOKEN_PLAN_PRESET_ID,
                    'enable_thinking': True,
                    'prompt_mode': 'compact',
                    'response_style': 'plain',
                    'life_anchors': {'education': '硕士及以上', 'career_stage': '体制内/公务员/事业编'},
                })
                self.assertEqual(r_plain.status_code, 200)
                _ = r_plain.get_data(as_text=True)

            # 2) compact + pro -> /api/ai-read 必须强制覆写为 plain
            r_pro = self.client.post('/api/ai-read', json={
                **self.base_payload,
                'api_key': 'sk-test-pro',
                'prompt_mode': 'compact',
                'response_style': 'pro',
            })
            self.assertEqual(r_pro.status_code, 200)
            _ = r_pro.get_data(as_text=True)

            # 3) omitted response_style -> /api/ai-read 必须强制注入 plain
            r_default = self.client.post('/api/ai-read', json={
                **self.base_payload,
                'api_key': 'sk-test-default',
                'prompt_mode': 'compact',
            })
            self.assertEqual(r_default.status_code, 200)
            _ = r_default.get_data(as_text=True)

            # 4) full + pro -> /api/ai-read 同样强制注入 plain
            r_full_pro = self.client.post('/api/ai-read', json={
                **self.base_payload,
                'api_key': 'sk-test-full-pro',
                'prompt_mode': 'full',
                'response_style': 'pro',
            })
            self.assertEqual(r_full_pro.status_code, 200)
            _ = r_full_pro.get_data(as_text=True)

        self.assertEqual(len(captured), 4)

        # 验证第一次请求：compact + plain + life_anchors，且 Token Plan 参数完全不变
        req1 = captured[0]
        self.assertEqual(req1['model'], app_mod.TOKEN_PLAN_MODEL)
        self.assertEqual(req1['max_tokens'], 32000)
        self.assertEqual(req1['temperature'], 0.2)
        self.assertTrue(req1['enable_thinking'])
        sys1 = req1['messages'][0]['content']
        self.assertIn('精简执行模式', sys1)
        self.assertIn('【命主现实起点锚点', sys1)
        self.assertIn(app_mod.PRE_REASONING_SELF_CHECK_HEADER, sys1)
        self.assertIn(app_mod.PLAIN_RESPONSE_STYLE_HEADER, sys1)
        self.assertTrue(
            sys1.endswith(
                app_mod.PRE_REASONING_SELF_CHECK_BLOCK + '\n\n' + app_mod.PLAIN_RESPONSE_STYLE_BLOCK
            )
        )

        # 验证第二次与第三次请求：无论传入 pro 还是缺省，均为 compact 且强制追加自查块 + 大白话表达块
        sys2 = captured[1]['messages'][0]['content']
        sys3 = captured[2]['messages'][0]['content']
        self.assertIn('精简执行模式', sys2)
        self.assertIn(app_mod.PRE_REASONING_SELF_CHECK_HEADER, sys2)
        self.assertIn(app_mod.PLAIN_RESPONSE_STYLE_HEADER, sys2)
        self.assertTrue(
            sys2.endswith(
                app_mod.PRE_REASONING_SELF_CHECK_BLOCK + '\n\n' + app_mod.PLAIN_RESPONSE_STYLE_BLOCK
            )
        )
        self.assertEqual(sys2, sys3)

        # 验证第四次请求：即使 full + pro 也强制追加自查块 + 大白话表达块
        sys4 = captured[3]['messages'][0]['content']
        self.assertIn(app_mod.PRE_REASONING_SELF_CHECK_HEADER, sys4)
        self.assertIn(app_mod.PLAIN_RESPONSE_STYLE_HEADER, sys4)
        self.assertTrue(
            sys4.endswith(
                app_mod.PRE_REASONING_SELF_CHECK_BLOCK + '\n\n' + app_mod.PLAIN_RESPONSE_STYLE_BLOCK
            )
        )

    def test_pre_reasoning_self_check_block_content_and_zero_banned_words(self):
        block = app_mod.PRE_REASONING_SELF_CHECK_BLOCK
        self.assertEqual(
            app_mod.PRE_REASONING_SELF_CHECK_HEADER,
            '=== 【推演前强制自查 · 6 条防错纠偏红线】 ===',
        )
        self.assertTrue(block.startswith(app_mod.PRE_REASONING_SELF_CHECK_HEADER))
        self.assertGreaterEqual(len(block), 500)
        self.assertLessEqual(len(block), 700)

        for key_phrase in (
            '1. ',
            '2. ',
            '3. ',
            '4. ',
            '5. ',
            '6. ',
            '见冲必凶',
            '年月见财官',
            '奥卡姆剃刀',
            '极值放行',
            '争合',
            '第三者',
            '单年回溯',
            '二四飞D',
            '流夫离D',
            '强变动年',
        ):
            self.assertIn(key_phrase, block, f'6 条防错自查红线缺少关键内容: {key_phrase}')

        banned_hits, stat_hits = BP.scan_text(block)
        self.assertEqual(banned_hits, {}, f'6 条防错自查红线不得包含禁用词: {banned_hits}')
        self.assertEqual(stat_hits, [], f'6 条防错自查红线不得残留统计指标: {stat_hits}')

    def test_pre_reasoning_self_check_injected_at_recency_both_modes_and_styles(self):
        required_phrases = (
            '见冲必凶',
            '年月见财官',
            '奥卡姆剃刀',
            '极值放行',
            '争合',
            '第三者',
            '单年回溯',
        )

        for mode in ('compact', 'full'):
            full_banned_counts = {}
            for style in ('pro', 'plain'):
                # 1) 直接调用 _build_prompt_bundle
                bundle = app_mod._build_prompt_bundle(
                    scope=self.base_payload['scope'],
                    bazi_text=self.base_payload['bazi_text'],
                    ziwei_context=self.base_payload['ziwei_context'],
                    rules_text=app_mod._read_rules(),
                    bazi_signals=self.base_payload['bazi_signals'],
                    ziwei_signals=self.base_payload['ziwei_signals'],
                    user_messages=self.base_payload['messages'],
                    prompt_mode=mode,
                    bazi_chart=self.base_payload['bazi_chart'],
                    response_style=style,
                )
                # 2) 通过 HTTP /api/ai-prompt-preview 调用
                resp = self.client.post(
                    '/api/ai-prompt-preview',
                    json={**self.base_payload, 'prompt_mode': mode, 'response_style': style},
                )
                self.assertEqual(resp.status_code, 200)
                preview = resp.get_json()
                self.assertEqual(bundle['system_prompt'], preview['system_prompt'])

                sp = preview['system_prompt']
                self.assertIn(app_mod.PRE_REASONING_SELF_CHECK_HEADER, sp)
                self.assertIn(app_mod.PRE_REASONING_SELF_CHECK_BLOCK, sp)
                for phrase in required_phrases:
                    self.assertIn(phrase, sp, f'mode={mode} style={style} 缺少关键防错短语: {phrase}')

                # 确认位于排盘数据之后的尾部高显著性（recency）位置
                ziwei_pos = sp.find('=== 【精准紫微天地人三盘')
                self_check_pos = sp.find(app_mod.PRE_REASONING_SELF_CHECK_HEADER)
                self.assertGreater(ziwei_pos, -1)
                self.assertGreater(self_check_pos, ziwei_pos)

                if style == 'plain':
                    plain_pos = sp.find(app_mod.PLAIN_RESPONSE_STYLE_HEADER)
                    self.assertGreater(plain_pos, self_check_pos)
                    self.assertTrue(
                        sp.endswith(
                            app_mod.PRE_REASONING_SELF_CHECK_BLOCK
                            + '\n\n'
                            + app_mod.PLAIN_RESPONSE_STYLE_BLOCK
                        ),
                        f'mode={mode} style=plain 中自查块必须紧邻大白话表达块之前',
                    )
                else:
                    self.assertTrue(
                        sp.endswith(app_mod.PRE_REASONING_SELF_CHECK_BLOCK),
                        f'mode={mode} style=pro 中自查块必须位于末尾 recency 位置',
                    )

                if mode == 'compact':
                    self.assertEqual(preview['metrics']['banned_word_total'], 0)
                    self.assertEqual(preview['metrics']['banned_word_hits'], {})
                else:
                    full_banned_counts[style] = preview['metrics']['banned_word_total']

            if mode == 'full':
                # full 模式保留只读 ziwei_rules.md 与旧版导语，自查块与大白话块均新增 0 个禁用词
                self.assertEqual(full_banned_counts['pro'], full_banned_counts['plain'])
                for w in BP.BANNED_WORDS:
                    self.assertEqual(app_mod.PRE_REASONING_SELF_CHECK_BLOCK.count(w), 0)


class UxPlainModeFrontendAssetsTest(unittest.TestCase):
    def setUp(self):
        self.client = app_mod.app.test_client()

    def test_index_html_removes_pro_and_response_style_toggle(self):
        resp = self.client.get('/')
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)

        for forbidden in (
            '专业依据',
            'name="ai_response_style"',
            'class="ai-style-switcher"',
            'class="ai-controls-top"',
            'id="aiStylePlain"',
            'id="aiStylePro"',
            '大白话（推荐）',
            '表达模式',
        ):
            self.assertNotIn(forbidden, html, f'index.html 不应再包含表达模式切换控件标记: {forbidden}')

        # 合参范围切换与更新后的静态资源版本号应正常保留
        for required in (
            'name="ai_scope"',
            'id="aiScopeBoth"',
            'style.css?v=22',
            'app.js?v=40',
        ):
            self.assertIn(required, html, f'index.html 缺少预期标记: {required}')

    def test_index_html_removes_ziwei_rules_and_version_jargon(self):
        resp = self.client.get('/')
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)

        for forbidden in (
            '我的紫微断命法',
            '断命法',
            '分级实证双引擎',
            'V5.1',
            'V5.2',
            'V5.3',
            'btnToggleRules',
            'aiRulesDrawer',
            'aiRulesTextarea',
            'btnReloadRules',
            'btnSaveRules',
            'ziwei_rules.md',
            '独家心法',
        ):
            self.assertNotIn(forbidden, html, f'index.html 不应再包含版本或断命法 UI 标记: {forbidden}')

        self.assertIsNone(
            re.search(r'\bV[45](?:\.\d+)?\b', html, re.IGNORECASE),
            'index.html 不应残留 V4/V5 版本标识',
        )

        for required in (
            'AI 合参解盘',
            'id="aiModelBadge"',
            'id="btnToggleAiConfig"',
            'API 设置',
            'id="btnClearAiChat"',
            '清空对话',
            '精琢 V1.2.5 印象派命理画卷 · 八字引擎',
        ):
            self.assertIn(required, html, f'index.html 缺少预期保留元素: {required}')

    def test_app_js_sends_compact_and_fixed_plain_without_pro_toggle(self):
        app_js = H.read(os.path.join(H.PROJ, 'static', 'app.js'))
        for required in (
            "prompt_mode: 'compact'",
            "response_style: 'plain'",
        ):
            self.assertIn(required, app_js, f'static/app.js 缺少固定 compact/plain 传参: {required}')

        for forbidden in (
            'AI_RESPONSE_STYLE_KEY',
            'ai_response_style',
            'getResponseStyle',
            'applyResponseStyle',
            'initResponseStyle',
            'normalizeResponseStyle',
            'responseStyle',
            '专业依据',
            'btnToggleRules',
            'aiRulesDrawer',
            'aiRulesTextarea',
            'btnReloadRules',
            'btnSaveRules',
            'loadZiweiRules',
            'saveZiweiRules',
            'rules_override',
            '正在依你的断命法合参推演',
            '读取断命法失败',
            '保存断命法失败',
        ):
            self.assertNotIn(forbidden, app_js, f'static/app.js 不应残留已移除控件或断命法 UI 逻辑: {forbidden}')

    def test_style_css_removes_unused_style_switcher_rules(self):
        css = H.read(os.path.join(H.PROJ, 'static', 'style.css'))
        for forbidden in (
            '.ai-controls-top',
            '.ai-style-switcher',
            '.ai-style-label',
            '.ai-style-control',
            '.seg-style-plain',
            '.seg-style-pro',
            '.ai-rules-drawer',
            '.ai-rules-head',
            '.ai-rules-path',
            '.ai-rules-textarea',
        ):
            self.assertNotIn(forbidden, css, f'static/style.css 不应残留未使用的样式规则: {forbidden}')

        self.assertIn('.ai-header', css)
        self.assertIn('.ai-header-actions', css)
        self.assertIn('.ai-drawer', css)
        self.assertIn('.ai-controls-bar', css)
        self.assertIn('.ai-provider-preset', css)

    def test_backend_rules_api_remains_intact(self):
        resp = self.client.get('/api/rules')
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data.get('version'), app_mod.ENGINE_VERSION)
        self.assertTrue(bool((data.get('content') or '').strip()))


if __name__ == '__main__':
    unittest.main()
