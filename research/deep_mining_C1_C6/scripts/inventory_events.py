#!/usr/bin/env python3
"""
精琢深度挖掘 v1 · 纯事件数量盘点脚本（零命盘偷看 / 零 O/E 计算）
================================================================
严格遵守硬红线：
1. 只读取 jz_clean_v1/full_run/all_2075_labels.json 与 core_corpus_raw.json；
2. 对 core_corpus_raw.json 仅提取 {pid, primary, gender, birth_year} 四个元数据字段，
   严禁读取 pillars / ziwei / start_age / old_regex_events 等任何命盘或旧规则字段；
3. 严禁计算任何命理规则、命中率、O/E 或与命盘的交叉统计；
4. 全部输出写入 jz_deep_mining_v1/outputs/event_inventory.md 与 event_inventory.json。
"""

from __future__ import annotations

import collections
import json
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[2]
LABELS_PATH = ROOT / "jz_clean_v1" / "full_run" / "all_2075_labels.json"
RAW_META_PATH = ROOT / "jz_clean_v1" / "core_corpus_raw.json"
OUT_DIR = Path(__file__).resolve().parents[1] / "outputs"
OUT_MD = OUT_DIR / "event_inventory.md"
OUT_JSON = OUT_DIR / "event_inventory.json"

SOURCES = ("k693", "tkl", "pdf")
SOURCE_CN = {"k693": "693库", "tkl": "铁口箓", "pdf": "990 PDF"}

AGE_BINS: List[Tuple[str, int, int]] = [
    ("<18", -999, 17),
    ("18-21", 18, 21),
    ("22-25", 22, 25),
    ("26-30", 26, 30),
    ("31-40", 31, 40),
    ("41+", 41, 999),
]

TARGET_TEXT_CATS = (
    "job_start",
    "promo",
    "exam_success",
    "startup",
    "wealth_gain",
    "house_buy",
    "house_sell",
)

EXTRA_CAREER_CATS = ("transfer", "resign", "jobloss")

# 任务指定的 4 组精确关键词
EXACT_KEYWORD_GROUPS: List[Tuple[str, List[str]]] = [
    ("体制/央国企/上岸（指定8词）", ["央企", "国企", "事业编", "公务员", "考公", "考编", "进体制", "上岸"]),
    ("学业/录取/拿证（指定5词）", ["毕业", "录取", "拿证", "考研", "读博"]),
    ("转正/提拔/升职/管理（指定5词）", ["转正", "提拔", "升职", "当官", "管理"]),
    ("创业/生意/发财/买房（指定4词）", ["创业", "做生意", "发财", "买房"]),
]

# 仅作补充诊断的扩展同义词（与指定词严格分表统计，不混算）
EXTENDED_KEYWORD_GROUPS: List[Tuple[str, List[str]]] = [
    (
        "体制/公职/国企扩展词（补充诊断）",
        [
            "央企", "国企", "事业编", "公务员", "考公", "考编", "进体制", "上岸",
            "体制", "编制", "事业单位", "入编", "选调", "参公", "公职", "机关",
            "政府", "税务", "财政", "公安", "法院", "检察", "司法", "军队", "部队",
            "当兵", "入伍", "提干", "转业", "电网", "烟草", "银行", "公立", "教师", "老师", "医院",
        ],
    ),
    (
        "学业/考试/拿证扩展词（补充诊断）",
        [
            "毕业", "录取", "拿证", "考研", "读博",
            "考上", "考入", "高考", "中考", "大学", "本科", "硕士", "博士", "研究生",
            "证书", "执照", "资格", "职称", "通过", "过关", "法考", "司考", "注会", "CPA", "一建", "二建",
        ],
    ),
    (
        "晋升/职务/管理扩展词（补充诊断）",
        [
            "转正", "提拔", "升职", "当官", "管理",
            "晋升", "提干", "升迁", "高升", "科长", "处长", "局长", "主任", "经理",
            "总监", "主管", "领导", "副科", "正科", "股级", "中层", "高管", "当选", "评职称",
        ],
    ),
    (
        "创业/增收/置业扩展词（补充诊断）",
        [
            "创业", "做生意", "发财", "买房",
            "开店", "开公司", "开厂", "合伙", "个体", "经商", "单干", "自己干",
            "赚钱", "盈利", "收入", "涨薪", "加薪", "发大财", "赚大钱", "置业", "购房", "全款", "首付",
        ],
    ),
]


def age_bin(age: int) -> str:
    for name, lo, hi in AGE_BINS:
        if lo <= age <= hi:
            return name
    return "unknown"


def birth_decade(by: int) -> str:
    d = (by // 10) * 10
    return f"{d}s"


def event_text(ev: dict) -> str:
    parts = [ev.get("quote") or "", ev.get("note") or "", ev.get("summary") or ""]
    return " ".join(str(p) for p in parts if p)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # 严格仅抽取 4 个非命盘元数据字段
    with RAW_META_PATH.open("r", encoding="utf-8") as f:
        raw_list = json.load(f)
    meta: Dict[str, dict] = {}
    for r in raw_list:
        meta[r["pid"]] = {
            "pid": r["pid"],
            "primary": r.get("primary"),
            "gender": r.get("gender"),
            "birth_year": r.get("birth_year"),
        }
    del raw_list  # 确保后续绝不触及原对象的任何命盘字段

    with LABELS_PATH.open("r", encoding="utf-8") as f:
        labels = json.load(f)

    assert len(meta) == len(labels) == 2075, f"Unexpected sizes: {len(meta)}, {len(labels)}"

    # 1. 人口学与静态标签分布
    src_cnt = collections.Counter(m["primary"] for m in meta.values())
    gender_cnt = collections.Counter(m["gender"] for m in meta.values())
    decade_cnt = collections.Counter(birth_decade(m["birth_year"]) for m in meta.values())
    src_gender = collections.Counter((m["primary"], m["gender"]) for m in meta.values())

    static_career = collections.Counter()
    static_career_by_src = collections.defaultdict(collections.Counter)
    text_quality_cnt = collections.Counter()

    # 2. 事件总览与 exact self 统计
    total_events_all = 0
    exact_self_events: List[Tuple[str, dict, dict]] = []  # (pid, meta_rec, ev)
    pid_static: Dict[str, dict] = {}

    for rec in labels:
        pid = rec["pid"]
        m = meta[pid]
        st = rec.get("static") or {}
        pid_static[pid] = st
        ct = st.get("career_type") or "null"
        static_career[ct] += 1
        static_career_by_src[m["primary"]][ct] += 1
        text_quality_cnt[rec.get("text_quality") or "null"] += 1

        for ev in rec.get("events", []):
            total_events_all += 1
            if ev.get("subject") == "self" and ev.get("year_precision") == "exact" and isinstance(ev.get("year"), int):
                exact_self_events.append((pid, m, ev))

    # 统计每类 exact self 事件
    cat_total = collections.Counter()
    cat_le2024 = collections.Counter()
    cat_gt2024 = collections.Counter()
    cat_pids = collections.defaultdict(set)
    cat_py = collections.defaultdict(set)        # (pid, year)
    cat_py_le2024 = collections.defaultdict(set) # (pid, year) with year <= 2024
    cat_by_src = collections.defaultdict(collections.Counter)
    cat_by_age = collections.defaultdict(collections.Counter)
    cat_neg_age = collections.Counter()

    # 为 PREREG 窗口样本门槛提供纯事件计数（零命盘信息）
    # (cat -> {(lo, hi) -> unique (pid, year) count for year <= 2024})
    window_defs = {
        "18-50": (18, 50),
        "18-35": (18, 35),
        "22-50": (22, 50),
        "16-35": (16, 35),
    }
    cat_win_py = {w: collections.defaultdict(set) for w in window_defs}
    cat_win_pids = {w: collections.defaultdict(set) for w in window_defs}

    all_exact_pids = set()
    years_all = []
    age_total_cnt = collections.Counter()

    for pid, m, ev in exact_self_events:
        cat = ev["cat"]
        y = ev["year"]
        by = m["birth_year"]
        age = y - by
        src = m["primary"]

        all_exact_pids.add(pid)
        years_all.append(y)
        cat_total[cat] += 1
        if y <= 2024:
            cat_le2024[cat] += 1
            cat_py_le2024[cat].add((pid, y))
        else:
            cat_gt2024[cat] += 1

        cat_pids[cat].add(pid)
        cat_py[cat].add((pid, y))
        cat_by_src[cat][src] += 1

        ab = age_bin(age)
        cat_by_age[cat][ab] += 1
        age_total_cnt[ab] += 1
        if age < 0:
            cat_neg_age[cat] += 1

        if y <= 2024:
            for wname, (lo, hi) in window_defs.items():
                if lo <= age <= hi:
                    cat_win_py[wname][cat].add((pid, y))
                    cat_win_pids[wname][cat].add(pid)

    # 3. 关键词纯计数（分别在指定 7 类、扩展 10 类、全量 33 类中统计）
    def run_keyword_scan(
        groups: List[Tuple[str, List[str]]],
        allowed_cats: Tuple[str, ...] | None,
    ) -> List[dict]:
        rows = []
        for gname, kws in groups:
            hit_events = 0
            hit_py = set()
            hit_py_le2024 = set()
            hit_pids = set()
            hit_by_src = collections.Counter()
            hit_by_cat = collections.Counter()
            per_kw_events = collections.Counter()
            per_kw_pids = collections.defaultdict(set)
            for pid, m, ev in exact_self_events:
                cat = ev["cat"]
                if allowed_cats is not None and cat not in allowed_cats:
                    continue
                txt = event_text(ev)
                matched = [kw for kw in kws if kw in txt]
                if matched:
                    hit_events += 1
                    hit_py.add((pid, ev["year"]))
                    if ev["year"] <= 2024:
                        hit_py_le2024.add((pid, ev["year"]))
                    hit_pids.add(pid)
                    hit_by_src[m["primary"]] += 1
                    hit_by_cat[cat] += 1
                    for kw in matched:
                        per_kw_events[kw] += 1
                        per_kw_pids[kw].add(pid)
            rows.append(
                {
                    "group": gname,
                    "keywords": kws,
                    "hit_events": hit_events,
                    "hit_py": len(hit_py),
                    "hit_py_le2024": len(hit_py_le2024),
                    "hit_pids": len(hit_pids),
                    "by_src": {s: hit_by_src[s] for s in SOURCES},
                    "by_cat": dict(hit_by_cat.most_common()),
                    "per_kw": {kw: {"events": per_kw_events[kw], "pids": len(per_kw_pids[kw])} for kw in kws},
                }
            )
        return rows

    kw_exact_target7 = run_keyword_scan(EXACT_KEYWORD_GROUPS, TARGET_TEXT_CATS)
    kw_exact_career10 = run_keyword_scan(EXACT_KEYWORD_GROUPS, TARGET_TEXT_CATS + EXTRA_CAREER_CATS)
    kw_exact_all33 = run_keyword_scan(EXACT_KEYWORD_GROUPS, None)
    kw_ext_career10 = run_keyword_scan(EXTENDED_KEYWORD_GROUPS, TARGET_TEXT_CATS + EXTRA_CAREER_CATS)

    # 4. static.career_type == 'gov' 与已有事业/考试事件的纯交叉（零命盘）
    gov_cross = {}
    for cat in ("job_start", "exam_success", "promo", "transfer", "startup", "wealth_gain", "house_buy"):
        ev_cnt = 0
        py_le2024 = set()
        pids_gov = set()
        by_src = collections.Counter()
        for pid, m, ev in exact_self_events:
            if ev["cat"] != cat:
                continue
            if pid_static[pid].get("career_type") == "gov":
                ev_cnt += 1
                if ev["year"] <= 2024:
                    py_le2024.add((pid, ev["year"]))
                pids_gov.add(pid)
                by_src[m["primary"]] += 1
        gov_cross[cat] = {
            "events": ev_cnt,
            "py_le2024": len(py_le2024),
            "pids": len(pids_gov),
            "by_src": {s: by_src[s] for s in SOURCES},
        }

    # 5. 计算针对“职业/体制/考试细分补标”的样本范围规模（仅纯计数，零 API）
    career_exam_cats = {"job_start", "exam_success", "promo", "transfer", "startup"}
    pids_with_career_exam = {pid for pid, _, ev in exact_self_events if ev["cat"] in career_exam_cats}
    events_in_career_exam = sum(1 for _, _, ev in exact_self_events if ev["cat"] in career_exam_cats)
    pids_with_job_or_exam = {pid for pid, _, ev in exact_self_events if ev["cat"] in {"job_start", "exam_success"}}
    events_in_job_or_exam = sum(1 for _, _, ev in exact_self_events if ev["cat"] in {"job_start", "exam_success"})

    # 6. 写出 JSON 摘要（机器可读，供核对）
    summary_obj = {
        "corpus": {
            "total_cases": len(meta),
            "by_source": {s: src_cnt[s] for s in SOURCES},
            "by_gender": dict(gender_cnt),
            "by_birth_decade": dict(sorted(decade_cnt.items())),
            "total_events_all": total_events_all,
            "exact_self_events": len(exact_self_events),
            "exact_self_unique_pids": len(all_exact_pids),
            "exact_self_year_min": min(years_all),
            "exact_self_year_max": max(years_all),
            "exact_self_le2024": sum(cat_le2024.values()),
            "exact_self_gt2024": sum(cat_gt2024.values()),
            "static_career_type": dict(static_career),
        },
        "categories": {
            cat: {
                "total_events": cat_total[cat],
                "unique_py": len(cat_py[cat]),
                "unique_py_le2024": len(cat_py_le2024[cat]),
                "unique_pids": len(cat_pids[cat]),
                "gt2024_events": cat_gt2024[cat],
                "by_source": {s: cat_by_src[cat][s] for s in SOURCES},
                "by_age_bin": {b[0]: cat_by_age[cat][b[0]] for b in AGE_BINS},
                "window_py_le2024": {w: len(cat_win_py[w][cat]) for w in window_defs},
                "window_pids_le2024": {w: len(cat_win_pids[w][cat]) for w in window_defs},
            }
            for cat, _ in cat_total.most_common()
        },
        "keyword_scan": {
            "exact_in_target7": kw_exact_target7,
            "exact_in_career10": kw_exact_career10,
            "exact_in_all33": kw_exact_all33,
            "extended_in_career10": kw_ext_career10,
        },
        "static_gov_cross": gov_cross,
        "relabeling_scope_counts": {
            "pids_with_career_exam_5cats": len(pids_with_career_exam),
            "events_in_career_exam_5cats": events_in_career_exam,
            "pids_with_job_or_exam_2cats": len(pids_with_job_or_exam),
            "events_in_job_or_exam_2cats": events_in_job_or_exam,
        },
    }
    OUT_JSON.write_text(json.dumps(summary_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 7. 生成可读 Markdown 报告 outputs/event_inventory.md
    lines: List[str] = []
    lines.append("# 精琢深度挖掘 v1 · 纯事件数量盘点报告（无命盘特征 / 无 O/E）")
    lines.append("")
    lines.append("> **合规声明**：本报告由 `scripts/inventory_events.py` 生成，严格仅读取 `jz_clean_v1/full_run/all_2075_labels.json` 与 `jz_clean_v1/core_corpus_raw.json` 的 4 个非命盘字段（`pid / primary / gender / birth_year`）。**零命盘特征读取、零 O/E 计算、零付费 API 调用、零改动正式引擎、零触碰 2018–2024 大赛题库。**")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 1. 语料与人口学基线（N = 2,075）")
    lines.append("")
    lines.append(f"- **总命例数**：**{len(meta):,}** 例（出生年缺失 0 例）")
    lines.append(f"- **原始标注事件总条数**（含 `range` 与亲属事件）：**{total_events_all:,}** 条")
    lines.append(f"- **本人精确事件（`subject == 'self'` 且 `year_precision == 'exact'`）**：**{len(exact_self_events):,}** 条，覆盖 **{len(all_exact_pids):,} / {len(meta):,}** 例（{len(all_exact_pids)/len(meta):.1%}）")
    lines.append(f"- **年份区间**：{min(years_all)}–{max(years_all)}（其中 `≤ 2024` 共 **{sum(cat_le2024.values()):,}** 条，`> 2024` 共 **{sum(cat_gt2024.values()):,}** 条；正式检验一律按既定口径截断至 `≤ 2024`）")
    lines.append(f"- **文本质量分布**：`clean` {text_quality_cnt['clean']:,} / `noisy` {text_quality_cnt['noisy']:,} / `incomplete` {text_quality_cnt['incomplete']:,}")
    lines.append("")
    lines.append("### 1.1 按来源与性别分布")
    lines.append("")
    lines.append("| 来源 | 命例数 | 占比 | 男 | 女 |")
    lines.append("|---|---:|---:|---:|---:|")
    for s in SOURCES:
        n = src_cnt[s]
        lines.append(f"| `{s}`（{SOURCE_CN[s]}） | {n:,} | {n/len(meta):.1%} | {src_gender[(s,'男')]:,} | {src_gender[(s,'女')]:,} |")
    lines.append(f"| **合计** | **{len(meta):,}** | **100.0%** | **{gender_cnt['男']:,}** | **{gender_cnt['女']:,}** |")
    lines.append("")
    lines.append("### 1.2 按出生年代分布")
    lines.append("")
    lines.append("| 出生年代 | 命例数 | 占比 |")
    lines.append("|---|---:|---:|")
    for dec, cnt in sorted(decade_cnt.items()):
        lines.append(f"| {dec} | {cnt:,} | {cnt/len(meta):.1%} |")
    lines.append("")
    lines.append("### 1.3 已有静态职业标签（`static.career_type`）分布")
    lines.append("")
    lines.append("| `career_type` | 含义 | 总人数 | 693 (`k693`) | 铁口箓 (`tkl`) | 990 PDF (`pdf`) |")
    lines.append("|---|---|---:|---:|---:|---:|")
    career_cn = {
        "gov": "公职/体制内/教师/国企管理",
        "corp": "普通打工/私企职员",
        "biz": "经商/创业/个体",
        "free": "自由职业",
        "student": "在校学生",
        "null": "原文未提",
    }
    for k in ("corp", "gov", "biz", "null", "student", "free"):
        if k in static_career:
            lines.append(
                f"| `{k}` | {career_cn.get(k, k)} | {static_career[k]:,} | "
                f"{static_career_by_src['k693'][k]:,} | {static_career_by_src['tkl'][k]:,} | {static_career_by_src['pdf'][k]:,} |"
            )
    for k, v in static_career.items():
        if k not in career_cn:
            lines.append(
                f"| `{k}` | 其他 | {v:,} | "
                f"{static_career_by_src['k693'][k]:,} | {static_career_by_src['tkl'][k]:,} | {static_career_by_src['pdf'][k]:,} |"
            )
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 2. 全部 33 类 `exact self` 事件分布（总量 + 分来源）")
    lines.append("")
    lines.append("> 说明：`总条数` 含同人同年拆出的多条同类别事件；`去重人年` 按 `(pid, year)` 去重（检验实际计次单位）；`≤2024 人年` 为截断至 2024 年后的去重人年数。")
    lines.append("")
    lines.append("| `event_type` (`cat`) | 总条数 | 去重人年 | ≤2024 人年 | 独立人数 | >2024 条数 | 693 (`k693`) | 铁口箓 (`tkl`) | 990 PDF (`pdf`) |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for cat, cnt in cat_total.most_common():
        lines.append(
            f"| `{cat}` | {cnt:,} | {len(cat_py[cat]):,} | {len(cat_py_le2024[cat]):,} | {len(cat_pids[cat]):,} | "
            f"{cat_gt2024[cat]:,} | {cat_by_src[cat]['k693']:,} | {cat_by_src[cat]['tkl']:,} | {cat_by_src[cat]['pdf']:,} |"
        )
    lines.append(
        f"| **合计（33 类）** | **{len(exact_self_events):,}** | — | — | **{len(all_exact_pids):,}** | "
        f"**{sum(cat_gt2024.values()):,}** | **{sum(cat_by_src[c]['k693'] for c in cat_total):,}** | "
        f"**{sum(cat_by_src[c]['tkl'] for c in cat_total):,}** | **{sum(cat_by_src[c]['pdf'] for c in cat_total):,}** |"
    )
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 3. 全部 33 类 `exact self` 事件按年龄段分布（公历周岁 `year - birth_year`）")
    lines.append("")
    if cat_neg_age:
        neg_desc = ", ".join(f"`{c}`:{v}" for c, v in cat_neg_age.most_common())
        lines.append(f"> 注：另有极少数 `year < birth_year` 异常记录归入 `<18` 栏（{neg_desc}），正式年龄窗（如 `18–50`、`22–50`）会自动排除。")
        lines.append("")
    lines.append("| `event_type` (`cat`) | 总条数 | `<18` | `18-21` | `22-25` | `26-30` | `31-40` | `41+` | 18–50 岁 ≤2024 人年(人数) |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for cat, cnt in cat_total.most_common():
        bvals = " | ".join(f"{cat_by_age[cat][b[0]]:,}" for b in AGE_BINS)
        wpy = len(cat_win_py["18-50"][cat])
        wpid = len(cat_win_pids["18-50"][cat])
        lines.append(f"| `{cat}` | {cnt:,} | {bvals} | {wpy:,} ({wpid:,}) |")
    tot_bvals = " | ".join(f"**{age_total_cnt[b[0]]:,}**" for b in AGE_BINS)
    lines.append(f"| **合计** | **{len(exact_self_events):,}** | {tot_bvals} | — |")
    lines.append("")
    lines.append("### 3.1 PREREG 常用年龄窗纯事件计数（≤2024 去重人年 / 独立人数，零命盘信息）")
    lines.append("")
    lines.append("| 类别 | 18–50 岁 | 22–50 岁 | 18–35 岁 | 16–35 岁 |")
    lines.append("|---|---:|---:|---:|---:|")
    key_cats = [
        "wealth_gain", "startup", "loss", "promo", "transfer", "job_start", "exam_success",
        "house_buy", "house_sell", "jobloss", "resign", "illness", "surgery", "accident", "lawsuit",
    ]
    for cat in key_cats:
        vals = [f"{len(cat_win_py[w][cat]):,} ({len(cat_win_pids[w][cat]):,})" for w in ("18-50", "22-50", "18-35", "16-35")]
        lines.append(f"| `{cat}` | " + " | ".join(vals) + " |")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 4. 事业/学业/财运/置业事件文本纯关键词盘点")
    lines.append("")
    lines.append("> 检索字段：每条 `exact self` 事件的 `quote` + `note`（若存在 `summary` 一并拼接；经核本库事件仅含 `quote` 与 `note`）。")
    lines.append("> **口径说明**：本库 `SCHEMA.md` 中置业对应 `house_buy` 与 `house_sell`（无名为 `property` 的字段），故指定目标集合为 **7 类**：`job_start` / `promo` / `exam_success` / `startup` / `wealth_gain` / `house_buy` / `house_sell`；下方同时单列 **10 类**（追加 `transfer / resign / jobloss`）及 **全量 33 类** 对照，避免因类别边界漏看。")
    lines.append("")
    lines.append("### 4.1 任务指定的 4 组精确关键词命中总表（指定 7 类事件内）")
    lines.append("")
    lines.append("| 关键词组 | 命中事件条数 | 去重人年 | ≤2024 人年 | 独立人数 | 693 | 铁口箓 | PDF | 主要落点类别（Top 5） |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for row in kw_exact_target7:
        top_cats = ", ".join(f"`{k}`:{v}" for k, v in list(row["by_cat"].items())[:5])
        lines.append(
            f"| {row['group']} | **{row['hit_events']:,}** | {row['hit_py']:,} | {row['hit_py_le2024']:,} | {row['hit_pids']:,} | "
            f"{row['by_src']['k693']:,} | {row['by_src']['tkl']:,} | {row['by_src']['pdf']:,} | {top_cats or '—'} |"
        )
    lines.append("")
    lines.append("### 4.2 放宽至 10 类事业财务事件 / 全量 33 类事件对照（同上指定精确词）")
    lines.append("")
    lines.append("| 关键词组 | 7 类命中事件（人年 / 人数） | 10 类命中事件（含 `transfer/resign/jobloss`） | 全量 33 类命中事件 |")
    lines.append("|---|---:|---:|---:|")
    for r7, r10, r33 in zip(kw_exact_target7, kw_exact_career10, kw_exact_all33):
        lines.append(
            f"| {r7['group']} | {r7['hit_events']:,} ({r7['hit_py']:,} / {r7['hit_pids']:,}) | "
            f"{r10['hit_events']:,} ({r10['hit_py']:,} / {r10['hit_pids']:,}) | "
            f"{r33['hit_events']:,} ({r33['hit_py']:,} / {r33['hit_pids']:,}) |"
        )
    lines.append("")
    lines.append("### 4.3 逐词命中明细（指定 7 类 vs 10 类）")
    lines.append("")
    for r7, r10 in zip(kw_exact_target7, kw_exact_career10):
        lines.append(f"**{r7['group']}**")
        lines.append("")
        lines.append("| 关键词 | 7 类命中条数（人数） | 10 类命中条数（人数） |")
        lines.append("|---|---:|---:|")
        for kw in r7["keywords"]:
            d7 = r7["per_kw"][kw]
            d10 = r10["per_kw"][kw]
            lines.append(f"| `{kw}` | {d7['events']:,} ({d7['pids']:,}) | {d10['events']:,} ({d10['pids']:,}) |")
        lines.append("")

    lines.append("### 4.4 补充诊断：扩展同义词命中规模（10 类事件内，仅评估语义覆盖缺口）")
    lines.append("")
    lines.append("| 扩展词组 | 命中事件条数 | 去重人年 | ≤2024 人年 | 独立人数 | 693 | 铁口箓 | PDF | 落点分布（Top 5） |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for row in kw_ext_career10:
        top_cats = ", ".join(f"`{k}`:{v}" for k, v in list(row["by_cat"].items())[:5])
        lines.append(
            f"| {row['group']} | {row['hit_events']:,} | {row['hit_py']:,} | {row['hit_py_le2024']:,} | {row['hit_pids']:,} | "
            f"{row['by_src']['k693']:,} | {row['by_src']['tkl']:,} | {row['by_src']['pdf']:,} | {top_cats or '—'} |"
        )
    lines.append("")

    lines.append("### 4.5 现有静态标签 `static.career_type == 'gov'` 与事件交叉计数（零成本复用基线）")
    lines.append("")
    lines.append(f"> 全库已有 **{static_career['gov']:,}** 位命主被标为 `static.career_type == 'gov'`（693: {static_career_by_src['k693']['gov']}, 铁口箓: {static_career_by_src['tkl']['gov']}, PDF: {static_career_by_src['pdf']['gov']}）。")
    lines.append("")
    lines.append("| 事件类别 | `career_type=='gov'` 命主中的事件数 | ≤2024 去重人年 | 独立人数 | 693 | 铁口箓 | PDF |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    for cat, d in gov_cross.items():
        lines.append(
            f"| `{cat}` | {d['events']:,} | {d['py_le2024']:,} | {d['pids']:,} | "
            f"{d['by_src']['k693']:,} | {d['by_src']['tkl']:,} | {d['by_src']['pdf']:,} |"
        )
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 5. 是否需要后续付费补标：如实评估与备选方案（未调用任何 API）")
    lines.append("")

    gov_7 = kw_exact_target7[0]
    gov_10 = kw_exact_career10[0]
    gov_ext10 = kw_ext_career10[0]
    edu_7 = kw_exact_target7[1]
    promo_7 = kw_exact_target7[2]
    biz_7 = kw_exact_target7[3]

    lines.append("### 5.1 盘点事实结论")
    lines.append("")
    lines.append(f"1. **对本次 PREREG 的 C1–C6 主检验而言：无需付费补标即可直接推进。**")
    lines.append(f"   - C1（`wealth_gain` + `startup`）、C2（`promo` + `transfer`）、C3（`promo`/`startup`/`transfer`）、C4（S1 灾病 / S2 破财 / R2&R4 升职对照）、C5（财务/事业正负结局）和 C6（`job_start` / `promo` / `exam_success`）所依赖的标准类别在现有 `all_2075_labels.json` 中样本量均充足（单项 18–50 岁 ≤2024 去重人年多在 **500–1,400+** 区间），且已 100% 通过 `validate_labels.py` 与人工抽检。")
    lines.append(f"2. **对“精准区分体制内入职/央国企上岸 vs 普通私企打工”或“区分高考/考研/拿证/考公”细分子类而言：现有纯关键词远远不够。**")
    lines.append(f"   - 指定 8 词（央企/国企/事业编/公务员/考公/考编/进体制/上岸）在 7 类事件中仅命中 **{gov_7['hit_events']} 条（{gov_7['hit_py_le2024']} ≤2024 人年，{gov_7['hit_pids']} 人）**；即便扩到 10 类也仅 **{gov_10['hit_events']} 条（{gov_10['hit_py_le2024']} ≤2024 人年）**。这在 `job_start`（821 条）与 `exam_success`（1,122 条）中占比极低，一方面因为原文常用“进烟草/进银行/入编/进司法/考上小学老师/转业进单位/进电力”等行业词（扩展词可拉到 **{gov_ext10['hit_events']} 条 / {gov_ext10['hit_py_le2024']} ≤2024 人年**），另一方面因为 `quote` 仅截取 ≤60 字短句，常省略前文背景（例如背景段写了“国企/公务员”，具体年份只写“2018年入职”）。")
    lines.append(f"   - 若仅用现有零成本 `static.career_type == 'gov'` 作为静态代理，`gov` 命主下已有 `job_start` **{gov_cross['job_start']['py_le2024']}** ≤2024 人年、`exam_success` **{gov_cross['exam_success']['py_le2024']}** 人年、`promo` **{gov_cross['promo']['py_le2024']}** 人年；但静态标签存在明显混杂（例如“早年在私企入职、后来才进体制”或“进体制那年同时考上研究生”无法仅靠静态字段区分）。")
    lines.append(f"   - 同理，`exam_success`（1,122 条）混装了中考、高考、考研、考证、考公上岸五种性质差异极大的事件；指定 5 词（毕业/录取/拿证/考研/读博）在 7 类中命中 **{edu_7['hit_events']} 条**，仍有大量“考上大学/考上高中/过司考/评中级”未按精确 5 词命中。")
    lines.append("")
    lines.append("### 5.2 三档方案对比与预估成本（仅供老板拍板，本阶段绝不调 API）")
    lines.append("")
    lines.append("> 成本基准依据 `jz_clean_v1/full_run/LABELING_REPORT.md` 实测单耗：全量 2,075 例用 `deepseek-v4.1-flash-1214` 共耗 Prompt 6.23M（缓存命中 90.0%）+ Completion 6.29M（其中推理 5.27M），总计 12.53M tokens；若仅做短文本事件子类二次归类（关闭长思考或轻量 schema），单条输出约 80–150 tokens，远低于整篇全文重标。")
    lines.append("")
    lines.append("| 方案 | 覆盖范围 | 估计调用规模 | 预估 Token 与费用（估算） | 优缺点与建议 |")
    lines.append("|---|---|---|---|---|")
    lines.append(
        "| **方案 A（当前推荐，零费用）** | **不付费补标**；先跑完本批 C1–C6 主检验，体制内子分析暂用 `static.career_type == 'gov'` + 扩展关键词做描述性分层 | 0 次 API | **¥0** | 先看既有干净标签上的 C1–C6 是否有强信号，避免在同库过度细切浪费费用；符合“先主检验、后细化”原则。 |"
    )
    lines.append(
        f"| **方案 B（轻量按事件定向补标）** | 仅对已有 `job_start` + `exam_success`（{events_in_job_or_exam:,} 条事件，涉及 {len(pids_with_job_or_exam):,} 人）补标 2 个轻量枚举字段：`sub_type`（`civil_service/soe_public/private_job/gaokao/grad_school/cert/other`）与 `is_system_entry`（布尔） | ~{len(pids_with_job_or_exam):,} 例（仅传 `text` + 已抽事件列表，短 JSON 输出） | Prompt ~2.5M（缓存后有效 ~0.6M）+ Output ~0.6M–1.2M；按 DeepSeek Flash/Chat 常规单价约 **¥2–¥8**（若在已有 Token 套餐内约消耗 **3–4M tokens**） | 若老板后续坚持深挖“进央企/国企/考公上岸”专属规律，性价比最高；但注意即便全补出来，“明确进体制/央国企入职”人年数预计仍在 **200–350 人年**左右，窄规则检验功效仍有限。 |"
    )
    lines.append(
        f"| **方案 C（5 类事业/学业全补标）** | 对 `job_start / exam_success / promo / transfer / startup`（{events_in_career_exam:,} 条事件，涉及 {len(pids_with_career_exam):,} 人）统一补标细分类型、单位性质与晋升幅度 | ~{len(pids_with_career_exam):,} 例 | Prompt ~3.8M + Output ~1.5M–2.5M；常规单价约 **¥5–¥15**（约消耗 **5–6M tokens**） | 信息最全，但 2,075 库已被多轮探索，**不如把预算优先留给收集并精标全新独立外部样本**（供 `RELEASE_STANDARD.md` 封存验收）。 |"
    )
    lines.append("")
    lines.append("**综合建议**：**现阶段不建议立刻付费补标**（优先选 **方案 A**）：")
    lines.append("1. 当前 2,075 库已多次用于探索（含昨夜 R1–R7 与前序 V2.1 20 条），即使在同库花钱细标出“体制内入职”子类，也仍属于同库探索，无法替代独立新样本验收；")
    lines.append("2. 本批 PREREG 的 C1–C6 所需核心事件类别（`wealth_gain`、`startup`、`promo`、`transfer`、`loss`、`illness`/`surgery`/`accident`、`job_start`、`exam_success`）已有充足干净标注；")
    lines.append("3. 若 C1–C6 跑完后确有明确线索需要验证“体制内上岸 vs 普通入职”的机制分化，再向老板申请 **方案 B**（约 ¥2–¥8 / 3–4M tokens）或直接将补标规范写入下一批全新外部命例的精标 Schema 中。")
    lines.append("")

    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {OUT_MD} ({OUT_MD.stat().st_size} bytes) and {OUT_JSON} ({OUT_JSON.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
