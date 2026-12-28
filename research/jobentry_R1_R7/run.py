"""按 PREREG.md 检验七种断法。在项目根目录运行：python3 jz_clean_v1/explore_jobentry/run.py"""
import collections, datetime, json, math, random, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'aiXIANGFA/jingzhuo-v1-desktop/app'))
sys.dont_write_bytecode = True
from bazi_calibration import compute_s56max_strength, get_shi_shen, get_zhi_main_shi_shen

GAN, ZHI = '甲乙丙丁戊己庚辛壬癸', '子丑寅卯辰巳午未申酉戌亥'
JIAZI = [GAN[i % 10] + ZHI[i % 12] for i in range(60)]
YIN, BI = {'正印', '偏印'}, {'比肩', '劫财'}
GUAN, CAI, SHI = {'正官', '七杀'}, {'正财', '偏财'}, {'食神', '伤官'}
CHONG = {ZHI[i] + ZHI[(i + 6) % 12] for i in range(12)}
HE = {ZHI[i] + ZHI[(1 - i) % 12] for i in range(12)}
RULES = ['R1身弱逢帮身', 'R2官星年', 'R3印星年', 'R4官印相见', 'R5整套组合', 'R6月柱引动', 'R7喜用年']
OUTCOMES = {'job_start': ('入职', 18, 35), 'promo': ('升职', 22, 50), 'exam_success': ('考上', 16, 35)}


def dayun_start_year(rec):
    by, age = rec['birth_year'], rec['start_age']
    try:
        born = datetime.date.fromisoformat(rec['ziwei'][0])
        return (born + datetime.timedelta(days=age * 365.2425)).year
    except (TypeError, ValueError, IndexError):
        return by + round(age)


def features(rec):
    """返回 {规则: 命中的公历年份集合}。"""
    p, by = rec['pillars'], rec['birth_year']
    d = p[2][0]
    ss = lambda g: get_shi_shen(d, g)
    ssz = lambda z: get_zhi_main_shi_shen(d, z)
    weak = compute_s56max_strength(p) <= 0
    natal = [ss(p[i][0]) for i in (0, 1, 3)]
    forward = (GAN.index(p[0][0]) % 2 == 0) == (rec['gender'] == '男')
    m, start = JIAZI.index(p[1]), dayun_start_year(rec)
    like = YIN | BI if weak else CAI | GUAN | SHI
    out = {r: set() for r in RULES}
    for y in range(by + 16, min(2024, by + 50) + 1):
        g, z = JIAZI[(y - 4) % 60]
        k = 0 if y < start else (y - start) // 10 + 1
        dg, dz = JIAZI[(m + (k if forward else -k)) % 60]
        pair = {ss(g), ssz(z)}
        heads = natal + [ss(dg)]
        helped = bool(pair & (YIN | BI))
        flags = [
            weak and helped,
            bool(pair & GUAN),
            bool(pair & YIN),
            bool((pair & GUAN and set(heads) & YIN) or (pair & YIN and set(heads) & GUAN)),
            weak and helped and bool(set(natal) & GUAN) and bool({ss(dg), ssz(dz)} & (YIN | BI)),
            (z + p[1][1]) in CHONG or (z + p[1][1]) in HE,
            ss(g) in like and ssz(z) in like,
        ]
        for r, f in zip(RULES, flags):
            if f:
                out[r].add(y)
    return out


def pois_cdf(k, mu):
    term = total = math.exp(-mu)
    for i in range(1, k + 1):
        term *= mu / i
        total += term
    return min(total, 1.0)


def pois_p2(o, e):
    lo = pois_cdf(o, e)
    hi = 1 - (pois_cdf(o - 1, e) if o else 0.0)
    return min(1.0, 2 * min(lo, hi))


def byar(o, e):
    lo = o * (1 - 1 / (9 * o) - 1.96 / (3 * math.sqrt(o))) ** 3 / e if o else 0.0
    hi = (o + 1) * (1 - 1 / (9 * (o + 1)) + 1.96 / (3 * math.sqrt(o + 1))) ** 3 / e
    return lo, hi


def bh(ps):
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    q, best = [1.0] * len(ps), 1.0
    for rank in range(len(ps), 0, -1):
        i = order[rank - 1]
        best = min(best, ps[i] * len(ps) / rank)
        q[i] = best
    return q


def main(n_swap=500):
    raw = {x['pid']: x for x in json.load(open(ROOT / 'jz_clean_v1/core_corpus_raw.json'))}
    labels = json.load(open(ROOT / 'jz_clean_v1/full_run/all_2075_labels.json'))
    events = collections.defaultdict(lambda: collections.defaultdict(set))
    for rec in labels:
        for e in rec['events']:
            if e.get('subject') == 'self' and e.get('year_precision') == 'exact' and e.get('year'):
                events[rec['pid']][e['cat']].add(e['year'])
    usable = {pid: r for pid, r in raw.items()
              if r.get('birth_year') and r.get('gender') in ('男', '女') and r.get('pillars')
              and len(r['pillars']) == 4 and all(x in JIAZI for x in r['pillars']) and r.get('start_age') is not None}
    feats = {pid: features(r) for pid, r in usable.items()}
    groups = collections.defaultdict(list)
    for pid, r in usable.items():
        groups[(r['gender'], r['birth_year'])].append(pid)

    rng = random.Random(20261227)
    swaps = []
    for _ in range(n_swap):
        m = {}
        for ids in groups.values():
            donors = ids[:]
            rng.shuffle(donors)
            m.update(zip(ids, donors))
        swaps.append(m)

    results = []
    for cat, (label, lo, hi) in OUTCOMES.items():
        rows = []  # (pid, year, cell, hit)
        for pid, r in usable.items():
            by = r['birth_year']
            span = range(by + lo, min(2024, by + hi) + 1)
            if not any(y in events[pid][cat] for y in span):
                continue
            for y in span:
                rows.append((pid, y, (y - by, by // 10), int(y in events[pid][cat])))
        num, den = collections.Counter(), collections.Counter()
        for _, _, cell, hit in rows:
            num[cell] += hit
            den[cell] += 1
        rate = {c: num[c] / den[c] for c in den}
        people = len({row[0] for row in rows})
        base = sum(row[3] for row in rows) / len(rows)

        for rule in RULES:
            def oe(mapping=None, source=None):
                o, e, n = 0, 0.0, 0
                for pid, y, cell, hit in rows:
                    if source and usable[pid]['primary'] != source:
                        continue
                    chart = mapping[pid] if mapping else pid
                    if y in feats[chart][rule]:
                        o += hit
                        e += rate[cell]
                        n += 1
                return o, e, n

            o, e, n = oe()
            ratio = o / e if e else float('nan')
            null = []
            for m in swaps:
                so, se, _ = oe(m)
                null.append(so / se if se else 0.0)
            bysrc = {}
            for s in ('k693', 'tkl', 'pdf'):
                so, se, _ = oe(source=s)
                bysrc[s] = (round(so / se, 2) if se else None, so)
            results.append(dict(
                outcome=label, rule=rule, people=people, person_years=len(rows), base=base,
                cover=n / len(rows), n=n, o=o, e=e, ratio=ratio, ci=byar(o, e), p=pois_p2(o, e),
                usual=e / n if n else 0, seen=o / n if n else 0,
                swap_mean=sum(null) / len(null), swap_p=(1 + sum(x >= ratio for x in null)) / (1 + len(null)),
                bysrc=bysrc))
    for r, q in zip(results, bh([r['p'] for r in results])):
        r['q'] = q
        r['passed'] = q <= 0.05 and r['swap_p'] <= 0.05 and sum((v[0] or 0) > 1 for v in r['bysrc'].values()) >= 2
    return results


if __name__ == '__main__':
    res = main()
    lines = ['# 结果', '',
             '| 结局 | 断法 | 人数 | 占多少年份 | 平常 | 撞上时 | 实际/应有 [95%] | p | q | 换盘均值 | 换盘 p | 693 | 铁口箓 | PDF | 过线 |',
             '|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|']
    for r in res:
        src = ' | '.join(f"{v[0]} ({v[1]})" for v in r['bysrc'].values())
        lines.append(
            f"| {r['outcome']} | {r['rule']} | {r['people']} | {r['cover']:.0%} | {r['usual']:.1%} | {r['seen']:.1%} | "
            f"{r['ratio']:.2f} [{r['ci'][0]:.2f}, {r['ci'][1]:.2f}] | {r['p']:.3f} | {r['q']:.3f} | {r['swap_mean']:.2f} | "
            f"{r['swap_p']:.3f} | {src} | {'是' if r['passed'] else ''} |")
    out = Path(__file__).with_name('results.md')
    out.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines))
