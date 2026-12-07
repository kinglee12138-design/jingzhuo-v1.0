# -*- coding: utf-8 -*-
"""正式规则注册表 spec/rules.json、spec/build_prompt.py 与 evidence.md 完整性校验。"""
import re
import unittest

import helpers as H
from spec import build_prompt as BP

BANNED = ['严禁', '铁律', '真金']
STAT = re.compile(r'\d+(?:\.\d+)?\s*[x×](?![0-9A-Za-z])|p\s*[=<>]|O/E|CI|留出集')


class RuleRegistryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = BP.load_registry()
        cls.rules = cls.data['rules']
        cls.checklist = H.read(H.CHECKLIST)
        cls.evidence = H.read(H.EVIDENCE)
        cls.tracks = {t['key'] for t in cls.data['tracks']}

    def test_validate_registry_passes_and_catches_errors(self):
        self.assertEqual(BP.validate_registry(self.data), [])
        bad = {
            'tracks': [{'key': 'global', 'name': '全局'}],
            'rules': [{'id': 'X-1', 'track': 'unknown', 'tier': 9, 'title': ''}],
        }
        errs = BP.validate_registry(bad)
        self.assertGreaterEqual(len(errs), 3)

    def test_required_fields_and_unique_ids(self):
        req = {'id', 'track', 'tier', 'title', 'trigger', 'verdict', 'exceptions', 'evidence', 'status'}
        ids = set()
        for r in self.rules:
            self.assertTrue(req <= set(r), f"{r.get('id')} 缺字段: {req - set(r)}")
            self.assertNotIn(r['id'], ids, f"重复 id {r['id']}")
            ids.add(r['id'])
            self.assertIn(r['tier'], (0, 1, 2), f"{r['id']} tier 非法")
            self.assertIn(r['track'], self.tracks, f"{r['id']} track 非法")
            self.assertTrue(r['title'].strip(), f"{r['id']} 空标题")
        self.assertEqual(len(self.rules), 77)

    def test_tier1_coverage_in_checklist(self):
        ids = [r['id'] for r in self.rules if r['tier'] == 1]
        missing = [i for i in ids if f'[{i}]' not in self.checklist]
        self.assertEqual(missing, [], f'执行清单漏掉 tier-1 规则: {missing}')

    def test_blacklist_preserved_in_checklist(self):
        ids = [r['id'] for r in self.rules if r['tier'] == 0]
        missing = [i for i in ids if f'[{i}]' not in self.checklist]
        self.assertEqual(missing, [], f'执行清单漏掉黑名单(否定约束必须保留): {missing}')

    def test_tier1_in_evidence(self):
        ids = [r['id'] for r in self.rules if r['tier'] == 1]
        missing = [i for i in ids if f'[{i}]' not in self.evidence]
        self.assertEqual(missing, [], f'证据归档漏掉 tier-1: {missing}')

    def test_checklist_has_no_banned_words(self):
        for w in BANNED:
            self.assertEqual(self.checklist.count(w), 0, f'执行清单出现禁用词: {w}')

    def test_checklist_has_no_stats(self):
        hits = STAT.findall(self.checklist)
        self.assertEqual(hits, [], f'执行清单残留统计/倍率: {hits}')

    def test_narrowed_fourpillar_ban(self):
        self.assertIn('[B-06]', self.checklist)
        b06 = next(r for r in self.rules if r['id'] == 'B-06')
        self.assertIn('四柱带宫', b06['title'])
        self.assertIn('男命地盘', b06['title'])
        self.assertIn('±2', b06['title'])

    def test_render_checklist_subset_tracks(self):
        sub = BP.render_checklist(self.data, tracks=['hunshi', 'shouhun'])
        self.assertLessEqual(len(sub), 3000)
        for gid in ('G-01', 'G-02', 'G-03', 'G-04', 'G-05'):
            self.assertIn(f'[{gid}]', sub)
        for bid in ('B-01', 'B-06', 'B-22'):
            self.assertIn(f'[{bid}]', sub)
        self.assertIn('[H-03]', sub)
        self.assertIn('[M-03]', sub)
        self.assertNotIn('[S-02]', sub)
        self.assertNotIn('[C-03]', sub)
        banned, stats = BP.scan_text(sub)
        self.assertEqual(banned, {})
        self.assertEqual(stats, [])


if __name__ == '__main__':
    unittest.main()
