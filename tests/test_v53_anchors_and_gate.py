# -*- coding: utf-8 -*-
"""V5.3 专项单元测试：OOF ECE 标定自动加载、极值软降权、新强信号、<=30岁婚变边界与现实起点锚点端到端验证。"""
import json
import os
import unittest
from unittest import mock

import helpers as H
import app as app_mod
import bazi_pan
import bazi_calibration as BC


def _make_synthetic_chart(
    gender: str,
    pillars: list,
    dayun_steps: list = None,
    ba_overrides: dict = None,
    extra_fields: dict = None,
) -> dict:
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
    chart = {
        '性别': gender,
        '日主': {'天干': day_gan, '地支': day_zhi},
        'pillars_list': pl,
        '四柱': {p['name']: p for p in pl},
        '大运': {'steps': steps},
        'bazi_analysis': ba,
    }
    if extra_fields:
        chart.update(extra_fields)
    return chart


class V53CalibrationParamsAutoLoadTest(unittest.TestCase):
    """验证 calibration_params.json 自动加载并在 4 域产出合法 [0.02, 0.98] Platt/Isotonic 概率。"""

    def test_calibration_params_autoload_all_four_domains(self):
        self.assertTrue(os.path.isfile(BC.DEFAULT_CALIBRATION_PARAMS_PATH))
        loaded = BC.load_calibration_params()
        self.assertIsInstance(loaded, dict)
        self.assertEqual(loaded.get('version'), 'v5.3-oof-calibrated')

        chart = bazi_pan.pa_pan('女', 1993, 12, 26, hour=22, minute=19, include_liuyue=False)
        res = BC.evaluate_calibrated_signals(chart)

        expected_methods = {
            'xiaokang_floor': 'platt',
            'career_employed': 'isotonic',
            'edu_bachelor_plus': 'platt',
            'marriage_instability': 'platt',
        }
        for domain, method in expected_methods.items():
            obj = res['probabilities'][domain]
            self.assertEqual(obj['calibration_method'], method)
            self.assertIn(obj['calibration_method'], ('platt', 'isotonic'))
            self.assertGreaterEqual(obj['calibrated_prob'], 0.02)
            self.assertLessEqual(obj['calibrated_prob'], 0.98)

        # 极端 raw_score 仍被严格限制在 [0.02, 0.98]
        p_hi, m_hi, _ = BC.calibrate_domain_probability('xiaokang_floor', 100.0, 0.55, 451)
        p_lo, m_lo, _ = BC.calibrate_domain_probability('xiaokang_floor', -100.0, 0.55, 451)
        self.assertEqual(m_hi, 'platt')
        self.assertEqual(m_lo, 'platt')
        self.assertLessEqual(p_hi, 0.98)
        self.assertGreaterEqual(p_lo, 0.02)


class V53SoftExtremeGateAndNewSignalsTest(unittest.TestCase):
    """验证极值闸门软降权话术、0.45x软折减、食伤旺>=3、迁移见禄存与四库>=2托底隔离。"""

    def test_softened_extreme_gate_wording_and_045x_soft_discount(self):
        # 构造官杀>=2 且 印<2 的盘（日主甲木：年干庚七杀、月干辛正官、年支申七杀、其余无印）
        chart_guansha = _make_synthetic_chart(
            '男',
            ['庚申', '辛巳', '甲寅', '丙寅'],
            ba_overrides={
                'shishang_shengcai_3': False,
                'yin_tou_gan': False,
                'guanyin_both_tou': False,
                'cai_duo_shen_ruo': False,
            },
        )
        ev = BC.evaluate_calibrated_signals(chart_guansha, ziwei_summary={})
        gate = ev['extreme_gate']
        self.assertFalse(gate['passed'])

        # 0.45x 必须是软折减描述，不能是硬排/封顶否决
        self.assertIn('官杀偏多缺印化(高官概率软折减0.45x，非0%硬排)', gate['ceiling_vetoes'])

        for text in (gate['verdict'], ev['prompt_block_compact']):
            self.assertIn('极值软降权', text)
            self.assertIn('非0%硬排', text)
            self.assertIn('同源分支', text)
            self.assertIn('若现实起点锚点或多宫强指向高阶仍可保留', text)
            for forbidden in ('极值拦截', '封顶否决', '高官封顶0.45x', '一律落常规档', '一律排高管'):
                self.assertNotIn(forbidden, text)

        self.assertLessEqual(len(ev['prompt_block_compact']), 450)
        for bw in ('严禁', '铁律', '真金'):
            self.assertNotIn(bw, ev['prompt_block_compact'])

    def test_shishang_wang_3_and_qianyi_lucun_unlock_extreme_gate(self):
        # 日主甲木：食伤为火(丙/丁/巳/午)。年干丙(食)、月干丁(伤)、月支午(丁伤)、无印透、无官杀>=2、无财多身弱
        chart_ss3 = _make_synthetic_chart(
            '男',
            ['丙寅', '丁午', '甲寅', '戊辰'],
            ba_overrides={
                'shishang_shengcai_3': False,
                'yin_tou_gan': False,
                'guanyin_both_tou': False,
                'cai_duo_shen_ruo': False,
            },
        )

        # 仅食伤旺>=3（1条强信号）-> 未达2条，软降权
        ev_single = BC.evaluate_calibrated_signals(chart_ss3, ziwei_summary={})
        gate_s = ev_single['extreme_gate']
        self.assertFalse(gate_s['passed'])
        self.assertEqual(len(gate_s['independent_strong_signals']), 1)
        self.assertTrue(any('食伤旺≥3' in s for s in gate_s['independent_strong_signals']))

        # 叠加紫微天盘迁移见禄存（通过 ziwei_context 文本行识别）-> 2条独立强信号共振，放行通过！
        zw_text_hit = (
            '天盘十二宫全量盘面:\n'
            '- 甲子 命宫(5-14岁): [紫微] | 生年A(廉贞)\n'
            '- 丙午 迁移[来因](65-74岁): [天同、太阴] 辅禄[禄存、文昌] | 离B(天同)\n'
        )
        ev_text = BC.evaluate_calibrated_signals(chart_ss3, ziwei_summary=zw_text_hit)
        gate_t = ev_text['extreme_gate']
        self.assertTrue(gate_t['passed'])
        self.assertEqual(len(gate_t['independent_strong_signals']), 2)
        self.assertTrue(any('食伤旺≥3' in s for s in gate_t['independent_strong_signals']))
        self.assertTrue(any('迁移见禄存' in s for s in gate_t['independent_strong_signals']))
        self.assertIn('主概率走向 + 同源风险分支', gate_t['verdict'])

        # 叠加紫微结构化 dict 信号 qianyi_lucun=True -> 同样放行
        ev_dict = BC.evaluate_calibrated_signals(chart_ss3, ziwei_summary={'qianyi_lucun': True})
        self.assertTrue(ev_dict['extreme_gate']['passed'])
        self.assertTrue(any('迁移见禄存' in s for s in ev_dict['extreme_gate']['independent_strong_signals']))

        # 反例防误判：命宫坐禄存且向心飞入「→迁移」，绝不能误判为迁移见禄存
        zw_text_false_pos = (
            '天盘十二宫全量盘面:\n'
            '- 甲子 命宫(5-14岁): [天机] 辅禄[禄存] | 向A(天机→迁移)\n'
            '- 丙午 迁移(65-74岁): [巨门] 辅禄[文昌]\n'
        )
        ev_fp = BC.evaluate_calibrated_signals(chart_ss3, ziwei_summary=zw_text_false_pos)
        self.assertFalse(ev_fp['extreme_gate']['passed'])
        self.assertFalse(any('迁移见禄存' in s for s in ev_fp['extreme_gate']['independent_strong_signals']))

    def test_siku_alone_remains_floor_excluded_not_strong_signal(self):
        # 四库=3（年辰、月戌、时丑），但无任何极值强信号
        chart_siku_only = _make_synthetic_chart(
            '男',
            ['甲辰', '甲戌', '甲寅', '乙丑'],
            ba_overrides={
                'shishang_shengcai_3': False,
                'yin_tou_gan': False,
                'guanyin_both_tou': False,
                'cai_duo_shen_ruo': False,
            },
        )
        ev = BC.evaluate_calibrated_signals(chart_siku_only, ziwei_summary={'qianyi_lucun': True})
        gate = ev['extreme_gate']
        # 仅有 1 条紫微强信号，四库不得计入强信号，因此仍不放行
        self.assertFalse(gate['passed'])
        self.assertEqual(len(gate['independent_strong_signals']), 1)
        self.assertFalse(any('四库' in s for s in gate['independent_strong_signals']))
        self.assertTrue(any('仅托小康底线，不计入极值强信号' in w for w in gate['weak_or_floor_excluded']))


class V53AgeMarriageBoundaryTest(unittest.TestCase):
    """验证命主 <=30 岁触发婚变长期基线护栏，>30 岁不触发。"""

    def test_age_le_30_triggers_guardrail_and_gt_30_does_not(self):
        # 2000 出生，在 2026 年名义年龄 = 26 <= 30 -> 触发
        chart_2000 = bazi_pan.pa_pan('女', 2000, 6, 15, hour=10, minute=0, include_liuyue=False)
        ev_young = BC.evaluate_calibrated_signals(chart_2000, current_year=2026)
        mar_young = ev_young['probabilities']['marriage_instability']
        self.assertIn('age_guardrail', mar_young)
        self.assertEqual(
            mar_young['age_guardrail'],
            '命主偏年轻(≤30岁)：婚变概率为长期基线，严禁机械外推为当前已离婚（优先考虑恋爱磨合/争吵/未婚分支）',
        )
        self.assertIn('(≤30岁仅看长期基线勿硬断已离)', ev_young['prompt_block_compact'])

        # 边界值：恰好 30 岁（1996 出生，2026 年 = 30 岁）-> 触发
        chart_30 = _make_synthetic_chart(
            '男', ['丙子', '甲午', '甲寅', '丙寅'], extra_fields={'meta': {'year': 1996}}
        )
        ev_30 = BC.evaluate_calibrated_signals(chart_30, current_year=2026)
        self.assertIn('age_guardrail', ev_30['probabilities']['marriage_instability'])
        self.assertIn('(≤30岁仅看长期基线勿硬断已离)', ev_30['prompt_block_compact'])

        # 边界值：31 岁（1995 出生，2026 年 = 31 岁）-> 不触发
        chart_31 = _make_synthetic_chart(
            '男', ['乙亥', '壬午', '甲寅', '丙寅'], extra_fields={'meta': {'year': 1995}}
        )
        ev_31 = BC.evaluate_calibrated_signals(chart_31, current_year=2026)
        self.assertNotIn('age_guardrail', ev_31['probabilities']['marriage_instability'])
        self.assertNotIn('(≤30岁仅看长期基线勿硬断已离)', ev_31['prompt_block_compact'])

        # 1993 真实盘，在 2026 年 = 33 岁 > 30 -> 不触发
        chart_1993 = bazi_pan.pa_pan('女', 1993, 12, 26, hour=22, minute=19, include_liuyue=False)
        ev_older = BC.evaluate_calibrated_signals(chart_1993, current_year=2026)
        self.assertNotIn('age_guardrail', ev_older['probabilities']['marriage_instability'])
        self.assertNotIn('(≤30岁仅看长期基线勿硬断已离)', ev_older['prompt_block_compact'])


class V53LifeAnchorsAndDualBranchTest(unittest.TestCase):
    """验证现实起点锚点规范化、零锚点零注入、双模式 Prompt 注入、/api/ai-read 透传与前端控件。"""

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
            'messages': [{'role': 'user', 'content': '请帮我分析事业财运走势与未来两年的机会？'}],
        }

    def test_normalize_and_format_life_anchors(self):
        self.assertEqual(app_mod.normalize_life_anchors(None), {})
        self.assertEqual(app_mod.normalize_life_anchors({}), {})
        self.assertEqual(app_mod.normalize_life_anchors({'education': '   ', 'note': '\n\t  '}), {})
        self.assertEqual(app_mod.format_life_anchors_block({}), '')

        long_note = '<b>准备考公</b>\n计划2027上岸' + ('测试' * 80)
        norm = app_mod.normalize_life_anchors({
            'education': '本科',
            'career_stage': '民企/外企上班族',
            'family_tier': '小康中产',
            'marriage_status': '恋爱中',
            'note': long_note,
            'extra_ignored': 'should_be_ignored',
        })
        self.assertEqual(norm['education'], '本科')
        self.assertEqual(norm['career_stage'], '民企/外企上班族')
        self.assertEqual(norm['family_tier'], '小康中产')
        self.assertEqual(norm['marriage_status'], '恋爱中')
        self.assertNotIn('<b>', norm['note'])
        self.assertNotIn('\n', norm['note'])
        self.assertLessEqual(len(norm['note']), 120)
        self.assertNotIn('extra_ignored', norm)

        block = app_mod.format_life_anchors_block(norm)
        self.assertIn('【命主现实起点锚点（最高优先级基准，用于收敛「同八字不同命」分支）】', block)
        self.assertIn('学历：本科 | 当前职业：民企/外企上班族 | 经济起点：小康中产 | 婚恋现状：恋爱中 | 补充：', block)
        self.assertIn('主概率走向 + 同源风险分支', block)

    def test_prompt_preview_with_and_without_life_anchors_both_modes(self):
        anchors_input = {
            'education': '硕士及以上',
            'career_stage': '体制内/公务员/事业编',
            'family_tier': '小康中产',
            'marriage_status': '单身未婚',
            'note': '目前在基层锻炼，考虑2027遴选',
        }

        for mode in ('compact', 'full'):
            r_omitted = self.client.post(
                '/api/ai-prompt-preview',
                json={**self.base_payload, 'prompt_mode': mode},
            )
            r_empty = self.client.post(
                '/api/ai-prompt-preview',
                json={
                    **self.base_payload,
                    'prompt_mode': mode,
                    'life_anchors': {
                        'education': '',
                        'career_stage': '  ',
                        'family_tier': '',
                        'marriage_status': '',
                        'note': '\n',
                    },
                },
            )
            r_filled = self.client.post(
                '/api/ai-prompt-preview',
                json={**self.base_payload, 'prompt_mode': mode, 'life_anchors': anchors_input},
            )

            self.assertEqual(r_omitted.status_code, 200)
            self.assertEqual(r_empty.status_code, 200)
            self.assertEqual(r_filled.status_code, 200)

            d_omitted = r_omitted.get_json()
            d_empty = r_empty.get_json()
            d_filled = r_filled.get_json()

            # 零锚点洁净性：omitted 与全空 dict 完全等价，零字符注入
            self.assertEqual(d_omitted['life_anchors_used'], {})
            self.assertEqual(d_empty['life_anchors_used'], {})
            self.assertEqual(d_omitted['system_prompt'], d_empty['system_prompt'])
            self.assertNotIn('【命主现实起点锚点', d_omitted['system_prompt'])

            # 填写锚点后：返回 life_anchors_used 并注入高优先级块
            self.assertEqual(d_filled['life_anchors_used'], anchors_input)
            self.assertIn('【命主现实起点锚点（最高优先级基准，用于收敛「同八字不同命」分支）】', d_filled['system_prompt'])
            self.assertIn('学历：硕士及以上 | 当前职业：体制内/公务员/事业编 | 经济起点：小康中产 | 婚恋现状：单身未婚 | 补充：目前在基层锻炼，考虑2027遴选', d_filled['system_prompt'])
            self.assertIn('主概率走向 + 同源风险分支', d_filled['system_prompt'])

            # 确认软降权护栏存在于双模式 Prompt 中
            self.assertIn('极值软降权', d_filled['system_prompt'])
            self.assertIn('非0%硬排', d_filled['system_prompt'])
            self.assertNotIn('封顶否决', d_filled['system_prompt'])
            self.assertNotIn('一律落常规档', d_filled['system_prompt'])

            if mode == 'compact':
                self.assertEqual(d_omitted['metrics']['banned_word_total'], 0)
                self.assertEqual(d_filled['metrics']['banned_word_total'], 0)

    def test_ai_read_passes_life_anchors_to_system_prompt(self):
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
            resp = self.client.post('/api/ai-read', json={
                **self.base_payload,
                'api_key': 'sk-test-v53',
                'prompt_mode': 'compact',
                'life_anchors': {
                    'education': '本科',
                    'career_stage': '创业/老板/经商',
                    'note': '主营跨境电商',
                },
            })
            self.assertEqual(resp.status_code, 200)
            _ = resp.get_data(as_text=True)

        sys_prompt = captured[-1]['messages'][0]['content']
        self.assertIn('【命主现实起点锚点', sys_prompt)
        self.assertIn('学历：本科 | 当前职业：创业/老板/经商 | 补充：主营跨境电商', sys_prompt)
        self.assertIn('主概率走向 + 同源风险分支', sys_prompt)

    def test_index_html_and_app_js_contain_anchor_controls(self):
        page = self.client.get('/')
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)

        for token in (
            'class="anchor-panel"',
            'id="aiAnchorPanel"',
            '🎯 现实起点锚点（可选 · 填了更准）',
            'id="anchorStatusBadge"',
            '未填写',
            'id="anchorEducation"',
            'id="anchorCareerStage"',
            'id="anchorFamilyTier"',
            'id="anchorMarriageStatus"',
            'id="anchorNote"',
            'id="btnClearAnchors"',
            '清空锚点',
            '未指定（盲看）',
            '高中及以下',
            '硕士及以上',
            '体制内/公务员/事业编',
            '创业/老板/经商',
            '偏紧/有负债',
            '富裕殷实',
            '已婚（头婚）',
            '离异/二婚',
        ):
            self.assertIn(token, html, f'index.html 缺少现实起点锚点控件标记: {token}')

        # 默认折叠（不得带 open 属性）
        self.assertNotIn('<details class="anchor-panel" id="aiAnchorPanel" open', html)

        app_js = H.read(os.path.join(H.PROJ, 'static', 'app.js'))
        for token in ('function getLifeAnchors()', 'updateAnchorBadge', 'clearLifeAnchors', 'life_anchors:', 'qianyi_lucun'):
            self.assertIn(token, app_js, f'static/app.js 缺少锚点或迁移禄存逻辑: {token}')


if __name__ == '__main__':
    unittest.main()
