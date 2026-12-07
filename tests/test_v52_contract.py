# -*- coding: utf-8 -*-
"""V5.2 契约总检：空值语义、缺时辰拦截、12 盘黄金文件、自定义规则全量透传。"""
import unittest

import helpers as H
import app as app_mod


class V52ContractTest(unittest.TestCase):
    def test_golden_12charts_file(self):
        data = H.load(H.GOLD_12CHARTS)
        self.assertEqual(len(data['charts']), 12)
        self.assertEqual(len(data['expected']), 12)
        for c in data['charts']:
            self.assertIn(c['label'], data['expected'])

    def test_checklist_has_hour_known_guard(self):
        cl = H.read(H.CHECKLIST)
        self.assertIn('G-05', cl)
        self.assertIn('缺时辰', cl)

    def test_null_vs_zero_semantics_documented(self):
        doc = H.read(H.SCHEMA_DOC)
        self.assertIn('null', doc.lower())
        self.assertIn('无数据传', doc)
        self.assertIn('不传', doc)

    def test_hour_known_false_blocks_expression(self):
        bs_base = {'gender': '男', 'day_zhi_guanyin': False, 'hour_shishang_cai': True}
        zs_base = {'zw_score': 0.0, 'zw_gl_bc_add': 0}

        # 1) bazi_signals.hour_known=False
        r1 = app_mod.compute_fusion_scores(
            bazi_signals={**bs_base, 'hour_known': False},
            ziwei_signals=zs_base,
        )
        self.assertFalse(r1['hour_known'])
        self.assertEqual(r1['hour_ssc_sub'], 0)
        self.assertEqual(r1['C'], 0)
        self.assertIn('缺时辰强拦截', r1['hour_unknown_warning'])
        self.assertIn('缺时辰强拦截', r1['career_fusion_line'])
        self.assertIn('缺时辰强拦截', r1['compact_career_fusion_line'])

        # 2) ziwei_signals.hour_known=False
        r2 = app_mod.compute_fusion_scores(
            bazi_signals={**bs_base, 'hour_known': True},
            ziwei_signals={**zs_base, 'hour_known': False},
        )
        self.assertFalse(r2['hour_known'])
        self.assertEqual(r2['hour_ssc_sub'], 0)
        self.assertEqual(r2['C'], 0)

        # 3) 对话中声明未知时辰（full 与 compact 两种模式均须生效）
        for phrase in ('不知道时辰', '未知时辰', '不清楚出生时辰', '没有时辰'):
            msgs = [{'role': 'user', 'content': f'老师我{phrase}，请问事业走势如何？'}]
            for mode in ('full', 'compact'):
                bundle = app_mod._build_prompt_bundle(
                    scope='both',
                    bazi_text='',
                    ziwei_context='',
                    rules_text='',
                    bazi_signals=bs_base,
                    ziwei_signals=zs_base,
                    user_messages=msgs,
                    prompt_mode=mode,
                )
                self.assertFalse(bundle['fusion']['hour_known'], f'phrase={phrase} mode={mode}')
                self.assertEqual(bundle['fusion']['hour_ssc_sub'], 0)
                self.assertEqual(bundle['fusion']['C'], 0)
                self.assertIn('缺时辰强拦截', bundle['system_prompt'])
                self.assertIn('禁止做时柱 C 减分与紫微斗数十二宫定盘硬断', bundle['system_prompt'])

        # 4) 仅 assistant 提及「不知道时辰」不误判
        r_ok = app_mod.compute_fusion_scores(
            bazi_signals=bs_base,
            ziwei_signals=zs_base,
            user_messages=[
                {'role': 'assistant', 'content': '如不知道时辰请提前说明'},
                {'role': 'user', 'content': '我知道准确出生时辰，上午10点'},
            ],
        )
        self.assertTrue(r_ok['hour_known'])
        self.assertEqual(r_ok['hour_ssc_sub'], 1)
        self.assertEqual(r_ok['C'], -1)

    def test_hour_known_recovery_and_hypothetical_filter(self):
        bs_base = {'gender': '男', 'day_zhi_guanyin': False, 'hour_shishang_cai': True}
        zs_base = {'zw_score': 0.0, 'zw_gl_bc_add': 0}

        # a) 历史轮次说过不知道时辰，但最新一条 user 消息补齐了准确时辰 -> 恢复为 True，hour_ssc_sub 生效
        r_recovered = app_mod.compute_fusion_scores(
            bazi_signals=bs_base,
            ziwei_signals=zs_base,
            user_messages=[
                {'role': 'user', 'content': '我不知道时辰，先帮我看看'},
                {'role': 'assistant', 'content': '请先核实准确出生时辰'},
                {'role': 'user', 'content': '问清楚了，是22:19，帮我看事业'},
            ],
        )
        self.assertTrue(r_recovered['hour_known'])
        self.assertEqual(r_recovered['hour_ssc_sub'], 1)
        self.assertEqual(r_recovered['C'], -1)
        self.assertEqual(r_recovered['hour_unknown_warning'], '')

        # b) 假设性/能力问句不误触 hour_known=False
        for hyp_q in (
            '如果不知道时辰能算吗',
            '假如不知道时辰会怎样？',
            '要是未知时辰怎么看？',
            '不知道时辰能算吗？',
        ):
            r_hyp = app_mod.compute_fusion_scores(
                bazi_signals=bs_base,
                ziwei_signals=zs_base,
                user_messages=[{'role': 'user', 'content': hyp_q}],
            )
            self.assertTrue(r_hyp['hour_known'], f'假设问句误触缺时辰拦截: {hyp_q}')
            self.assertEqual(r_hyp['hour_ssc_sub'], 1)
            self.assertEqual(r_hyp['C'], -1)

        # c) 最新消息明确声明缺出生时辰 -> 准确触发 hour_known=False 强拦截
        r_decl = app_mod.compute_fusion_scores(
            bazi_signals=bs_base,
            ziwei_signals=zs_base,
            user_messages=[
                {'role': 'user', 'content': '之前记错时间了'},
                {'role': 'user', 'content': '我不知道出生时辰'},
            ],
        )
        self.assertFalse(r_decl['hour_known'])
        self.assertEqual(r_decl['hour_ssc_sub'], 0)
        self.assertEqual(r_decl['C'], 0)
        self.assertIn('缺时辰强拦截', r_decl['hour_unknown_warning'])

    def test_custom_rules_passthrough(self):
        client = app_mod.app.test_client()
        custom_text = '【用户独家铁则A】若财帛见武曲化禄且逢辰戌冲，须额外提醒资金周转节奏。【原样保留TAIL_42】'
        # 1) 增量叠加路径：显式 custom_rules，保留标准清单 [G-01]/[B-06] + 最高优 custom_rules 原文
        resp_overlay = client.post('/api/ai-prompt-preview', json={
            'scope': 'both',
            'prompt_mode': 'compact',
            'bazi_text': '',
            'ziwei_context': '',
            'custom_rules': custom_text,
            'messages': [{'role': 'user', 'content': '请问我哪年结婚？'}],
        })
        self.assertEqual(resp_overlay.status_code, 200)
        d_ov = resp_overlay.get_json()
        self.assertEqual(d_ov['prompt_mode'], 'compact')
        self.assertTrue(d_ov['metrics']['has_custom_rules'])
        self.assertEqual(d_ov['metrics']['custom_rules_mode'], 'overlay')
        self.assertIn('=== 【用户自定义规则（最高优先级，全量生效；与标准规则冲突时以此为准）】 ===', d_ov['system_prompt'])
        self.assertIn(custom_text, d_ov['system_prompt'])
        self.assertIn('[G-01]', d_ov['system_prompt'])
        self.assertIn('[B-06]', d_ov['system_prompt'])

        # 2) 全文替换路径：未传 custom_rules，但 rules_override 替换为自定义全文
        resp_replace = client.post('/api/ai-prompt-preview', json={
            'scope': 'both',
            'prompt_mode': 'compact',
            'bazi_text': '',
            'ziwei_context': '',
            'rules_override': custom_text,
            'messages': [{'role': 'user', 'content': '请问我哪年结婚？'}],
        })
        self.assertEqual(resp_replace.status_code, 200)
        d_rp = resp_replace.get_json()
        self.assertEqual(d_rp['prompt_mode'], 'compact')
        self.assertTrue(d_rp['metrics']['has_custom_rules'])
        self.assertEqual(d_rp['metrics']['custom_rules_mode'], 'replace')
        self.assertEqual(d_rp['metrics']['checklist_chars'], 0)
        self.assertIn('=== 【用户自定义规则（最高优先级，全量生效；全文替换）】 ===', d_rp['system_prompt'])
        self.assertIn(custom_text, d_rp['system_prompt'])
        self.assertNotIn('[G-01]', d_rp['system_prompt'])
        self.assertNotIn('[B-06]', d_rp['system_prompt'])

    def test_schema_doc_aligned_wording(self):
        doc = H.read(H.SCHEMA_DOC)
        self.assertIn('≈3,000 字观测参考', doc)
        self.assertIn('禁用词=0 仅针对', doc)
        self.assertIn('evidence.md', doc)
        self.assertIn('增量叠加最高优', doc)
        self.assertIn('全文替换', doc)


if __name__ == '__main__':
    unittest.main()
