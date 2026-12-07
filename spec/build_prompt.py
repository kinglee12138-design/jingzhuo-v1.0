#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
从单一规则真源 spec/rules.json 生成两份产物，并提供无依赖 Python 接口供 app.py 直接调用：
- spec/execution_checklist.md   给模型读的极简执行清单（无统计/无口号）
- evidence.md                   给人查的证据归档（含倍率/p值，不进模型上下文）
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

SPEC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SPEC_DIR, '..'))
RULES_PATH = os.path.join(SPEC_DIR, 'rules.json')
CHECKLIST_PATH = os.path.join(SPEC_DIR, 'execution_checklist.md')
EVIDENCE_PATH = os.path.join(PROJECT_ROOT, 'evidence.md')

BANNED_WORDS = ('严禁', '铁律', '真金')
STAT_PATTERN = re.compile(r'\d+(?:\.\d+)?\s*[x×](?![0-9A-Za-z])|p\s*[=<>]|O/E|CI|留出集')
REQUIRED_RULE_FIELDS = (
    'id', 'track', 'tier', 'title', 'trigger', 'verdict', 'exceptions', 'evidence',
)

_REGISTRY_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}


def load_registry(path: Optional[str] = None) -> Dict[str, Any]:
    """加载 spec/rules.json，按文件 mtime 做轻量缓存以兼顾性能与热更新。"""
    target = os.path.abspath(path or RULES_PATH)
    mtime = os.path.getmtime(target)
    cached = _REGISTRY_CACHE.get(target)
    if cached and cached[0] == mtime:
        return cached[1]
    with open(target, 'r', encoding='utf-8') as f:
        data = json.load(f)
    _REGISTRY_CACHE[target] = (mtime, data)
    return data


def validate_registry(data: Any) -> List[str]:
    """零依赖手写校验：检查 tracks、必填字段、id 唯一性、tier/track 合法性与类型。"""
    errors: List[str] = []
    if not isinstance(data, dict):
        return ['registry 顶层必须为 dict']

    tracks = data.get('tracks')
    if not isinstance(tracks, list) or not tracks:
        errors.append('tracks 必须为非空列表')
        valid_tracks = set()
    else:
        valid_tracks = set()
        for idx, t in enumerate(tracks):
            if not isinstance(t, dict) or not t.get('key') or not t.get('name'):
                errors.append(f'tracks[{idx}] 缺少 key 或 name')
                continue
            key = str(t['key'])
            if key in valid_tracks:
                errors.append(f'tracks 存在重复 key: {key}')
            valid_tracks.add(key)

    rules = data.get('rules')
    if not isinstance(rules, list) or not rules:
        errors.append('rules 必须为非空列表')
        return errors

    seen_ids = set()
    for idx, r in enumerate(rules):
        if not isinstance(r, dict):
            errors.append(f'rules[{idx}] 必须为 dict')
            continue
        rid = r.get('id')
        tag = rid if isinstance(rid, str) and rid else f'rules[{idx}]'
        missing = [k for k in REQUIRED_RULE_FIELDS if k not in r]
        if missing:
            errors.append(f'{tag} 缺少必填字段: {missing}')
        if not isinstance(rid, str) or not rid.strip():
            errors.append(f'{tag} id 必须为非空字符串')
        elif rid in seen_ids:
            errors.append(f'重复的规则 id: {rid}')
        else:
            seen_ids.add(rid)

        tier = r.get('tier')
        if isinstance(tier, bool) or tier not in (0, 1, 2):
            errors.append(f'{tag} tier 非法: {tier!r}（仅允许 0/1/2）')

        track = r.get('track')
        if valid_tracks and track not in valid_tracks:
            errors.append(f'{tag} track 非法: {track!r}')

        title = r.get('title')
        if not isinstance(title, str) or not title.strip():
            errors.append(f'{tag} title 必须为非空字符串')

        for list_field in ('trigger', 'exceptions'):
            val = r.get(list_field)
            if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
                errors.append(f'{tag} {list_field} 必须为字符串列表')

        for str_field in ('verdict', 'evidence'):
            val = r.get(str_field)
            if not isinstance(val, str):
                errors.append(f'{tag} {str_field} 必须为字符串')

    return errors


def _format_rule_line(r: Dict[str, Any]) -> str:
    trig = '、'.join(r['trigger']) if r.get('trigger') else '—'
    line = f"- [{r['id']}] {r['title']}：{trig} → {r['verdict']}"
    if r.get('exceptions'):
        line += '（例外/护栏：' + '；'.join(r['exceptions']) + '）'
    return line


def render_checklist(
    data: Optional[Dict[str, Any]] = None,
    tracks: Optional[Iterable[str]] = None,
) -> str:
    """
    渲染给模型读的极简执行清单：
    - tracks=None：渲染全部轨道（约 4.8k 字）。
    - tracks 指定列表：渲染「输出格式」+「全局硬约束(含 G-01~G-05)」+ 指定轨道 +「打假黑名单(B-01~B-22)」。
    """
    if data is None:
        data = load_registry()

    track_defs = data['tracks']
    rules = data['rules']

    allowed_tracks = None
    if tracks is not None:
        allowed_tracks = {str(k) for k in tracks if k} | {'global'}

    out: List[str] = [
        '# V5.2 执行清单（给模型读；只有规则，不含统计与口号）',
        '',
        '## 输出格式（理性守底 + 灵感留位）',
        '1) 硬底盘结论：只讲已核实的硬信号、相互冲突与把握度；信息不足时不硬断。',
        '2) 象法与灵感参考：可给全局取象或直觉判断，但必须标明「象法直觉，不计硬分」。',
        '',
    ]

    for t in track_defs:
        tkey = t['key']
        if tkey == 'blacklist':
            continue
        if allowed_tracks is not None and tkey not in allowed_tracks:
            continue
        rs1 = [r for r in rules if r['track'] == tkey and r['tier'] == 1]
        rs2 = [r for r in rules if r['track'] == tkey and r['tier'] == 2]
        if not rs1 and not rs2:
            continue
        out.append(f"## {t['name']}")
        for r in rs1:
            out.append(_format_rule_line(r))
        if rs2:
            out.append('弱参考（仅提示，不计硬分）：')
            for r in rs2:
                out.append(f"- [{r['id']}] {r['title']}：{r['verdict']}")
        out.append('')

    out.append('## 打假黑名单（禁止使用；用了会拉低准度）')
    for r in [x for x in rules if x['tier'] == 0]:
        out.append(f"- [{r['id']}] 禁止：{r['title']}")
    out.append('')
    return '\n'.join(out)


def render_evidence(data: Optional[Dict[str, Any]] = None) -> str:
    """渲染给人查阅的证据归档（含倍率/p值，不进模型上下文）。"""
    if data is None:
        data = load_registry()

    rules = data['rules']
    out: List[str] = [
        '# V5.2 证据归档（仅人查，不进模型上下文）',
        '',
        '> 由 spec/rules.json 生成；含倍率/p值与分级依据。',
        '',
    ]
    for r in rules:
        out.append(f"## [{r['id']}] {r['title']}（tier {r['tier']}，{r['track']}）")
        out.append(f"- 触发：{'、'.join(r['trigger']) or '—'}")
        out.append(f"- 断语：{r['verdict']}")
        if r.get('exceptions'):
            out.append(f"- 例外/护栏：{'；'.join(r['exceptions'])}")
        if r.get('output'):
            out.append(f"- 输出标记：{r['output']}")
        if r.get('evidence'):
            out.append(f"- 证据：{r['evidence']}")
        out.append('')
    return '\n'.join(out)


def scan_text(text: str) -> Tuple[Dict[str, int], List[str]]:
    """扫描禁用词与统计残留，返回 (banned_hits_dict, stat_hits_list)。"""
    banned_hits = {w: text.count(w) for w in BANNED_WORDS if text.count(w)}
    stat_hits = STAT_PATTERN.findall(text)
    return banned_hits, stat_hits


def main() -> None:
    data = load_registry()
    errors = validate_registry(data)
    if errors:
        for err in errors:
            print(f'[SCHEMA ERROR] {err}')
        raise SystemExit(1)

    checklist = render_checklist(data)
    evidence = render_evidence(data)

    with open(CHECKLIST_PATH, 'w', encoding='utf-8') as f:
        f.write(checklist)
    with open(EVIDENCE_PATH, 'w', encoding='utf-8') as f:
        f.write(evidence)

    banned_hits, stat_hits = scan_text(checklist)
    ev_banned, ev_stats = scan_text(evidence)
    print(f'[execution_checklist] chars={len(checklist)} banned={banned_hits or 0} stat_hits={len(stat_hits)}')
    print(f'[evidence] chars={len(evidence)} banned={ev_banned or 0} stat_hits={len(ev_stats)}')

    tier1_missing = [r['id'] for r in data['rules'] if r['tier'] == 1 and f"[{r['id']}]" not in checklist]
    tier0_missing = [r['id'] for r in data['rules'] if r['tier'] == 0 and f"[{r['id']}]" not in checklist]
    if banned_hits or stat_hits or tier1_missing or tier0_missing:
        raise SystemExit(
            f'FAIL: banned={banned_hits}, stats={stat_hits}, '
            f'tier1_missing={tier1_missing}, tier0_missing={tier0_missing}'
        )
    print(f'OK: rules={len(data["rules"])} checklist={CHECKLIST_PATH} evidence={EVIDENCE_PATH}')


if __name__ == '__main__':
    main()
