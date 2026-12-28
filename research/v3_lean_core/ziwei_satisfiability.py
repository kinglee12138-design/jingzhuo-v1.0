"""Finite enumeration of structural predicates. No dates, outcomes or real charts."""
from collections import Counter
from pathlib import Path
from types import MappingProxyType
import json

if __package__:
    from .config_versions import BRANCHES, STEMS, ZW_BOOK, ZW_PROJECT, ZwConfig, fire_bell
else:
    from config_versions import BRANCHES, STEMS, ZW_BOOK, ZW_PROJECT, ZwConfig, fire_bell

# Index zero is 子 for palaces and 子时 for hours, 甲子 for years.
# 卷二 30–39 gives the Na Yin pairs in sexagenary order. Typos in position
# labels at 35/37 are handled by indexing the linearly ordered pairs.
NAYIN = "金火木土金" "火水土金木" "水土火木水" "金火木土金" "火水土金木" "水土火木水"
BUREAU = MappingProxyType(dict(水=2, 木=3, 金=4, 土=5, 火=6))
CYCLE = tuple(STEMS[i % 10] + BRANCHES[i % 12] for i in range(60))
LU = "寅卯巳午巳午申酉亥子"
HORSE = "寅亥申巳"   # year branch % 4
# 卷二 521–571. Only 庙 or 旺 qualifies under the strict interpretation.
TAN_RANK = "旺庙平利庙陷旺庙平利庙陷"
FIRE_RANK = "陷得庙利陷得庙利陷得庙利"
# 卷二 43–44. 紫微系逆排，天府系顺排。
ZI_OFFSETS = MappingProxyType(dict(紫微=0, 天机=-1, 太阳=-3, 武曲=-4, 天同=-5, 廉贞=-8))
FU_OFFSETS = MappingProxyType(dict(天府=0, 太阴=1, 贪狼=2, 巨门=3, 天相=4, 天梁=5, 七杀=6, 破军=10))
RULES = MappingProxyType({
    "财荫夹印": "相在命或田宅，武曲、天梁分夹天相（卷一 804）",
    "财印夹禄": "禄存在命或财帛，天梁、天相分夹禄存（卷一 819）",
    "荫印拱身": "先查必需条件身临田宅（卷一 807）",
    "金舆扶驾": "紫微在命，太阳、太阴分夹紫微（卷一 839）",
    "马头带剑": "天马与擎羊同宫，不加午宫条件（卷一 822）",
    "贪火相逢": "贪狼和火星同守命宫，二星都在庙或旺（卷一 829）",
})
CONTROLS = MappingProxyType({
    "贪火同命": "撤掉庙旺限制，仍要求贪狼和火星同守命宫",
    "昌曲夹命": "文昌、文曲分夹命宫（卷三 432，卷二 48–52）",
    "紫府同宫": "紫微与天府同宫（卷二 452–454）",
})


def _int(x, minimum, maximum):
    if type(x) is not int or not minimum <= x <= maximum:
        raise ValueError(f"参数 {x!r} 超出 {minimum}..{maximum} 的整数定义域")


def bureau(year_index, ming):
    _int(year_index, 0, 59)
    _int(ming, 0, 11)
    tiger = (2 * (year_index % 5 + 1)) % 10
    stem = (tiger + (ming - 2) % 12) % 10
    pair = CYCLE.index(STEMS[stem] + BRANCHES[ming]) // 2
    return BUREAU[NAYIN[pair]]


def ziwei(day, ju):
    """Kiro §12 alternative to a lookup table."""
    _int(day, 1, 30)
    _int(ju, 2, 6)
    borrow = (-day) % ju
    first = 2 + (day + borrow) // ju - 1
    return (first - borrow if borrow % 2 else first + borrow) % 12


def principal_stars(z):
    _int(z, 0, 11)
    stars = {s: (z + n) % 12 for s, n in ZI_OFFSETS.items()}
    stars.update({s: (4 - z + n) % 12 for s, n in FU_OFFSETS.items()})
    return stars


def _anchors(year, month, hour, cfg):
    ming = (month + 1 - hour) % 12
    fire, bell = fire_bell(BRANCHES[year % 12], BRANCHES[hour], cfg)
    lu = BRANCHES.index(LU[year % 10])
    return {
        "命宫": ming, "身宫": (month + 1 + hour) % 12,
        "田宅": (ming - 9) % 12, "财帛": (ming - 4) % 12,
        "天马": BRANCHES.index(HORSE[year % 4]), "禄存": lu, "擎羊": (lu + 1) % 12,
        "火星": BRANCHES.index(fire), "铃星": BRANCHES.index(bell),
        "文昌": (10 - hour) % 12, "文曲": (4 + hour) % 12,
    }


def place_chart(year, month, day, hour, config=ZW_BOOK):
    """A nominal lunar input, after handling intercalary months outside this model."""
    _int(year, 0, 59)
    _int(month, 1, 12)
    _int(hour, 0, 11)
    positions = _anchors(year, month, hour, config)
    z = ziwei(day, bureau(year, positions["命宫"]))
    return {**positions, **principal_stars(z)}


def flank(center, one, other):
    return {(center - 1) % 12, (center + 1) % 12} == {one, other}


def evaluate(p):
    """Use exact predicates or necessary conditions; see RULES/CONTROLS."""
    m = p["命宫"]
    tf = p["贪狼"] == p["火星"] == m
    return {
        "财荫夹印": (p["天相"] in (m, p["田宅"]) and flank(p["天相"], p["武曲"], p["天梁"])),
        "财印夹禄": (p["禄存"] in (m, p["财帛"]) and flank(p["禄存"], p["天梁"], p["天相"])),
        "荫印拱身": p["身宫"] == p["田宅"],
        "金舆扶驾": p["紫微"] == m and flank(m, p["太阳"], p["太阴"]),
        "马头带剑": p["天马"] == p["擎羊"],
        "贪火相逢": tf and TAN_RANK[m] in "庙旺" and FIRE_RANK[m] in "庙旺",
        "贪火同命": tf,
        "昌曲夹命": flank(m, p["文昌"], p["文曲"]),
        "紫府同宫": p["紫微"] == p["天府"],
    }


def enumerate_patterns(config: ZwConfig = ZW_BOOK):
    """Visit all 259,200 tuples, retaining a replayable witness for each SAT row."""
    counts = Counter({rule: 0 for rule in (*RULES, *CONTROLS)})
    witness = {}
    by_ju = {ju: [principal_stars(ziwei(d, ju)) for d in range(1, 31)] for ju in range(2, 7)}
    total = 0
    for year in range(60):
        for month in range(1, 13):
            for hour in range(12):
                base = _anchors(year, month, hour, config)
                ju = bureau(year, base["命宫"])
                for day, main in enumerate(by_ju[ju], 1):
                    total += 1
                    p = {**base, **main}
                    for key, passed in evaluate(p).items():
                        if not passed:
                            continue
                        counts[key] += 1
                        if key not in witness:
                            witness[key] = {
                                "year": year, "month": month, "day": day, "hour": hour,
                                "ganzhi": CYCLE[year], "bureau": ju,
                                "positions": {s: BRANCHES[v] for s, v in p.items()},
                            }
    return {"version": config.version, "huoling_by_hour": config.huoling_by_hour,
            "ren_ke": config.ren_ke, "n": total, "counts": dict(counts), "witnesses": witness,
            "unsat": [r for r in RULES if counts[r] == 0]}


def _witness(r, name):
    w = r["witnesses"].get(name)
    if w is None:
        return "—"
    return f"{w['ganzhi']}年 {w['month']}月{w['day']}日 {BRANCHES[w['hour']]}时"


def render(book, project):
    lines = [
        "# 紫微格局的有限域可满足性检查",
        "",
        f"全书版 {book['version']} 检出 {len(book['unsat'])} 个零解条件。"
        f"项目差异版 {project['version']} 检出 {len(project['unsat'])} 个。"
        "比较两版只替换壬年化科、火铃顺数时支两个开关。本表格局不涉及化科。",
        "",
        "每版枚举 60 个干支年 × 12 个处理过闰月的月号 × 30 个日号 × 12 个时支，"
        f"共 {book['n']:,} 组输入。性别不在这六个必要条件中。包括小月不存在的三十日，"
        "所以零解可以排除历法子集中的命中，非零只表示结构有解。计数不可用作人群概率。",
        "",
        "| 格局或对照 | 所验条件 | 全书命中 | 项目差异版命中 | 项目差异版首个结构见证 |",
        "|---|---|---:|---:|---|",
    ]
    for r, explanation in {**RULES, **CONTROLS}.items():
        label = ("对照 · " if r in CONTROLS else "") + r
        lines.append(f"| {label} | {explanation} | {book['counts'][r]} | "
                     f"{project['counts'][r]} | {_witness(project, r)} |")
    lines += [
        "",
        "## 零解的几何原因",
        "",
        "1. 天相的两邻是巨门和天梁。武曲与巨门相差奇数宫，不可能占同一宫，故不能与天梁分夹天相。",
        "2. 天梁与天相相邻。夹同一禄存须相隔两宫。",
        "3. 身宫减命宫等于两倍时支序号，恒为偶数。田宅与命相差三宫，身临田宅已不可能。"
        "这一步排除了整项，无须假定拱冲与空亡的解释。",
        "4. 太阳在紫微逆三宫，无法占其邻宫。",
        "5. 天马只在寅申巳亥，擎羊为禄存顺一宫，年干十种位置与天马无交集。",
        "6. 按卷二总表，贪狼、火星同时为庙或旺只有午、戌。"
        "按年支安火只到丑、寅、卯、酉。改变火铃时支规则或去掉庙旺限制就能找到同命见证。",
        "",
        "## 复算范围",
        "",
        "宫位按《紫微斗数全书》卷二 17–30，纳音按 32–39 的顺序索引，"
        "主星按 43–44、452–454，昌曲按 48–52，马禄羊按 68–80，火铃按 84，"
        "四化按 88–94，贪狼和火星庙旺按总表 521–571。紫微借数算法取自 Kiro 笔记第 12 条。"
        "年支加时支对照按子时偏移零、两星均顺行实现，只验证这一假设。",
        "",
        "[全部可回放见证与计数](ziwei_sat_results.json)包括年度序号、月、日、时、局数与星位。"
        "本次只检查书内谓词的几何可行性，不作现实推断。",
        "",
    ]
    return "\n".join(lines)


def main():
    book, project = (enumerate_patterns(c) for c in (ZW_BOOK, ZW_PROJECT))
    folder = Path(__file__).resolve().parent / "reports"
    folder.mkdir(exist_ok=True)
    (folder / "ziwei_sat_report.md").write_text(render(book, project), encoding="utf-8")
    (folder / "ziwei_sat_results.json").write_text(
        json.dumps({"book": book, "project": project}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    print(book["counts"], project["counts"], sep="\n")


if __name__ == "__main__":
    main()
