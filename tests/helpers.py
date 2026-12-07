# -*- coding: utf-8 -*-
"""测试共享工具：按包内相对路径定位 spec/、evidence.md、app.py、bazi_pan.py（发布包自包含）。"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, '..'))
if PROJ not in sys.path:
    sys.path.insert(0, PROJ)

import bazi_pan as B  # noqa: E402

KEYS = ['year', 'month', 'day', 'time']
NAMES = ['年柱', '月柱', '日柱', '时柱']


def build_by_pillars(gender, pillars):
    """按四柱字符串（如 ['庚戌','辛巳','辛亥','己丑']）构建并返回 bazi_analysis。"""
    day_gan = pillars[2][0]
    pl = []
    for i, gz in enumerate(pillars):
        d = B._split_gan_zhi_detail(gz, day_gan)
        pl.append({
            'key': KEYS[i], 'name': NAMES[i], 'gan': d['gan'], 'zhi': d['zhi'], 'pillar': gz,
            'gan_wx': d['gan_wx'], 'zhi_wx': d['zhi_wx'],
            'gan_yy': B.GAN_YIN_YANG.get(d['gan'], ''), 'zhi_yy': B.ZHI_YIN_YANG.get(d['zhi'], ''),
            'shi_shen_gan': d['gan_shi_shen'], 'cang_gan_list': d['zhi_hide_gan'],
            'is_day_master': i == 2,
        })
    wx = B._analyze_wuxing(pl)
    rel = B._analyze_relations(pl)
    return B.compute_bazi_analysis(gender, pl, wx, rel, [])


def run_pa_pan(c):
    return B.pa_pan(
        c['gender'], c['y'], c['m'], c['d'],
        hour=c['h'], minute=c['mi'], include_liuyue=False,
    )


def load(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


SPEC_DIR = os.path.join(PROJ, 'spec')
RULES = os.path.join(SPEC_DIR, 'rules.json')
SCHEMA_DOC = os.path.join(SPEC_DIR, 'schema_doc.md')
INSPIRATION_POOL = os.path.join(SPEC_DIR, 'inspiration_pool.json')
CHECKLIST = os.path.join(SPEC_DIR, 'execution_checklist.md')
EVIDENCE = os.path.join(PROJ, 'evidence.md')
GOLD_CHARTS = os.path.join(HERE, 'golden', 'charts.json')
GOLD_EXPECTED = os.path.join(HERE, 'golden', 'expected.json')
GOLD_12CHARTS = os.path.join(HERE, 'golden_12charts.json')
