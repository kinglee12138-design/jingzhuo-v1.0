#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""精琢 V1.0 基准评测独立评分脚本（仅标准库，Python 3.9+）。

版权说明：赛事原题与官方答案版权归 HKJFMA 主办方所有，本包不随附官答。
研究者请自行从主办方公开渠道获取历届官方答案，整理为 JSON 后运行本脚本，
对六届封存预测 JSON 独立复核命中率与 p 值。

官答 JSON 格式（两种任选）：
  {"2018": {"1": "B", "2": "A", ..., "40": "C"}, "2019": {...}, ...}
  {"2018": ["B", "A", ..., "C"], ...}   # 列表按题号 1..40 顺序

用法：
  python3 score_benchmark.py --verify-only
      仅校验封存预测 JSON 的 SHA-256（无需官答）。
  python3 score_benchmark.py --answers my_answers.json
      完整评分：逐届 Top-1 / Raw Top-2 命中数、精确二项单边 p 值、
      开发集(2018-2021)与纯未见(2023+2024)汇总、双比例 z 检验。
  python3 score_benchmark.py --answers my_answers.json --check-summary
      在完整评分基础上，与 benchmark_summary.json 记录逐项核对。
  python3 score_benchmark.py --answers my_answers.json --out computed.json
      将计算结果写入 JSON。

口径：Top-1 随机基线 p0=0.25；Raw Top-2（官答在 top1/top2 之一）基线 p0=0.5；
p 值为精确二项分布单边检验 P(X>=k)。跳水(/30)为主办方官方计分，需官方
逐题权重方可重算，本脚本不重算跳水，仅核对命中数与 p 值。
"""
import argparse
import hashlib
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SEALED_DIR = os.path.join(HERE, 'sealed_predictions')
SHA_FILE = os.path.join(HERE, 'SHA256SUMS.txt')
SUMMARY_FILE = os.path.join(HERE, 'benchmark_summary.json')
YEARS = [2018, 2019, 2020, 2021, 2023, 2024]
DEV_YEARS = [2018, 2019, 2020, 2021]
UNSEEN_YEARS = [2023, 2024]


def verify_sha256():
    ok = True
    with open(SHA_FILE, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            expected, rel = line.split(None, 1)
            path = os.path.join(HERE, rel.strip())
            if not os.path.exists(path):
                print(f'[MISSING] {rel}')
                ok = False
                continue
            h = hashlib.sha256()
            with open(path, 'rb') as fp:
                for chunk in iter(lambda: fp.read(65536), b''):
                    h.update(chunk)
            actual = h.hexdigest()
            status = 'OK' if actual == expected else 'MISMATCH'
            if actual != expected:
                ok = False
            print(f'[{status}] {rel}')
    return ok


def load_sealed(year):
    path = os.path.join(SEALED_DIR, f'pred_{year}_official_40.json')
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def load_answers(path):
    with open(path, encoding='utf-8') as f:
        raw = json.load(f)
    answers = {}
    for year in YEARS:
        key = str(year)
        if key not in raw:
            raise SystemExit(f'官答文件缺少年份 {year}')
        entry = raw[key]
        if isinstance(entry, list):
            if len(entry) != 40:
                raise SystemExit(f'{year} 官答列表长度应为 40，实际 {len(entry)}')
            answers[year] = {i + 1: str(a).strip().upper() for i, a in enumerate(entry)}
        elif isinstance(entry, dict):
            answers[year] = {int(q): str(a).strip().upper() for q, a in entry.items()}
            if sorted(answers[year]) != list(range(1, 41)):
                raise SystemExit(f'{year} 官答题号应覆盖 1..40')
        else:
            raise SystemExit(f'{year} 官答格式错误（应为 dict 或 list）')
        for q, a in answers[year].items():
            if a not in ('A', 'B', 'C', 'D'):
                raise SystemExit(f'{year} Q{q} 官答非法: {a!r}')
    return answers


def binom_sf(k, n, p):
    """精确二项分布单边 P(X >= k)。"""
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))


def two_proportion_z(k1, n1, k2, n2):
    p1, p2 = k1 / n1, k2 / n2
    pooled = (k1 + k2) / (n1 + n2)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    z = (p1 - p2) / se
    return z, math.erfc(abs(z) / math.sqrt(2))


def score(answers):
    editions = []
    for year in YEARS:
        sealed = load_sealed(year)
        preds = {p['q']: p for p in sealed['predictions']}
        if sorted(preds) != list(range(1, 41)):
            raise SystemExit(f'{year} 封存预测题号异常')
        t1 = sum(1 for q in range(1, 41) if preds[q]['top1'] == answers[year][q])
        t2 = sum(1 for q in range(1, 41)
                 if answers[year][q] in (preds[q]['top1'], preds[q]['top2']))
        editions.append({
            'year': year,
            'split': 'development_regression' if year in DEV_YEARS else 'pure_unseen_blind',
            'questions': 40,
            'top1_hits': t1, 'top1_rate': t1 / 40, 'top1_p': binom_sf(t1, 40, 0.25),
            'raw_top2_hits': t2, 'raw_top2_rate': t2 / 40,
        })
    dev = [e for e in editions if e['year'] in DEV_YEARS]
    unseen = [e for e in editions if e['year'] in UNSEEN_YEARS]

    def agg(rows):
        n = sum(e['questions'] for e in rows)
        k1 = sum(e['top1_hits'] for e in rows)
        k2 = sum(e['raw_top2_hits'] for e in rows)
        return {
            'questions': n,
            'top1_hits': k1, 'top1_rate': k1 / n, 'top1_p': binom_sf(k1, n, 0.25),
            'raw_top2_hits': k2, 'raw_top2_rate': k2 / n, 'raw_top2_p': binom_sf(k2, n, 0.5),
        }

    dev_agg, unseen_agg, all_agg = agg(dev), agg(unseen), agg(editions)
    z, p = two_proportion_z(dev_agg['top1_hits'], dev_agg['questions'],
                            unseen_agg['top1_hits'], unseen_agg['questions'])
    return {
        'editions': editions,
        'aggregates': {
            'development_160': dev_agg,
            'pure_unseen_80': unseen_agg,
            'all_240_reference': all_agg,
            'dev_vs_unseen_overfit_check': {'z': z, 'two_sided_p': p},
        },
    }


def check_summary(computed):
    with open(SUMMARY_FILE, encoding='utf-8') as f:
        recorded = json.load(f)
    problems = []
    rec_ed = {e['year']: e for e in recorded['editions']}
    for e in computed['editions']:
        r = rec_ed[e['year']]
        for field in ('top1_hits', 'raw_top2_hits'):
            if e[field] != r[field]:
                problems.append(f"{e['year']} {field}: 计算 {e[field]} ≠ 记录 {r[field]}")
        if abs(e['top1_p'] - r['top1_p']) > max(1e-6 * r['top1_p'], 1e-12):
            problems.append(f"{e['year']} top1_p: 计算 {e['top1_p']:.6g} ≠ 记录 {r['top1_p']:.6g}")
    for name, c in computed['aggregates'].items():
        r = recorded['aggregates'].get(name)
        if r is None:
            continue
        for field in ('top1_hits', 'raw_top2_hits', 'questions'):
            if field in c and field in r and c[field] != r[field]:
                problems.append(f'{name} {field}: 计算 {c[field]} ≠ 记录 {r[field]}')
        for field in ('top1_p', 'raw_top2_p'):
            if field in c and field in r and abs(c[field] - r[field]) > max(1e-6 * r[field], 1e-15):
                problems.append(f'{name} {field}: 计算 {c[field]:.6g} ≠ 记录 {r[field]:.6g}')
    if problems:
        print('\n[CHECK-SUMMARY] 发现不一致（以封存预测+官答重算为准）：')
        for p in problems:
            print('  -', p)
        return False
    print('\n[CHECK-SUMMARY] 计算结果与 benchmark_summary.json 记录一致 ✔')
    return True


def main():
    ap = argparse.ArgumentParser(description='精琢 V1.0 六届封存预测独立评分')
    ap.add_argument('--answers', help='研究者自备官答 JSON（格式见脚本 docstring）')
    ap.add_argument('--verify-only', action='store_true', help='仅校验 SHA-256')
    ap.add_argument('--check-summary', action='store_true', help='与 benchmark_summary.json 核对')
    ap.add_argument('--out', help='将计算结果写入 JSON 文件')
    args = ap.parse_args()

    print('== SHA-256 完整性校验 ==')
    sha_ok = verify_sha256()
    if not sha_ok:
        print('封存文件哈希校验失败：请勿使用被篡改的封存件。')
        sys.exit(2)
    if args.verify_only or not args.answers:
        if not args.answers:
            print('\n未提供 --answers：仅完成哈希校验。完整评分请自备官答 JSON（见 docstring）。')
        return

    answers = load_answers(args.answers)
    computed = score(answers)
    print('\n== 逐届成绩（Top-1 基线 0.25；Raw Top-2 基线 0.5；精确二项单边 p）==')
    for e in computed['editions']:
        print(f"{e['year']} [{e['split']}] Top1 {e['top1_hits']}/40 ({e['top1_rate']:.1%}) "
              f"p={e['top1_p']:.4g} | RawTop2 {e['raw_top2_hits']}/40 ({e['raw_top2_rate']:.1%})")
    print('\n== 汇总 ==')
    for name, a in computed['aggregates'].items():
        if 'top1_hits' in a:
            print(f"{name}: Top1 {a['top1_hits']}/{a['questions']} ({a['top1_rate']:.2%}) "
                  f"p={a['top1_p']:.4g} | RawTop2 {a['raw_top2_hits']}/{a['questions']} "
                  f"({a['raw_top2_rate']:.2%}) p={a['raw_top2_p']:.4g}")
        else:
            print(f"{name}: z={a['z']:.4f} two-sided p={a['two_sided_p']:.4f}")

    ok = True
    if args.check_summary:
        ok = check_summary(computed)
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as f:
            json.dump(computed, f, ensure_ascii=False, indent=2)
        print(f'\n计算结果已写入 {args.out}')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()