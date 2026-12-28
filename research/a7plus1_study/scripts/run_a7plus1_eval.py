#!/usr/bin/env python3
"""
精琢外部实证复核 v1（七加一 a7plus1.com）· 预注册方案一次性评估脚本
================================================================
严格合规声明：
1. 启动首步强制校验 jz_a7plus1_study_v1/locked_inputs.sha256 全部文件 SHA-256（不通过即 exit 1），
   并确认 PREREG.md SHA-256 为锁定版；
2. 100% 复用 scripts/a7plus1_features.py 的零自由度定义，严禁修改任何阈值、年龄窗或基线；
3. 严格按 jz_clean_v1/split_70_30.json（discovery 1,454 / holdout 621）切分：
   先在 discovery 集盲态检验样本门槛、计算 BH FDR 与 500 次同性别同出生年换盘（seed=20261229），
   仅获资格条目在 holdout 集做唯一一次确认（未获资格项透明列示但不具备判定资格）；
4. 零改动 aiXIANGFA/、零触碰吕氏目录与大赛题库、零调用付费 API；
5. 支持 --synthetic-smoke-test 模式（仅用内存合成数据自检端到端代码路径，绝不读取真实语料）。
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import math
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
BASE_DIR = SCRIPT_DIR.parent
ROOT = BASE_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))
sys.dont_write_bytecode = True

import a7plus1_features as af  # noqa: E402

LOCKFILE = BASE_DIR / "locked_inputs.sha256"
EXPECTED_PREREG_SHA256 = "41f532e054a7e8900cfc8dffb6991e0451871a3eb6b744fef91e9e54da4706a1"
RAW_PATH = ROOT / "jz_clean_v1" / "core_corpus_raw.json"
LABELS_PATH = ROOT / "jz_clean_v1" / "full_run" / "all_2075_labels.json"
SPLIT_PATH = ROOT / "jz_clean_v1" / "split_70_30.json"
OUT_MD = BASE_DIR / "outputs" / "results.md"
OUT_JSON = BASE_DIR / "outputs" / "results.json"

SOURCES = ("k693", "tkl", "pdf")
SOURCE_CN = {"k693": "693", "tkl": "铁口箓", "pdf": "PDF"}
SWAP_SEED = 20261229
N_SWAP = 500

PRIMARY_RULE_ORDER = ("A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9")

RULE_META: Dict[str, Dict[str, Any]] = {
    "A1": {
        "title": "A1 丧亲应期两线索并联（大运支伏吟 ∨ 流年支=父母星墓）",
        "claim_type": "positive_claim_partial_L16",
        "hour_dependent": True,
        "hour_note": "依赖生辰/大运（线索①用大运起运；线索②仅日干+流年支）",
        "baseline_spec": "父/母双轨迹各自展开人年(1-60岁,≤2024)内独立算 rate_father(age,dec)/rate_mother(age,dec)后合并（不按性别拆单岁格，性别由500次同性别同年换盘控制）",
        "overlap_note": "部分重叠 evidence.md [L-16] 丧亲双尺（大运星墓2.14x/丧父流年财墓1.55x）；仅线索①大运支伏吟及丧母并联新增",
        "is_blacklist": False,
    },
    "A2": {
        "title": "A2 原局7字本气 官杀≥2 且 印≥2 → 体制内公职(gov)",
        "claim_type": "positive_claim_S02_modified_outcome",
        "hour_dependent": True,
        "hour_note": "依赖时辰（7字含时干与时支本气）",
        "baseline_spec": "已定职非空子集 static.career_type ∈ {gov,biz,corp,free}（按性别×出生年代标准化）",
        "overlap_note": "与 evidence.md [S-02] 干部2×2判据完全同特征，定性为改宽口径gov复核（禁当原文处级4.01%/1.49x精确复刻）",
        "is_blacklist": False,
    },
    "A3": {
        "title": "A3 女命日支本气坐正财/伤官 → 人物级曾离婚",
        "claim_type": "positive_claim",
        "hour_dependent": False,
        "hour_note": "不依赖时辰（仅日柱）",
        "baseline_spec": "女命曾婚子集（按出生年代标准化）",
        "overlap_note": "全新（原局日支本气十神×终身离婚史，区别于流年动日支 B04/B05/S1）",
        "is_blacklist": False,
    },
    "A4": {
        "title": "A4 原局夫妻宫一冲一合（月冲日 ∧ 年/时六合或半三合）→ 人物级曾离婚",
        "claim_type": "positive_claim",
        "hour_dependent": True,
        "hour_note": "依赖时辰（含时支合）",
        "baseline_spec": "全部曾婚子集（按性别×出生年代标准化）",
        "overlap_note": "全新（原局静态月冲+年时合，区别于流年 S1/B04/B05）",
        "is_blacklist": False,
    },
    "A5": {
        "title": "A5 原局比劫穿日支 → 人物级曾离婚 [B-07重复验证]",
        "claim_type": "blacklist_repeat_B07",
        "hour_dependent": True,
        "hour_note": "依赖时辰（含时支穿）",
        "baseline_spec": "全部曾婚子集（按性别×出生年代标准化）",
        "overlap_note": "重复验证 evidence.md 黑名单 [B-07]（tier 0，本地0.66x/外部33.3% vs 35.4%），不作新阳性假设；区隔流年 S1",
        "is_blacklist": True,
        "blacklist_id": "[B-07]",
    },
    "A6": {
        "title": "A6 原局异支三刑（排子卯刑与自刑）→ 人物级灾病官非 [B-09重复验证]",
        "claim_type": "blacklist_repeat_B09",
        "hour_dependent": True,
        "hour_note": "依赖时辰（含时支参与三刑）",
        "baseline_spec": "全队列（按性别×出生年代标准化）",
        "overlap_note": "同库重复验证 evidence.md 黑名单 [B-09]（tier 0，万例归零），不构成新发现；排子卯刑以区隔流年 S1",
        "is_blacklist": True,
        "blacklist_id": "[B-09]",
    },
    "A7": {
        "title": "A7 原局带财库（甲乙恒False）→ 中高财富 [B-09重复验证]",
        "claim_type": "blacklist_repeat_B09",
        "hour_dependent": True,
        "hour_note": "依赖时辰（含时支财库）",
        "baseline_spec": "有财富标注子集 static.wealth != null（按性别×出生年代标准化）",
        "overlap_note": "同库重复验证 evidence.md 黑名单 [B-09]（tier 0，万例归零），不构成新发现",
        "is_blacklist": True,
        "blacklist_id": "[B-09]",
    },
    "A8": {
        "title": "A8 年月干相邻财克印：身旺财制印 vs 身弱财坏印 → 本科以上学历",
        "claim_type": "positive_claim_two_arm",
        "hour_dependent": True,
        "hour_note": "依赖时辰（s56max 强弱含时柱）",
        "baseline_spec": "原局前置条件子集（年月干相邻一财一印 ∧ static.edu != null）内按性别×出生年代算两臂 O/E 差 Δ",
        "overlap_note": "全新（原局天干相邻财克印×身强弱静态分化，区别于 C3 流年救应）",
        "is_blacklist": False,
    },
    "A9": {
        "title": "A9 调候伤官合并（金水透官 ∪ 土金真印）vs 同格对照 → 高成就",
        "claim_type": "positive_claim_two_arm",
        "hour_dependent": True,
        "hour_note": "依赖时辰（透干与地支藏干根含时柱）",
        "baseline_spec": "原局前置条件子集（金水∪土金伤官 ∧ 有财富或已定职静态标注）内按性别×出生年代算两臂 O/E 差 Δ",
        "overlap_note": "全新（原局静态调候伤官格×高成就，区别于 C5a/C5b 流年燥湿土）",
        "is_blacklist": False,
    },
}


# =====================================================================
# 1. 锁定校验与统计函数
# =====================================================================

def verify_lockfile() -> List[str]:
    if not LOCKFILE.exists():
        print(f"[LOCK FAIL] Missing lockfile: {LOCKFILE}", file=sys.stderr)
        sys.exit(1)
    verified: List[str] = []
    prereg_seen = False
    for line in LOCKFILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            print(f"[LOCK FAIL] Malformed line in lockfile: {line}", file=sys.stderr)
            sys.exit(1)
        expected, relpath = parts[0].strip(), parts[1].strip()
        target = ROOT / relpath
        if not target.exists():
            print(f"[LOCK FAIL] Locked file missing: {target}", file=sys.stderr)
            sys.exit(1)
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        if actual != expected:
            print(f"[LOCK FAIL] SHA-256 mismatch on {relpath}: actual={actual} != expected={expected}", file=sys.stderr)
            sys.exit(1)
        if relpath == "jz_a7plus1_study_v1/PREREG.md":
            prereg_seen = True
            if actual != EXPECTED_PREREG_SHA256:
                print(
                    f"[LOCK FAIL] PREREG.md hash {actual} != expected v1.1 hash {EXPECTED_PREREG_SHA256}",
                    file=sys.stderr,
                )
                sys.exit(1)
        verified.append(relpath)
    if len(verified) < 6 or not prereg_seen:
        print(f"[LOCK FAIL] Incomplete lockfile: verified={len(verified)}, prereg_seen={prereg_seen}", file=sys.stderr)
        sys.exit(1)
    return verified


def pois_cdf(k: int, mu: float) -> float:
    if mu <= 0:
        return 1.0 if k >= 0 else 0.0
    if k < 0:
        return 0.0
    log_mu = math.log(mu)
    log_terms = []
    log_fact = 0.0
    for i in range(k + 1):
        if i > 0:
            log_fact += math.log(i)
        log_terms.append(-mu + i * log_mu - log_fact)
    m = max(log_terms)
    total = math.exp(m) * sum(math.exp(lt - m) for lt in log_terms)
    return min(1.0, total)


def pois_p2(o: int, e: float) -> float:
    if e <= 0:
        return 1.0
    lo = pois_cdf(o, e)
    hi = 1.0 - (pois_cdf(o - 1, e) if o > 0 else 0.0)
    return min(1.0, 2.0 * min(lo, hi))


def byar_ci(o: int, e: float) -> Tuple[Optional[float], Optional[float]]:
    if e <= 0:
        return (None, None)
    lo = o * (1.0 - 1.0 / (9.0 * o) - 1.96 / (3.0 * math.sqrt(o))) ** 3 / e if o > 0 else 0.0
    hi = (o + 1) * (1.0 - 1.0 / (9.0 * (o + 1)) + 1.96 / (3.0 * math.sqrt(o + 1))) ** 3 / e
    return (max(0.0, lo), hi)


def fisher_exact_p2(a: int, b: int, c: int, d: int) -> float:
    """精确 2×2 双侧 Fisher 检验（log-gamma 超几何，纯标准库）。"""
    r1, r2 = a + b, c + d
    c1, c2 = a + c, b + d
    n = r1 + r2
    if n <= 0 or r1 == 0 or r2 == 0 or c1 == 0 or c2 == 0:
        return 1.0
    lo = max(0, r1 + c1 - n)
    hi = min(r1, c1)
    const = (
        math.lgamma(r1 + 1)
        + math.lgamma(r2 + 1)
        + math.lgamma(c1 + 1)
        + math.lgamma(c2 + 1)
        - math.lgamma(n + 1)
    )

    def prob(x: int) -> float:
        y = r1 - x
        z = c1 - x
        w = r2 - z
        return math.exp(
            const - math.lgamma(x + 1) - math.lgamma(y + 1) - math.lgamma(z + 1) - math.lgamma(w + 1)
        )

    p_obs = prob(a)
    eps = 1e-12
    total = sum(prob(x) for x in range(lo, hi + 1) if prob(x) <= p_obs + eps)
    return min(1.0, total)


def bh_adjust(pvals: Sequence[float]) -> List[float]:
    m = len(pvals)
    if m == 0:
        return []
    order = sorted(range(m), key=lambda i: pvals[i])
    q = [1.0] * m
    best = 1.0
    for rank in range(m, 0, -1):
        idx = order[rank - 1]
        best = min(best, pvals[idx] * m / rank)
        q[idx] = best
    return q


def r4(x: Optional[float]) -> Optional[float]:
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return None
    return round(float(x), 4)


def fmt(x: Optional[float], nd: int = 2) -> str:
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return "—"
    return f"{x:.{nd}f}"


def fmt_p(x: Optional[float]) -> str:
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return "—"
    if x < 0.0001:
        return f"{x:.2e}"
    return f"{x:.4f}"


# =====================================================================
# 2. 预计算命盘特征与结局解析
# =====================================================================

def precompute_features(usable: Dict[str, dict]) -> Dict[str, Dict[str, Any]]:
    """预计算每例的原局静态特征及 A1 在 1..60 岁（≤2024）的逐年触发集合。"""
    out: Dict[str, Dict[str, Any]] = {}
    for pid, r in usable.items():
        pillars = r["pillars"]
        by = r["birth_year"]
        gender = r["gender"]
        start_age = r.get("start_age")
        ziwei_iso = r["ziwei"][0] if (isinstance(r.get("ziwei"), list) and r["ziwei"]) else None

        natal = af.compute_natal_features(pillars)
        yr_sets: Dict[str, Set[int]] = collections.defaultdict(set)
        if start_age is not None:
            y_lo = by + 1
            y_hi = min(2024, by + 60)
            for y in range(y_lo, y_hi + 1):
                ln_gz = af.year_gz(y)
                dy_gz = af.dayun_gz_for_year(pillars, gender, by, start_age, ziwei_iso, y)
                res = af.eval_a1_year(natal, dy_gz, ln_gz)
                for k, v in res.items():
                    if v:
                        yr_sets[k].add(y)

        out[pid] = {
            "natal": natal,
            "has_dayun": start_age is not None,
            "yr_sets": dict(yr_sets),
        }
    return out


def parse_outcomes(labels_list: Sequence[dict]) -> Dict[str, Dict[str, Any]]:
    """按 PREREG.md v1.1 §1.5 冻结口径解析每例的静态与流年结局。"""
    out: Dict[str, Dict[str, Any]] = {}
    for rec in labels_list:
        pid = rec["pid"]
        st = rec.get("static") or {}
        ct = st.get("career_type")
        mh = st.get("marriage_history")
        wl = st.get("wealth")
        ed = st.get("edu")

        has_marry_or_div_ev = False
        has_div_ev = False
        has_disaster_or_legal_ev = False
        has_disaster_only_ev = False
        has_legal_only_ev = False

        father_exact_years: Set[int] = set()
        mother_exact_years: Set[int] = set()
        all_parent_exact_years: Set[int] = set()

        for ev in rec.get("events") or []:
            if ev.get("subject") != "self":
                continue
            cat = ev.get("cat")
            if cat in ("marry", "divorce"):
                has_marry_or_div_ev = True
            if cat == "divorce":
                has_div_ev = True
            if cat in ("illness", "surgery", "accident", "prison", "lawsuit"):
                has_disaster_or_legal_ev = True
            if cat in ("illness", "surgery", "accident"):
                has_disaster_only_ev = True
            if cat in ("prison", "lawsuit"):
                has_legal_only_ev = True

            if (
                cat == "death_parent"
                and ev.get("year_precision") == "exact"
                and isinstance(ev.get("year"), int)
                and ev["year"] <= 2024
            ):
                yr = ev["year"]
                all_parent_exact_years.add(yr)
                sub = af.classify_parent_death(ev.get("quote") or "", ev.get("note") or "")
                if sub == "father":
                    father_exact_years.add(yr)
                elif sub == "mother":
                    mother_exact_years.add(yr)

        ever_married = (mh in ("one_marriage", "divorced", "remarried")) or has_marry_or_div_ev
        ever_divorced = (mh in ("divorced", "remarried")) or has_div_ev

        out[pid] = {
            "career_type": ct,
            "wealth": wl,
            "edu": ed,
            "marriage_history": mh,
            "ever_married": ever_married,
            "ever_divorced": ever_divorced,
            "disaster_or_legal": has_disaster_or_legal_ev,
            "disaster_only": has_disaster_only_ev,
            "legal_only": has_legal_only_ev,
            "father_exact_years": father_exact_years,
            "mother_exact_years": mother_exact_years,
            "all_parent_exact_years": all_parent_exact_years,
        }
    return out


def make_swaps(pids: Sequence[str], usable: Dict[str, dict], n_swap: int = N_SWAP, seed: int = SWAP_SEED) -> List[Dict[str, str]]:
    """在当前切分内按 (gender, birth_year) 桶生成 500 次换盘映射（单人桶保持原位）。"""
    groups: Dict[Tuple[str, int], List[str]] = collections.defaultdict(list)
    for pid in sorted(pids):
        r = usable[pid]
        groups[(r["gender"], r["birth_year"])].append(pid)
    rng = random.Random(seed)
    swaps: List[Dict[str, str]] = []
    for _ in range(n_swap):
        m: Dict[str, str] = {}
        for ids in groups.values():
            donors = ids[:]
            rng.shuffle(donors)
            m.update(zip(ids, donors))
        swaps.append(m)
    return swaps


# =====================================================================
# 3. 三类评估器：A1 双轨迹流年型 / A2–A7 人物级单臂型 / A8–A9 两臂条件型
# =====================================================================

def _build_parent_trajectory(
    pids: Sequence[str],
    usable: Dict[str, dict],
    outcomes: Dict[str, Dict[str, Any]],
    feats: Dict[str, Dict[str, Any]],
    years_key: str,
    gender_filter: Optional[str] = None,
) -> Dict[str, Any]:
    """为单条丧亲轨迹（father / mother / all_parent）展开 1..60 岁（≤2024）人年并算独立 rate(age, dec)。"""
    traj_pids: List[str] = []
    ev_map: Dict[str, Set[int]] = {}
    for pid in pids:
        if not feats[pid]["has_dayun"]:
            continue
        r = usable[pid]
        if gender_filter is not None and r["gender"] != gender_filter:
            continue
        by = r["birth_year"]
        ys = {y for y in outcomes[pid][years_key] if 1 <= (y - by) <= 60 and y <= 2024}
        if ys:
            traj_pids.append(pid)
            ev_map[pid] = ys

    cell_tot: Dict[Tuple[int, int], int] = collections.Counter()
    cell_ev: Dict[Tuple[int, int], int] = collections.Counter()
    person_years: Dict[str, List[Tuple[int, Tuple[int, int]]]] = {}
    total_py = 0
    total_ev = 0

    for pid in traj_pids:
        by = usable[pid]["birth_year"]
        dec = by // 10
        ys = ev_map[pid]
        rows: List[Tuple[int, Tuple[int, int]]] = []
        for y in range(by + 1, min(2024, by + 60) + 1):
            cell = (y - by, dec)
            cell_tot[cell] += 1
            if y in ys:
                cell_ev[cell] += 1
            rows.append((y, cell))
        person_years[pid] = rows
        total_py += len(rows)
        total_ev += len(ys)

    rates = {cell: (cell_ev[cell] / tot) for cell, tot in cell_tot.items() if tot > 0}
    return {
        "pids": traj_pids,
        "ev_map": ev_map,
        "person_years": person_years,
        "rates": rates,
        "total_py": total_py,
        "total_ev": total_ev,
    }


def _eval_trajectory_signal(
    traj: Dict[str, Any],
    feats: Dict[str, Dict[str, Any]],
    signal_key: str,
    swap_map: Optional[Dict[str, str]] = None,
    usable: Optional[Dict[str, dict]] = None,
    with_sources: bool = False,
) -> Dict[str, Any]:
    obs = 0
    exp = 0.0
    trig_py = 0
    src_obs = {s: 0 for s in SOURCES}
    src_exp = {s: 0.0 for s in SOURCES}
    src_n_ev = {s: 0 for s in SOURCES}

    rates = traj["rates"]
    ev_map = traj["ev_map"]
    for pid in traj["pids"]:
        donor = swap_map[pid] if swap_map is not None else pid
        trig_years = feats[donor]["yr_sets"].get(signal_key, ())
        ys = ev_map[pid]
        src = usable[pid]["primary"] if (with_sources and usable is not None) else None
        if src in src_n_ev:
            src_n_ev[src] += len(ys)
        for y, cell in traj["person_years"][pid]:
            if y in trig_years:
                trig_py += 1
                rt = rates[cell]
                exp += rt
                hit = 1 if y in ys else 0
                obs += hit
                if src in src_obs:
                    src_obs[src] += hit
                    src_exp[src] += rt

    return {
        "O": obs,
        "E": exp,
        "trig_py": trig_py,
        "total_py": traj["total_py"],
        "n_ev": traj["total_ev"],
        "n_persons": len(traj["pids"]),
        "src_obs": src_obs,
        "src_exp": src_exp,
        "src_n_ev": src_n_ev,
    }


def eval_a1_dual_trajectory(
    pids: Sequence[str],
    usable: Dict[str, dict],
    outcomes: Dict[str, Dict[str, Any]],
    feats: Dict[str, Dict[str, Any]],
    swaps: Sequence[Dict[str, str]],
    father_sig: str = "A1_father",
    mother_sig: str = "A1_mother",
    gender_filter: Optional[str] = None,
    rule_id: str = "A1",
) -> Dict[str, Any]:
    """PREREG.md v1.1 A1：父/母双轨迹各自算 rate(age, dec) 后合并，500 次换盘同样分轨算 E 后合并。"""
    tr_f = _build_parent_trajectory(pids, usable, outcomes, feats, "father_exact_years", gender_filter)
    tr_m = _build_parent_trajectory(pids, usable, outcomes, feats, "mother_exact_years", gender_filter)

    rf = _eval_trajectory_signal(tr_f, feats, father_sig, None, usable, with_sources=True)
    rm = _eval_trajectory_signal(tr_m, feats, mother_sig, None, usable, with_sources=True)

    # 1. 盲态样本门槛（仅使用 n_pos 与 E，先于看 O 判定）
    n_persons_union = len(set(tr_f["pids"]) | set(tr_m["pids"]))
    n_events = rf["n_ev"] + rm["n_ev"]
    total_py = rf["total_py"] + rm["total_py"]
    trig_py = rf["trig_py"] + rm["trig_py"]
    exp = rf["E"] + rm["E"]

    gate_reasons: List[str] = []
    if n_events < 50:
        gate_reasons.append(f"N={n_events}<50")
    if exp < 15.0:
        gate_reasons.append(f"E={exp:.2f}<15")
    gate_pass = len(gate_reasons) == 0

    # 2. 实际观测与效应
    obs = rf["O"] + rm["O"]
    oe = (obs / exp) if exp > 0 else None
    ci_lo, ci_hi = byar_ci(obs, exp)
    p_pois = pois_p2(obs, exp)

    # 3. 500 次同性别同出生年换盘
    null_vals: List[float] = []
    if oe is not None:
        for sm in swaps:
            nf = _eval_trajectory_signal(tr_f, feats, father_sig, sm)
            nm = _eval_trajectory_signal(tr_m, feats, mother_sig, sm)
            ne = nf["E"] + nm["E"]
            if ne > 0:
                null_vals.append((nf["O"] + nm["O"]) / ne)
    b_eff = len(null_vals)
    null_mean = (sum(null_vals) / b_eff) if b_eff > 0 else None
    p_swap = ((1 + sum(1 for v in null_vals if v >= oe - 1e-12)) / (b_eff + 1)) if (oe is not None and b_eff > 0) else None

    # 4. 三来源分库
    by_source: Dict[str, Any] = {}
    qual_src = 0
    pos_qual_src = 0
    for s in SOURCES:
        so = rf["src_obs"][s] + rm["src_obs"][s]
        se = rf["src_exp"][s] + rm["src_exp"][s]
        sn = rf["src_n_ev"][s] + rm["src_n_ev"][s]
        soe = (so / se) if se > 0 else None
        q_ok = se >= 5.0
        if q_ok:
            qual_src += 1
            if soe is not None and soe > 1.0:
                pos_qual_src += 1
        by_source[s] = {"N": sn, "O": so, "E": r4(se), "effect": r4(soe), "qualifies": q_ok}

    return {
        "rule_id": rule_id,
        "claim_type": RULE_META.get(rule_id, {}).get("claim_type", "sub_descriptive"),
        "baseline_spec": RULE_META.get(rule_id, {}).get("baseline_spec", "父/母双轨迹各自展开人年(1-60岁)"),
        "hour_dependent": RULE_META.get(rule_id, {}).get("hour_dependent", True),
        "n_eligible_persons": n_persons_union,
        "n_target_events_or_pos": n_events,
        "n_person_years": total_py,
        "coverage_pct": r4(100.0 * trig_py / total_py) if total_py > 0 else 0.0,
        "observed_O": obs,
        "expected_E": r4(exp),
        "effect_metric": "O/E",
        "effect_value": r4(oe),
        "ci95_low": r4(ci_lo),
        "ci95_high": r4(ci_hi),
        "p_pois_or_fisher": r4(p_pois),
        "swap_null_mean": r4(null_mean),
        "p_swap": r4(p_swap),
        "swap_b_eff": b_eff,
        "q_swap": None,
        "q_pois": None,
        "bh_family_M": None,
        "by_source": by_source,
        "qualifying_sources": qual_src,
        "positive_qualifying_sources": pos_qual_src,
        "cross_source_ok": (qual_src >= 2) and (pos_qual_src >= 2),
        "gate_pass": gate_pass,
        "gate_status": "入BH" if gate_pass else f"降级({'; '.join(gate_reasons)})",
        "father_part": {"N": rf["n_ev"], "O": rf["O"], "E": r4(rf["E"]), "OE": r4(rf["O"] / rf["E"]) if rf["E"] > 0 else None},
        "mother_part": {"N": rm["n_ev"], "O": rm["O"], "E": r4(rm["E"]), "OE": r4(rm["O"] / rm["E"]) if rm["E"] > 0 else None},
    }


def eval_single_trajectory_sub(
    pids: Sequence[str],
    usable: Dict[str, dict],
    outcomes: Dict[str, Dict[str, Any]],
    feats: Dict[str, Dict[str, Any]],
    swaps: Sequence[Dict[str, str]],
    years_key: str,
    signal_key: str,
    label: str,
) -> Dict[str, Any]:
    """A1-sub 单轨迹纯描述（如单父、单母、全部 death_parent 跑大运支伏吟、L-16 大运星墓、文26 线索③）。"""
    tr = _build_parent_trajectory(pids, usable, outcomes, feats, years_key)
    res = _eval_trajectory_signal(tr, feats, signal_key, None, usable, with_sources=True)
    oe = (res["O"] / res["E"]) if res["E"] > 0 else None
    ci_lo, ci_hi = byar_ci(res["O"], res["E"])
    p_pois = pois_p2(res["O"], res["E"])
    null_vals: List[float] = []
    if oe is not None:
        for sm in swaps:
            nr = _eval_trajectory_signal(tr, feats, signal_key, sm)
            if nr["E"] > 0:
                null_vals.append(nr["O"] / nr["E"])
    b_eff = len(null_vals)
    p_swap = ((1 + sum(1 for v in null_vals if v >= oe - 1e-12)) / (b_eff + 1)) if (oe is not None and b_eff > 0) else None
    return {
        "label": label,
        "n_persons": res["n_persons"],
        "n_events": res["n_ev"],
        "n_person_years": res["total_py"],
        "coverage_pct": r4(100.0 * res["trig_py"] / res["total_py"]) if res["total_py"] > 0 else 0.0,
        "O": res["O"],
        "E": r4(res["E"]),
        "OE": r4(oe),
        "ci95_low": r4(ci_lo),
        "ci95_high": r4(ci_hi),
        "p_pois": r4(p_pois),
        "p_swap": r4(p_swap),
    }


def eval_person_single_arm(
    rule_id: str,
    pids: Sequence[str],
    usable: Dict[str, dict],
    outcomes: Dict[str, Dict[str, Any]],
    feats: Dict[str, Dict[str, Any]],
    swaps: Sequence[Dict[str, str]],
    elig_fn,
    outcome_fn,
    feat_fn,
    stratify_by_gender: bool = True,
) -> Dict[str, Any]:
    """人物级静态单臂检验（A2–A7）：按 (gender, birth_decade) 标准化 O/E + 500 次同性别同年换盘。"""
    elig_pids = [pid for pid in pids if elig_fn(pid, usable[pid], outcomes[pid])]
    y_map = {pid: (1 if outcome_fn(pid, usable[pid], outcomes[pid]) else 0) for pid in elig_pids}

    cell_tot: Dict[Tuple[str, int], int] = collections.Counter()
    cell_pos: Dict[Tuple[str, int], int] = collections.Counter()
    cell_of: Dict[str, Tuple[str, int]] = {}
    for pid in elig_pids:
        r = usable[pid]
        cell = (r["gender"] if stratify_by_gender else "ALL", r["birth_year"] // 10)
        cell_of[pid] = cell
        cell_tot[cell] += 1
        cell_pos[cell] += y_map[pid]
    rates = {cell: (cell_pos[cell] / tot) for cell, tot in cell_tot.items() if tot > 0}

    n_elig = len(elig_pids)
    n_pos = sum(y_map.values())

    # 1. 盲态门槛（先算 E 与 trig_n，不看 O）
    trig_pids = [pid for pid in elig_pids if feat_fn(feats[pid]["natal"])]
    n_trig = len(trig_pids)
    exp = sum(rates[cell_of[pid]] for pid in trig_pids)

    gate_reasons: List[str] = []
    if n_pos < 50:
        gate_reasons.append(f"N_pos={n_pos}<50")
    if exp < 15.0:
        gate_reasons.append(f"E={exp:.2f}<15")
    gate_pass = len(gate_reasons) == 0

    # 2. 实际观测与 Fisher 精确检验
    obs = sum(y_map[pid] for pid in trig_pids)
    oe = (obs / exp) if exp > 0 else None
    ci_lo, ci_hi = byar_ci(obs, exp)
    p_pois = pois_p2(obs, exp)
    a_cnt = obs
    b_cnt = n_trig - obs
    c_cnt = n_pos - obs
    d_cnt = (n_elig - n_trig) - c_cnt
    p_fisher = fisher_exact_p2(a_cnt, b_cnt, c_cnt, d_cnt)
    rate_trig = (obs / n_trig) if n_trig > 0 else None
    rate_ctrl = (c_cnt / (n_elig - n_trig)) if (n_elig - n_trig) > 0 else None

    # 3. 500 次同性别同出生年换盘
    null_vals: List[float] = []
    if oe is not None:
        for sm in swaps:
            no = 0
            ne = 0.0
            for pid in elig_pids:
                donor = sm[pid]
                if feat_fn(feats[donor]["natal"]):
                    no += y_map[pid]
                    ne += rates[cell_of[pid]]
            if ne > 0:
                null_vals.append(no / ne)
    b_eff = len(null_vals)
    null_mean = (sum(null_vals) / b_eff) if b_eff > 0 else None
    p_swap = ((1 + sum(1 for v in null_vals if v >= oe - 1e-12)) / (b_eff + 1)) if (oe is not None and b_eff > 0) else None

    # 4. 三来源分库
    by_source: Dict[str, Any] = {}
    qual_src = 0
    pos_qual_src = 0
    for s in SOURCES:
        spids = [pid for pid in elig_pids if usable[pid]["primary"] == s]
        sn_pos = sum(y_map[pid] for pid in spids)
        strig = [pid for pid in spids if feat_fn(feats[pid]["natal"])]
        so = sum(y_map[pid] for pid in strig)
        se = sum(rates[cell_of[pid]] for pid in strig)
        soe = (so / se) if se > 0 else None
        q_ok = se >= 5.0
        if q_ok:
            qual_src += 1
            if soe is not None and soe > 1.0:
                pos_qual_src += 1
        by_source[s] = {"N": sn_pos, "n_elig": len(spids), "O": so, "E": r4(se), "effect": r4(soe), "qualifies": q_ok}

    meta = RULE_META.get(rule_id, {})
    return {
        "rule_id": rule_id,
        "claim_type": meta.get("claim_type", "sub_descriptive"),
        "baseline_spec": meta.get("baseline_spec", ""),
        "hour_dependent": meta.get("hour_dependent", True),
        "n_eligible_persons": n_elig,
        "n_target_events_or_pos": n_pos,
        "n_person_years": None,
        "n_triggered": n_trig,
        "coverage_pct": r4(100.0 * n_trig / n_elig) if n_elig > 0 else 0.0,
        "raw_rate_trig_pct": r4(100.0 * rate_trig) if rate_trig is not None else None,
        "raw_rate_ctrl_pct": r4(100.0 * rate_ctrl) if rate_ctrl is not None else None,
        "observed_O": obs,
        "expected_E": r4(exp),
        "effect_metric": "O/E",
        "effect_value": r4(oe),
        "ci95_low": r4(ci_lo),
        "ci95_high": r4(ci_hi),
        "p_pois_or_fisher": r4(p_pois),
        "p_fisher": r4(p_fisher),
        "swap_null_mean": r4(null_mean),
        "p_swap": r4(p_swap),
        "swap_b_eff": b_eff,
        "q_swap": None,
        "q_pois": None,
        "bh_family_M": None,
        "by_source": by_source,
        "qualifying_sources": qual_src,
        "positive_qualifying_sources": pos_qual_src,
        "cross_source_ok": (qual_src >= 2) and (pos_qual_src >= 2),
        "gate_pass": gate_pass,
        "gate_status": "入BH" if gate_pass else f"降级({'; '.join(gate_reasons)})",
    }


def _calc_two_arm_delta(
    elig_pool: Sequence[str],
    usable: Dict[str, dict],
    y_map: Dict[str, int],
    feats: Dict[str, Dict[str, Any]],
    group_fn,
    arm1_fn,
    swap_map: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """在原局前置条件子集内部算两臂 (gender, birth_decade) 标准化 O/E 差 Δ = O/E_1 - O/E_0。"""
    sub_pids: List[str] = []
    arm1_flags: Dict[str, bool] = {}
    for pid in elig_pool:
        donor = swap_map[pid] if swap_map is not None else pid
        nat = feats[donor]["natal"]
        if group_fn(nat):
            sub_pids.append(pid)
            arm1_flags[pid] = bool(arm1_fn(nat))

    cell_tot: Dict[Tuple[str, int], int] = collections.Counter()
    cell_pos: Dict[Tuple[str, int], int] = collections.Counter()
    cell_of: Dict[str, Tuple[str, int]] = {}
    for pid in sub_pids:
        r = usable[pid]
        cell = (r["gender"], r["birth_year"] // 10)
        cell_of[pid] = cell
        cell_tot[cell] += 1
        cell_pos[cell] += y_map[pid]
    rates = {cell: (cell_pos[cell] / tot) for cell, tot in cell_tot.items() if tot > 0}

    n1 = n0 = o1 = o0 = 0
    e1 = e0 = 0.0
    for pid in sub_pids:
        rt = rates[cell_of[pid]]
        y = y_map[pid]
        if arm1_flags[pid]:
            n1 += 1
            o1 += y
            e1 += rt
        else:
            n0 += 1
            o0 += y
            e0 += rt

    oe1 = (o1 / e1) if e1 > 0 else None
    oe0 = (o0 / e0) if e0 > 0 else None
    delta = (oe1 - oe0) if (oe1 is not None and oe0 is not None) else None
    return {
        "sub_pids": sub_pids,
        "arm1_flags": arm1_flags,
        "cell_of": cell_of,
        "rates": rates,
        "n_sub": len(sub_pids),
        "n_pos": o1 + o0,
        "n1": n1,
        "n0": n0,
        "o1": o1,
        "o0": o0,
        "e1": e1,
        "e0": e0,
        "oe1": oe1,
        "oe0": oe0,
        "delta": delta,
    }


def eval_person_two_arm(
    rule_id: str,
    pids: Sequence[str],
    usable: Dict[str, dict],
    outcomes: Dict[str, Dict[str, Any]],
    feats: Dict[str, Dict[str, Any]],
    swaps: Sequence[Dict[str, str]],
    pool_elig_fn,
    outcome_fn,
    group_fn,
    arm1_fn,
) -> Dict[str, Any]:
    """人物级两臂条件对照检验（A8, A9）：全切分同性别同年换盘后重筛条件子集并算 Δ_null。"""
    elig_pool = [pid for pid in pids if pool_elig_fn(pid, usable[pid], outcomes[pid])]
    y_map = {pid: (1 if outcome_fn(pid, usable[pid], outcomes[pid]) else 0) for pid in elig_pool}

    obs_res = _calc_two_arm_delta(elig_pool, usable, y_map, feats, group_fn, arm1_fn, None)
    n_sub = obs_res["n_sub"]
    n_pos = obs_res["n_pos"]
    e1, e0 = obs_res["e1"], obs_res["e0"]

    # 1. 盲态门槛（PREREG.md v1.1 §3：N_sub >= 50 ∧ N_pos >= 30 ∧ 两臂各自 E_arm >= 12.0）
    gate_reasons: List[str] = []
    if n_sub < 50:
        gate_reasons.append(f"N_sub={n_sub}<50")
    if n_pos < 30:
        gate_reasons.append(f"N_pos={n_pos}<30")
    if e1 < 12.0 or e0 < 12.0:
        gate_reasons.append(f"E_arms=({e1:.2f},{e0:.2f})<12")
    gate_pass = len(gate_reasons) == 0

    # 2. 实际效应、CI、Fisher 精确检验
    n1, n0, o1, o0 = obs_res["n1"], obs_res["n0"], obs_res["o1"], obs_res["o0"]
    oe1, oe0, delta = obs_res["oe1"], obs_res["oe0"], obs_res["delta"]
    p_fisher = fisher_exact_p2(o1, n1 - o1, o0, n0 - o0)
    raw_r1 = (o1 / n1) if n1 > 0 else None
    raw_r0 = (o0 / n0) if n0 > 0 else None
    raw_diff = (raw_r1 - raw_r0) if (raw_r1 is not None and raw_r0 is not None) else None

    # 近似 Δ 的 95% CI（基于泊松方差 Var(O1/E1) + Var(O0/E0)）
    ci_lo = ci_hi = None
    if delta is not None and e1 > 0 and e0 > 0:
        se_delta = math.sqrt((o1 / (e1 * e1)) + (o0 / (e0 * e0)))
        ci_lo = delta - 1.96 * se_delta
        ci_hi = delta + 1.96 * se_delta

    # 3. 500 次全切分同性别同年换盘后重筛条件子集
    null_vals: List[float] = []
    if delta is not None:
        for sm in swaps:
            nr = _calc_two_arm_delta(elig_pool, usable, y_map, feats, group_fn, arm1_fn, sm)
            if nr["delta"] is not None:
                null_vals.append(nr["delta"])
    b_eff = len(null_vals)
    null_mean = (sum(null_vals) / b_eff) if b_eff > 0 else None
    p_swap = ((1 + sum(1 for v in null_vals if v >= delta - 1e-12)) / (b_eff + 1)) if (delta is not None and b_eff > 0) else None

    # 4. 三来源分库（PREREG.md v1.1 §3：两臂每臂 E_src_arm >= 3.0 且合计 >= 8.0）
    by_source: Dict[str, Any] = {}
    qual_src = 0
    pos_qual_src = 0
    rates = obs_res["rates"]
    cell_of = obs_res["cell_of"]
    arm1_flags = obs_res["arm1_flags"]
    for s in SOURCES:
        spids = [pid for pid in obs_res["sub_pids"] if usable[pid]["primary"] == s]
        so1 = so0 = 0
        se1 = se0 = 0.0
        for pid in spids:
            rt = rates[cell_of[pid]]
            if arm1_flags[pid]:
                so1 += y_map[pid]
                se1 += rt
            else:
                so0 += y_map[pid]
                se0 += rt
        sdelta = ((so1 / se1) - (so0 / se0)) if (se1 > 0 and se0 > 0) else None
        q_ok = (se1 >= 3.0) and (se0 >= 3.0) and ((se1 + se0) >= 8.0)
        if q_ok:
            qual_src += 1
            if sdelta is not None and sdelta > 0.0:
                pos_qual_src += 1
        by_source[s] = {
            "N": len(spids),
            "O": f"{so1}/{so0}",
            "O_arm1": so1,
            "O_arm0": so0,
            "E_arm1": r4(se1),
            "E_arm0": r4(se0),
            "effect": r4(sdelta),
            "qualifies": q_ok,
        }

    meta = RULE_META.get(rule_id, {})
    return {
        "rule_id": rule_id,
        "claim_type": meta.get("claim_type", "sub_descriptive"),
        "baseline_spec": meta.get("baseline_spec", ""),
        "hour_dependent": meta.get("hour_dependent", True),
        "n_pool": len(elig_pool),
        "n_eligible_persons": n_sub,
        "n_target_events_or_pos": n_pos,
        "n_person_years": None,
        "n_arm1": n1,
        "n_arm0": n0,
        "coverage_pct": f"{100.0 * n1 / n_sub:.1f}% / {100.0 * n0 / n_sub:.1f}%" if n_sub > 0 else "0.0% / 0.0%",
        "subset_of_pool_pct": r4(100.0 * n_sub / len(elig_pool)) if elig_pool else 0.0,
        "observed_O": f"{o1} / {o0}",
        "observed_O_arm1": o1,
        "observed_O_arm0": o0,
        "expected_E": f"{e1:.2f} / {e0:.2f}",
        "expected_E_arm1": r4(e1),
        "expected_E_arm0": r4(e0),
        "oe_arm1": r4(oe1),
        "oe_arm0": r4(oe0),
        "raw_rate_arm1_pct": r4(100.0 * raw_r1) if raw_r1 is not None else None,
        "raw_rate_arm0_pct": r4(100.0 * raw_r0) if raw_r0 is not None else None,
        "raw_diff_pct": r4(100.0 * raw_diff) if raw_diff is not None else None,
        "effect_metric": "Δ = O/E(arm1) - O/E(arm0)",
        "effect_value": r4(delta),
        "ci95_low": r4(ci_lo),
        "ci95_high": r4(ci_hi),
        "p_pois_or_fisher": r4(p_fisher),
        "swap_null_mean": r4(null_mean),
        "p_swap": r4(p_swap),
        "swap_b_eff": b_eff,
        "q_swap": None,
        "q_pois": None,
        "bh_family_M": None,
        "by_source": by_source,
        "qualifying_sources": qual_src,
        "positive_qualifying_sources": pos_qual_src,
        "cross_source_ok": (qual_src >= 2) and (pos_qual_src >= 2),
        "gate_pass": gate_pass,
        "gate_status": "入BH" if gate_pass else f"降级({'; '.join(gate_reasons)})",
    }


# =====================================================================
# 4. 切分主评估、BH 校正、四档判定与非 BH 机制附表
# =====================================================================

def evaluate_split(
    split_name: str,
    pids: Sequence[str],
    usable: Dict[str, dict],
    outcomes: Dict[str, Dict[str, Any]],
    feats: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    swaps = make_swaps(pids, usable, n_swap=N_SWAP, seed=SWAP_SEED)
    a1_pids = [pid for pid in pids if feats[pid]["has_dayun"]]
    a1_swaps = make_swaps(a1_pids, usable, n_swap=N_SWAP, seed=SWAP_SEED) if len(a1_pids) != len(pids) else swaps

    primary: List[Dict[str, Any]] = []

    # A1: 丧亲双轨迹并联
    primary.append(eval_a1_dual_trajectory(a1_pids, usable, outcomes, feats, a1_swaps, "A1_father", "A1_mother", None, "A1"))

    # A2: 官杀≥2 ∧ 印≥2 → gov（基线：已定职非空）
    primary.append(
        eval_person_single_arm(
            "A2", pids, usable, outcomes, feats, swaps,
            elig_fn=lambda pid, r, o: o["career_type"] in ("gov", "biz", "corp", "free"),
            outcome_fn=lambda pid, r, o: o["career_type"] == "gov",
            feat_fn=lambda nat: bool(nat["A2"]),
            stratify_by_gender=True,
        )
    )

    # A3: 女命日支坐正财/伤官 → 人物级曾离婚（基线：女命曾婚）
    primary.append(
        eval_person_single_arm(
            "A3", pids, usable, outcomes, feats, swaps,
            elig_fn=lambda pid, r, o: (r["gender"] == "女") and bool(o["ever_married"]),
            outcome_fn=lambda pid, r, o: bool(o["ever_divorced"]),
            feat_fn=lambda nat: bool(nat["A3"]),
            stratify_by_gender=False,
        )
    )

    # A4: 夫妻宫一冲一合 → 人物级曾离婚（基线：全部曾婚）
    primary.append(
        eval_person_single_arm(
            "A4", pids, usable, outcomes, feats, swaps,
            elig_fn=lambda pid, r, o: bool(o["ever_married"]),
            outcome_fn=lambda pid, r, o: bool(o["ever_divorced"]),
            feat_fn=lambda nat: bool(nat["A4"]),
            stratify_by_gender=True,
        )
    )

    # A5: 原局比劫穿日支 → 人物级曾离婚（[B-07] 重复验证）
    primary.append(
        eval_person_single_arm(
            "A5", pids, usable, outcomes, feats, swaps,
            elig_fn=lambda pid, r, o: bool(o["ever_married"]),
            outcome_fn=lambda pid, r, o: bool(o["ever_divorced"]),
            feat_fn=lambda nat: bool(nat["A5"]),
            stratify_by_gender=True,
        )
    )

    # A6: 原局异支三刑（排子卯刑与自刑）→ 人物级灾病官非（[B-09] 重复验证）
    primary.append(
        eval_person_single_arm(
            "A6", pids, usable, outcomes, feats, swaps,
            elig_fn=lambda pid, r, o: True,
            outcome_fn=lambda pid, r, o: bool(o["disaster_or_legal"]),
            feat_fn=lambda nat: bool(nat["A6"]),
            stratify_by_gender=True,
        )
    )

    # A7: 原局财库 → 中高财富（[B-09] 重复验证）
    primary.append(
        eval_person_single_arm(
            "A7", pids, usable, outcomes, feats, swaps,
            elig_fn=lambda pid, r, o: o["wealth"] is not None,
            outcome_fn=lambda pid, r, o: o["wealth"] in ("middle_high", "rich"),
            feat_fn=lambda nat: bool(nat["A7"]),
            stratify_by_gender=True,
        )
    )

    # A8: 年月干相邻财克印：身旺(arm1) vs 身弱(arm0) → 本科以上
    primary.append(
        eval_person_two_arm(
            "A8", pids, usable, outcomes, feats, swaps,
            pool_elig_fn=lambda pid, r, o: o["edu"] is not None,
            outcome_fn=lambda pid, r, o: o["edu"] in ("bachelor", "master_plus"),
            group_fn=lambda nat: bool(nat["A8_group"]),
            arm1_fn=lambda nat: bool(nat["A8_arm1"]),
        )
    )

    # A9: 调候伤官合并（金水透官 ∪ 土金真印）vs 同格对照 → 高成就
    primary.append(
        eval_person_two_arm(
            "A9", pids, usable, outcomes, feats, swaps,
            pool_elig_fn=lambda pid, r, o: (o["wealth"] is not None) or (o["career_type"] in ("gov", "biz", "corp", "free")),
            outcome_fn=lambda pid, r, o: (o["wealth"] in ("middle_high", "rich")) or (o["career_type"] == "gov"),
            group_fn=lambda nat: bool(nat["A9_group"]),
            arm1_fn=lambda nat: bool(nat["A9_arm1"]),
        )
    )

    # BH 多重检验校正（仅对通过盲态样本门槛进入主 BH 的 M 条）
    bh_indices = [i for i, item in enumerate(primary) if item["gate_pass"] and item["p_swap"] is not None]
    m_bh = len(bh_indices)
    if m_bh > 0:
        q_swaps = bh_adjust([float(primary[i]["p_swap"]) for i in bh_indices])
        q_poiss = bh_adjust([float(primary[i]["p_pois_or_fisher"]) for i in bh_indices])
        for idx, qs, qp in zip(bh_indices, q_swaps, q_poiss):
            primary[idx]["q_swap"] = r4(qs)
            primary[idx]["q_pois"] = r4(qp)
            primary[idx]["bh_family_M"] = m_bh

    return {
        "split": split_name,
        "n_usable": len(pids),
        "bh_family_M": m_bh,
        "primary": primary,
        "swaps": swaps,
    }


def judge_rule(d: Dict[str, Any], h: Dict[str, Any]) -> Dict[str, Any]:
    """严格按 PREREG.md v1.1 §4.5 执行 Discovery 先筛 → Holdout 唯一一次确认与四档裁决。"""
    rid = d["rule_id"]
    meta = RULE_META[rid]
    is_two_arm = rid in ("A8", "A9")
    is_bl = bool(meta["is_blacklist"])

    def is_pos_dir(item: Dict[str, Any]) -> bool:
        v = item["effect_value"]
        if v is None:
            return False
        return (v > 0.0) if is_two_arm else (v > 1.0)

    if not d["gate_pass"]:
        return {
            "rule_id": rid,
            "holdout_eligible": False,
            "holdout_confirmed": False,
            "final_verdict": "降级（不证伪）",
            "reason": f"Discovery 盲态样本门槛未达标（{d['gate_status']}），自动退出主 BH，不判证伪",
        }

    disc_pass = (
        is_pos_dir(d)
        and (d["q_swap"] is not None and d["q_swap"] <= 0.05)
        and (d["p_swap"] is not None and d["p_swap"] <= 0.05)
        and bool(d["cross_source_ok"])
    )
    hold_ok = is_pos_dir(h) and (h["p_swap"] is not None and h["p_swap"] <= 0.05)

    if disc_pass and hold_ok:
        if is_bl:
            bl_id = meta["blacklist_id"]
            return {
                "rule_id": rid,
                "holdout_eligible": True,
                "holdout_confirmed": True,
                "final_verdict": f"与既有{bl_id}黑名单结论冲突·待吕氏外验",
                "reason": f"Discovery 过 BH(q={d['q_swap']}) 且 Holdout 确认(p_swap={h['p_swap']})，但属 {bl_id} 重复验证，绝不按新发现上线，须待吕氏外验",
            }
        extra = ""
        if rid == "A1":
            extra = "（须注明含 evidence.md [L-16] 复现成分，不可包装为全新发现）"
        elif rid == "A2":
            extra = "（仅定性为 [S-02] 同特征改宽口径 gov 复核，禁止与原文处级 4.01%/1.49x 当精确复刻）"
        return {
            "rule_id": rid,
            "holdout_eligible": True,
            "holdout_confirmed": True,
            "final_verdict": f"过线（Tier B 探索候选）{extra}",
            "reason": f"Discovery 过 BH(q={d['q_swap']}, p_swap={d['p_swap']}, ≥2库同向) 且 Holdout 确认(p_swap={h['p_swap']})；2,075 库非盲测，最高标 Tier B 待吕氏封存外验",
        }

    is_clue = (
        is_pos_dir(d)
        and (d["p_swap"] is not None and d["p_swap"] <= 0.05)
        and bool(d["cross_source_ok"])
    )
    if disc_pass and not hold_ok:
        return {
            "rule_id": rid,
            "holdout_eligible": True,
            "holdout_confirmed": False,
            "final_verdict": "线索（待外部复核）",
            "reason": f"Discovery 达门禁(q={d['q_swap']})，但 Holdout 未确认(effect={h['effect_value']}, p_swap={h['p_swap']})",
        }
    if is_clue:
        tag = "线索（待外部复核·关注与黑名单分歧）" if is_bl else "线索（待外部复核）"
        return {
            "rule_id": rid,
            "holdout_eligible": False,
            "holdout_confirmed": False,
            "final_verdict": tag,
            "reason": f"Discovery 未过 BH(q={d['q_swap']})，但方向正、未校正 p_swap={d['p_swap']}≤0.05 且 ≥2 达标库同向",
        }

    if is_bl:
        bl_id = meta["blacklist_id"]
        ci_includes_1 = (d["ci95_low"] is not None and d["ci95_high"] is not None and d["ci95_low"] <= 1.0 <= d["ci95_high"])
        if (d["p_swap"] is not None and d["p_swap"] > 0.05) and ci_includes_1:
            return {
                "rule_id": rid,
                "holdout_eligible": False,
                "holdout_confirmed": False,
                "final_verdict": f"复现黑名单{bl_id}与站内证伪（无显著效应）",
                "reason": f"Discovery O/E={d['effect_value']} [{d['ci95_low']}, {d['ci95_high']}], p_swap={d['p_swap']}，95%CI 含 1，复现无显著效应",
            }
        return {
            "rule_id": rid,
            "holdout_eligible": False,
            "holdout_confirmed": False,
            "final_verdict": f"未过（未推翻黑名单{bl_id}）",
            "reason": f"Discovery O/E={d['effect_value']}, p_swap={d['p_swap']}, q_swap={d['q_swap']}，未达过线或线索门槛",
        }

    return {
        "rule_id": rid,
        "holdout_eligible": False,
        "holdout_confirmed": False,
        "final_verdict": "未过",
        "reason": f"Discovery 未达过线或线索条件（effect={d['effect_value']}, p_swap={d['p_swap']}, q_swap={d['q_swap']}, 达标同向库={d['positive_qualifying_sources']}/{d['qualifying_sources']}）",
    }


def evaluate_sub_tables(
    split_name: str,
    pids: Sequence[str],
    usable: Dict[str, dict],
    outcomes: Dict[str, Dict[str, Any]],
    feats: Dict[str, Dict[str, Any]],
    swaps: Sequence[Dict[str, str]],
) -> Dict[str, Any]:
    """PREREG.md v1.1 §2.1 非主 BH 纯描述机制与阴性对照附表（A1-sub .. A9-sub）。"""
    # A1-sub
    a1_sub = {
        "cue1_fuyin_fm165": eval_a1_dual_trajectory(pids, usable, outcomes, feats, swaps, "cue1_fuyin", "cue1_fuyin", None, "A1_cue1_fm"),
        "cue1_fuyin_all_dp": eval_single_trajectory_sub(pids, usable, outcomes, feats, swaps, "all_parent_exact_years", "cue1_fuyin", "线索① 大运支伏吟（全部 death_parent）"),
        "cue2_star_grave_fm": eval_a1_dual_trajectory(pids, usable, outcomes, feats, swaps, "cue2_father", "cue2_mother", None, "A1_cue2_fm"),
        "A1_father_only": eval_single_trajectory_sub(pids, usable, outcomes, feats, swaps, "father_exact_years", "A1_father", "A1 并联·丧父单列"),
        "A1_mother_only": eval_single_trajectory_sub(pids, usable, outcomes, feats, swaps, "mother_exact_years", "A1_mother", "A1 并联·丧母单列"),
        "cue2_father_l16_compare": eval_single_trajectory_sub(pids, usable, outcomes, feats, swaps, "father_exact_years", "cue2_father", "线索② 丧父流年财墓（对照 L-16 旧结果 1.55x）"),
        "cue2_mother_only": eval_single_trajectory_sub(pids, usable, outcomes, feats, swaps, "mother_exact_years", "cue2_mother", "线索② 丧母流年印墓"),
        "l16_dy_star_grave_fm": eval_a1_dual_trajectory(pids, usable, outcomes, feats, swaps, "l16_dy_father_grave", "l16_dy_mother_grave", None, "L16_dy_grave"),
        "A1_male_only": eval_a1_dual_trajectory(pids, usable, outcomes, feats, swaps, "A1_father", "A1_mother", "男", "A1_male"),
        "A1_female_only": eval_a1_dual_trajectory(pids, usable, outcomes, feats, swaps, "A1_father", "A1_mother", "女", "A1_female"),
        "placebo_cross_mismatch": eval_a1_dual_trajectory(pids, usable, outcomes, feats, swaps, "placebo_father_uses_mother_grave", "placebo_mother_uses_father_grave", None, "A1_placebo"),
        "cue3_dayun_star_pillar": eval_a1_dual_trajectory(pids, usable, outcomes, feats, swaps, "cue3_father_pillar", "cue3_mother_pillar", None, "A1_cue3"),
    }

    # A2-sub
    elig_career = lambda pid, r, o: o["career_type"] in ("gov", "biz", "corp", "free")
    out_gov = lambda pid, r, o: o["career_type"] == "gov"
    a2_sub = {
        "full_cohort_denom": eval_person_single_arm("A2_full_denom", pids, usable, outcomes, feats, swaps, lambda pid, r, o: True, out_gov, lambda n: bool(n["A2"])),
        "s02_low_guan_ge2_yin_lt2": eval_person_single_arm("A2_s02_low", pids, usable, outcomes, feats, swaps, elig_career, out_gov, lambda n: bool(n["A2_s02_low"])),
        "guan_only_no_yin": eval_person_single_arm("A2_guan_only", pids, usable, outcomes, feats, swaps, elig_career, out_gov, lambda n: bool(n["A2_guan_only"])),
        "yin_only_no_guan": eval_person_single_arm("A2_yin_only", pids, usable, outcomes, feats, swaps, elig_career, out_gov, lambda n: bool(n["A2_yin_only"])),
        "both_ge1": eval_person_single_arm("A2_both_ge1", pids, usable, outcomes, feats, swaps, elig_career, out_gov, lambda n: bool(n["A2_both_ge1"])),
        "hour_zhengguan_only": eval_person_single_arm("A2_hour_zg", pids, usable, outcomes, feats, swaps, elig_career, out_gov, lambda n: bool(n["A2_hour_zg_only"])),
    }

    # A3-sub
    elig_f_mar = lambda pid, r, o: (r["gender"] == "女") and bool(o["ever_married"])
    elig_m_mar = lambda pid, r, o: (r["gender"] == "男") and bool(o["ever_married"])
    out_div = lambda pid, r, o: bool(o["ever_divorced"])
    a3_sub = {
        "female_zhengcai": eval_person_single_arm("A3_f_zc", pids, usable, outcomes, feats, swaps, elig_f_mar, out_div, lambda n: bool(n["A3_zhengcai"]), stratify_by_gender=False),
        "female_shangguan": eval_person_single_arm("A3_f_sg", pids, usable, outcomes, feats, swaps, elig_f_mar, out_div, lambda n: bool(n["A3_shangguan"]), stratify_by_gender=False),
        "female_zhengyin_protect": eval_person_single_arm("A3_f_zy", pids, usable, outcomes, feats, swaps, elig_f_mar, out_div, lambda n: bool(n["A3_zhengyin"]), stratify_by_gender=False),
        "male_neg_ctrl_zc_sg": eval_person_single_arm("A3_m_ctrl", pids, usable, outcomes, feats, swaps, elig_m_mar, out_div, lambda n: bool(n["A3"]), stratify_by_gender=False),
    }

    # A4-sub
    elig_all_mar = lambda pid, r, o: bool(o["ever_married"])
    a4_sub = {
        "mchong_nohe": eval_person_single_arm("A4_nohe", pids, usable, outcomes, feats, swaps, elig_all_mar, out_div, lambda n: bool(n["A4_mchong_nohe"])),
        "mchong_yhe": eval_person_single_arm("A4_yhe", pids, usable, outcomes, feats, swaps, elig_all_mar, out_div, lambda n: bool(n["A4_mchong_yhe"])),
        "mchong_hhe": eval_person_single_arm("A4_hhe", pids, usable, outcomes, feats, swaps, elig_all_mar, out_div, lambda n: bool(n["A4_mchong_hhe"])),
        "mchong_liuhe": eval_person_single_arm("A4_liuhe", pids, usable, outcomes, feats, swaps, elig_all_mar, out_div, lambda n: bool(n["A4_mchong_liuhe"])),
        "mchong_bansanhe": eval_person_single_arm("A4_bsh", pids, usable, outcomes, feats, swaps, elig_all_mar, out_div, lambda n: bool(n["A4_mchong_bansanhe"])),
        "male_A4": eval_person_single_arm("A4_m", pids, usable, outcomes, feats, swaps, elig_m_mar, out_div, lambda n: bool(n["A4"]), stratify_by_gender=False),
        "female_A4": eval_person_single_arm("A4_f", pids, usable, outcomes, feats, swaps, elig_f_mar, out_div, lambda n: bool(n["A4"]), stratify_by_gender=False),
    }

    # A6-sub & A7-sub
    elig_all = lambda pid, r, o: True
    out_dis_leg = lambda pid, r, o: bool(o["disaster_or_legal"])
    a6_sub = {
        "full_sanxing": eval_person_single_arm("A6_full", pids, usable, outcomes, feats, swaps, elig_all, out_dis_leg, lambda n: bool(n["A6_full_sanxing"])),
        "half_sanxing": eval_person_single_arm("A6_half", pids, usable, outcomes, feats, swaps, elig_all, out_dis_leg, lambda n: bool(n["A6_half_sanxing"])),
        "zimao_xing_separate": eval_person_single_arm("A6_zimao", pids, usable, outcomes, feats, swaps, elig_all, out_dis_leg, lambda n: bool(n["A6_zimao"])),
        "A6_disaster_only": eval_person_single_arm("A6_dis", pids, usable, outcomes, feats, swaps, elig_all, lambda pid, r, o: bool(o["disaster_only"]), lambda n: bool(n["A6"])),
        "A6_legal_only": eval_person_single_arm("A6_leg", pids, usable, outcomes, feats, swaps, elig_all, lambda pid, r, o: bool(o["legal_only"]), lambda n: bool(n["A6"])),
    }
    a7_sub = {
        "rich_only": eval_person_single_arm("A7_rich", pids, usable, outcomes, feats, swaps, lambda pid, r, o: o["wealth"] is not None, lambda pid, r, o: o["wealth"] == "rich", lambda n: bool(n["A7"])),
    }

    # A9-sub（金水伤官与土金伤官各自拆报）
    pool_a9 = lambda pid, r, o: (o["wealth"] is not None) or (o["career_type"] in ("gov", "biz", "corp", "free"))
    out_a9 = lambda pid, r, o: (o["wealth"] in ("middle_high", "rich")) or (o["career_type"] == "gov")
    a9_sub = {
        "jinshui_only": eval_person_two_arm("A9_jinshui", pids, usable, outcomes, feats, swaps, pool_a9, out_a9, lambda n: bool(n["A9_is_jinshui"]), lambda n: bool(n["A9_jinshui_arm1"])),
        "tujin_only": eval_person_two_arm("A9_tujin", pids, usable, outcomes, feats, swaps, pool_a9, out_a9, lambda n: bool(n["A9_is_tujin"]), lambda n: bool(n["A9_tujin_arm1"])),
    }

    return {
        "split": split_name,
        "A1_sub": a1_sub,
        "A2_sub": a2_sub,
        "A3_sub": a3_sub,
        "A4_sub": a4_sub,
        "A6_sub": a6_sub,
        "A7_sub": a7_sub,
        "A9_sub": a9_sub,
    }


# =====================================================================
# 5. Markdown 报告渲染（完整覆盖 PREREG.md v1.1 §6 复算接口）
# =====================================================================

def _src_summary_str(item: Dict[str, Any]) -> str:
    parts = []
    for s in SOURCES:
        sd = item["by_source"][s]
        tag = "" if sd["qualifies"] else "*"
        parts.append(f"{SOURCE_CN[s]}:{fmt(sd['effect'])}({sd['O']}){tag}")
    return " / ".join(parts) + f" · 同向:{item['positive_qualifying_sources']}/{item['qualifying_sources']}"


def render_markdown(
    verified_files: Sequence[str],
    res_disc: Dict[str, Any],
    res_hold: Dict[str, Any],
    res_full: Dict[str, Any],
    judgments: Sequence[Dict[str, Any]],
    sub_disc: Dict[str, Any],
    sub_full: Dict[str, Any],
) -> str:
    n_pass = sum(1 for j in judgments if j["final_verdict"].startswith("过线"))
    n_conflict = sum(1 for j in judgments if "冲突" in j["final_verdict"])
    n_clue = sum(1 for j in judgments if j["final_verdict"].startswith("线索"))
    n_down = sum(1 for j in judgments if j["final_verdict"].startswith("降级"))
    n_fail = len(judgments) - n_pass - n_conflict - n_clue - n_down

    lines: List[str] = [
        "# 精琢外部实证复核 v1（七加一 a7plus1.com）· A1–A9 预注册一次性检验结果报告",
        "",
        "> **合规与诚实边界声明**：",
        f"> 1. 启动前已通过 `locked_inputs.sha256` 全部 **{len(verified_files)}/{len(verified_files)}** 项 SHA-256 校验（`PREREG.md` SHA-256 `{EXPECTED_PREREG_SHA256}`，零篡改、零临时调参、单次运行）；",
        f"> 2. 严格按 `jz_clean_v1/split_70_30.json`（seed=20261225）切分为 **Discovery（{res_disc['n_usable']} 例）** 与 **Holdout（{res_hold['n_usable']} 例）**，各自独立计算基线与 500 次 `(gender, birth_year)` 桶内换盘零分布（seed={SWAP_SEED}）；**因 2,075 库整体既往被看过，任何过线条目最高仅标 Tier B 探索候选，绝不算真正未见外部盲测**；",
        "> 3. 严禁改动正式引擎 `aiXIANGFA/`、严禁触碰吕氏目录（`jz_clean_v1/lvshi/`、`jz_lvshi_clean_v1/`）与大赛题库、零调用付费 API；绝不因八字结果否定或削弱紫微斗数；",
        "> 4. `A1` 含 `evidence.md` `[L-16]` 同源成分；`A2` 为 `[S-02]` 同特征改宽口径 `gov` 复核（不可当原文处级 4.01%/1.49x 精确复刻）；`A5`（`[B-07]`）与 `A6/A7`（`[B-09]`）为既有黑名单同库重复验证，不作新发现。",
        "",
        "## 一、大白话总账（实话实说，不夸大、不放水）",
        "",
        f"- **主检验总览（`A1–A9`，Discovery 主 BH 家族实际规模 `M = {res_disc['bh_family_M']}`）**：",
        f"  - **过线（Tier B 探索候选）**：`{n_pass}` 条",
        f"  - **黑名单冲突·待吕氏外验**：`{n_conflict}` 条",
        f"  - **线索（待外部复核）**：`{n_clue}` 条",
        f"  - **未过 / 复现黑名单与站内证伪**：`{n_fail}` 条",
        f"  - **降级（盲态样本不足，不入 BH、不证伪）**：`{n_down}` 条",
        "",
    ]

    for j in judgments:
        lines.append(f"- **`{j['rule_id']}` → {j['final_verdict']}**：{j['reason']}")

    lines.extend([
        "",
        "---",
        "",
        "## 二、主检验结果总表（Discovery 先筛 · Holdout 唯一一次确认 · Full 透明参考）",
        "",
        "> **注**：分来源列带 `*` 表示该来源期望未达跨库门槛（单臂 `E_src<5.0`；两臂 `E_arm<3.0` 或合计 `<8.0`）。未获 Holdout 资格者其 Holdout 数值仅作透明留档，**严禁作为判定依据**。",
        "",
        f"### 2.1 Discovery 发现集主判定表（n={res_disc['n_usable']}，实际入 BH 家族 `M = {res_disc['bh_family_M']}`）",
        "",
        "| ID | 性质 | 时辰依赖 | 基线口径注记 | N(适用/阳性) | 覆盖率 | O / E | 主效应 [95% CI] | 双侧p(泊松/Fisher) | 换盘均值 / p_swap | BH q_swap (q_pois) | 三来源(693/铁口箓/PDF) | 盲态门槛 | 最终判定 |",
        "|---|---|---|---|---|---:|---:|---|---|---|---|---|---|---|",
    ])

    for d, j in zip(res_disc["primary"], judgments):
        ci_str = f"[{fmt(d['ci95_low'])}, {fmt(d['ci95_high'])}]"
        cov_s = f"{d['coverage_pct']}%" if not isinstance(d["coverage_pct"], str) else d["coverage_pct"]
        n_s = f"{d['n_eligible_persons']}/{d['n_target_events_or_pos']}"
        if d.get("n_person_years"):
            n_s += f" ({d['n_person_years']}py)"
        oe_str = f"{fmt(d['effect_value'])} {ci_str}"
        if d["rule_id"] in ("A8", "A9"):
            oe_str = f"Δ={fmt(d['effect_value'])} {ci_str} (臂1:{fmt(d['oe_arm1'])} vs 臂0:{fmt(d['oe_arm0'])})"
        lines.append(
            f"| **{d['rule_id']}** | {d['claim_type']} | {'是' if d['hour_dependent'] else '否'} | {d['baseline_spec']} | {n_s} | {cov_s} | "
            f"{d['observed_O']} / {d['expected_E']} | {oe_str} | {fmt_p(d['p_pois_or_fisher'])} | "
            f"{fmt(d['swap_null_mean'])} / {fmt_p(d['p_swap'])} | {fmt_p(d['q_swap'])} ({fmt_p(d['q_pois'])}) | "
            f"{_src_summary_str(d)} | {d['gate_status']} | **{j['final_verdict']}** |"
        )

    lines.extend([
        "",
        "### 2.2 Discovery vs Holdout（唯一一次确认）vs Full 全样本并排对照",
        "",
        "| ID | Discovery 主判定 | 获 Holdout 资格 | Holdout（n=621，仅资格者判定） | Full 全样本参考（n=2075，仅参考） | 最终裁决 |",
        "|---|---|---|---|---|---|",
    ])

    for d, h, f, j in zip(res_disc["primary"], res_hold["primary"], res_full["primary"], judgments):
        def brief(it: Dict[str, Any]) -> str:
            pf = "Δ=" if it["rule_id"] in ("A8", "A9") else ""
            return (
                f"{pf}{fmt(it['effect_value'])} [{fmt(it['ci95_low'])},{fmt(it['ci95_high'])}] "
                f"(N={it['n_eligible_persons']}/{it['n_target_events_or_pos']}, O/E={it['observed_O']}/{it['expected_E']}, "
                f"p_swap={fmt_p(it['p_swap'])}, q={fmt_p(it['q_swap'])})"
            )

        lines.append(
            f"| **{d['rule_id']}** | {brief(d)} | {'是' if j['holdout_eligible'] else '否'} | {brief(h)} | {brief(f)} | **{j['final_verdict']}** |"
        )

    lines.extend([
        "",
        f"### 2.3 Full 全样本透明参考表（n={res_full['n_usable']}，参考 BH `M = {res_full['bh_family_M']}`，不替代 Discovery 主判定）",
        "",
        "| ID | N(适用/阳性) | 覆盖率 | O / E | 主效应 [95% CI] | 双侧p | 换盘均值 / p_swap | 参考 q_swap | 三来源(693/铁口箓/PDF) | 门槛 |",
        "|---|---|---:|---:|---|---|---|---|---|---|",
    ])
    for f in res_full["primary"]:
        cov_s = f"{f['coverage_pct']}%" if not isinstance(f["coverage_pct"], str) else f["coverage_pct"]
        pf = "Δ=" if f["rule_id"] in ("A8", "A9") else ""
        lines.append(
            f"| **{f['rule_id']}** | {f['n_eligible_persons']}/{f['n_target_events_or_pos']} | {cov_s} | "
            f"{f['observed_O']} / {f['expected_E']} | {pf}{fmt(f['effect_value'])} [{fmt(f['ci95_low'])}, {fmt(f['ci95_high'])}] | "
            f"{fmt_p(f['p_pois_or_fisher'])} | {fmt(f['swap_null_mean'])} / {fmt_p(f['p_swap'])} | {fmt_p(f['q_swap'])} | "
            f"{_src_summary_str(f)} | {f['gate_status']} |"
        )

    # 第三部分：非 BH 机制附表（Discovery 与 Full）
    lines.extend([
        "",
        "---",
        "",
        "## 三、非主 BH 机制与阴性对照附表（纯描述，绝不计入 BH 家族、绝不充当过线依据）",
        "",
        "### 3.1 `A1-sub` 丧亲拆项、与 `evidence.md` `[L-16]` 并列对照、性别分拆及交叉错配安慰剂",
        "",
        "> **对照参考（`evidence.md` `[L-16] 丧亲双尺` 旧结果）**：大运地支=父财墓/母印墓 **`2.14x (p=0.0030)`**；丧父流年地支=财墓 **`1.55x`**（强伦理护栏：仅作择时参考，不得恐吓命主）。",
        "",
        "| 切分 | 子项 | 人数 / 事件数 | 覆盖率 | O / E | O/E [95% CI] | 泊松p | 换盘p_swap | 备注 |",
        "|---|---|---|---:|---:|---|---:|---:|---|",
    ])
    for sp_lbl, sb in (("Discovery", sub_disc["A1_sub"]), ("Full", sub_full["A1_sub"])):
        items_a1 = [
            ("线索① 大运支伏吟（明确父/母双轨）", sb["cue1_fuyin_fm165"], "新增成分"),
            ("线索① 大运支伏吟（全部 death_parent）", sb["cue1_fuyin_all_dp"], "全丧亲敏感性"),
            ("线索② 流年支=父母星墓（双轨合并）", sb["cue2_star_grave_fm"], "同源 [L-16]"),
            ("线索② 丧父流年财墓（单列）", sb["cue2_father_l16_compare"], "并列对照 L-16 旧 1.55x"),
            ("线索② 丧母流年印墓（单列）", sb["cue2_mother_only"], "新增丧母侧"),
            ("L-16 对照：大运支=父财墓/母印墓（双轨）", sb["l16_dy_star_grave_fm"], "并列对照 L-16 旧 2.14x"),
            ("A1 并联·丧父单列", sb["A1_father_only"], "父轨"),
            ("A1 并联·丧母单列", sb["A1_mother_only"], "母轨"),
            ("A1 并联·男命分拆", sb["A1_male_only"], "性别分拆"),
            ("A1 并联·女命分拆", sb["A1_female_only"], "性别分拆"),
            ("交叉错配安慰剂（父用印墓 / 母用财墓）", sb["placebo_cross_mismatch"], "阴性对照（预期≈1.0）"),
            ("文26 线索③ 大运整柱伏吟父母星柱", sb["cue3_dayun_star_pillar"], "极窄覆盖纯描述"),
        ]
        for lbl, it, note in items_a1:
            if "n_eligible_persons" in it:
                np_ne = f"{it['n_eligible_persons']} / {it['n_target_events_or_pos']}"
                o_e = f"{it['observed_O']} / {it['expected_E']}"
                oe_ci = f"{fmt(it['effect_value'])} [{fmt(it['ci95_low'])}, {fmt(it['ci95_high'])}]"
                pp = fmt_p(it["p_pois_or_fisher"])
                ps = fmt_p(it["p_swap"])
                cov = f"{it['coverage_pct']}%"
            else:
                np_ne = f"{it['n_persons']} / {it['n_events']}"
                o_e = f"{it['O']} / {it['E']}"
                oe_ci = f"{fmt(it['OE'])} [{fmt(it['ci95_low'])}, {fmt(it['ci95_high'])}]"
                pp = fmt_p(it["p_pois"])
                ps = fmt_p(it["p_swap"])
                cov = f"{it['coverage_pct']}%"
            lines.append(f"| {sp_lbl} | {lbl} | {np_ne} | {cov} | {o_e} | {oe_ci} | {pp} | {ps} | {note} |")

    def append_single_sub_section(title: str, sub_key: str, mapping: Sequence[Tuple[str, str, str]]) -> None:
        lines.extend([
            "",
            f"### {title}",
            "",
            "| 切分 | 子项 | 适用/阳性 | 覆盖率 | 触发率 / 对照率 | O / E | O/E [95% CI] | Fisher p | 换盘 p_swap | 备注 |",
            "|---|---|---|---:|---|---:|---|---:|---:|---|",
        ])
        for sp_lbl, root_sb in (("Discovery", sub_disc[sub_key]), ("Full", sub_full[sub_key])):
            for k, lbl, note in mapping:
                it = root_sb[k]
                lines.append(
                    f"| {sp_lbl} | {lbl} | {it['n_eligible_persons']}/{it['n_target_events_or_pos']} | {it['coverage_pct']}% | "
                    f"{fmt(it['raw_rate_trig_pct'], 1)}% / {fmt(it['raw_rate_ctrl_pct'], 1)}% | "
                    f"{it['observed_O']} / {it['expected_E']} | {fmt(it['effect_value'])} [{fmt(it['ci95_low'])}, {fmt(it['ci95_high'])}] | "
                    f"{fmt_p(it['p_fisher'])} | {fmt_p(it['p_swap'])} | {note} |"
                )

    append_single_sub_section(
        "3.2 `A2-sub` 当官格局梯度、`[S-02]` 反低组对照与文03时柱正官一位",
        "A2_sub",
        [
            ("full_cohort_denom", "A2 全队列分母敏感性（含 null/student）", "分母敏感性"),
            ("s02_low_guan_ge2_yin_lt2", "[S-02] 护栏对照：官杀≥2 且 印<2", "S-02 旧报反低 0.45x"),
            ("guan_only_no_yin", "单有官杀无印（官≥1 ∧ 印=0）", "文03单星对照(0.95)"),
            ("yin_only_no_guan", "单有印无官杀（印≥1 ∧ 官=0）", "文03单星对照(0.81)"),
            ("both_ge1", "官印同现（官≥1 ∧ 印≥1）", "文03宽档(1.30)"),
            ("hour_zhengguan_only", "文03 现代时柱正官一位且无七杀", "文03 现代 1.52"),
        ],
    )

    append_single_sub_section(
        "3.3 `A3-sub` 女命日支十神细拆与男命阴性对照",
        "A3_sub",
        [
            ("female_zhengcai", "女命日支坐正财", "文12/17 最凶项"),
            ("female_shangguan", "女命日支坐伤官", "文12 次凶项"),
            ("female_zhengyin_protect", "女命日支坐正印（保护对照）", "文12/17 预期<1"),
            ("male_neg_ctrl_zc_sg", "男命日支坐正财/伤官（性别阴性对照）", "预期持平或反向"),
        ],
    )

    append_single_sub_section(
        "3.4 `A4-sub` 夫妻宫一冲一合结构细分",
        "A4_sub",
        [
            ("mchong_nohe", "单月冲日支、年时无合", "文23 仅 28.5%"),
            ("mchong_yhe", "月冲 + 年支合", "文23 较强"),
            ("mchong_hhe", "月冲 + 时支合", "文23 拆项"),
            ("mchong_liuhe", "月冲 + 六合", "文23 拆项"),
            ("mchong_bansanhe", "月冲 + 半三合", "文23 拆项"),
            ("male_A4", "男命 A4", "性别分拆"),
            ("female_A4", "女命 A4", "性别分拆"),
        ],
    )

    append_single_sub_section(
        "3.5 `A6-sub` 原局全/半三刑、子卯刑单列对照与灾病/官非分拆",
        "A6_sub",
        [
            ("full_sanxing", "原局全三刑（寅巳申 或 丑戌未）", "全三刑"),
            ("half_sanxing", "原局半三刑（仅见两异支）", "半三刑"),
            ("zimao_xing_separate", "原局子卯刑（单列对照，V5.5-S1含子卯）", "口径差对照"),
            ("A6_disaster_only", "A6 → 纯灾病意外（illness/surgery/accident）", "结局拆项"),
            ("A6_legal_only", "A6 → 纯官非入狱（prison/lawsuit）", "结局拆项"),
        ],
    )

    append_single_sub_section(
        "3.6 `A7-sub` 原局财库 → 极富档 (`static.wealth == 'rich'`)",
        "A7_sub",
        [
            ("rich_only", "原局带财库 → rich 单列", "极富档纯描述"),
        ],
    )

    lines.extend([
        "",
        "### 3.7 `A9-sub` 调候伤官两格各自拆报（金水伤官 vs 土金伤官）",
        "",
        "| 切分 | 子格 | 条件子集 N/阳性 | 两臂人数 (臂1/臂0) | 原始高成就率 (臂1/臂0) | 臂1 O/E vs 臂0 O/E | Δ [95% CI] | Fisher p | 换盘 p_swap |",
        "|---|---|---|---|---|---|---|---|---|",
    ])
    for sp_lbl, sb in (("Discovery", sub_disc["A9_sub"]), ("Full", sub_full["A9_sub"])):
        for k, lbl in (("jinshui_only", "金水伤官（透官杀 vs 不透）"), ("tujin_only", "土金伤官（真印[含藏干根] vs 假印/无印）")):
            it = sb[k]
            lines.append(
                f"| {sp_lbl} | {lbl} | {it['n_eligible_persons']}/{it['n_target_events_or_pos']} | "
                f"{it['n_arm1']}/{it['n_arm0']} | {fmt(it['raw_rate_arm1_pct'], 1)}% / {fmt(it['raw_rate_arm0_pct'], 1)}% | "
                f"{fmt(it['oe_arm1'])} vs {fmt(it['oe_arm0'])} | Δ={fmt(it['effect_value'])} [{fmt(it['ci95_low'])}, {fmt(it['ci95_high'])}] | "
                f"{fmt_p(it['p_pois_or_fisher'])} | {fmt_p(it['p_swap'])} |"
            )

    lines.append("")
    return "\n".join(lines)


# =====================================================================
# 6. 纯内存合成冒烟测试（零读取真实数据，用于锁定前验证代码零 Bug）
# =====================================================================

def run_synthetic_smoke_test() -> None:
    """仅用随机合成命盘与随机合成标签跑通全流程（含换盘、BH、附表与 Markdown/JSON 渲染），零读取真实文件。"""
    af.run_synthetic_self_tests()
    rng = random.Random(42)
    usable: Dict[str, dict] = {}
    labels_list: List[dict] = []
    disc_pids: List[str] = []
    hold_pids: List[str] = []

    careers = ("gov", "biz", "corp", "free", "student", None)
    wealths = ("rich", "middle_high", "normal", "poor", None)
    edus = ("master_plus", "bachelor", "associate", "high", None)
    mhs = ("one_marriage", "divorced", "remarried", "unmarried", None)

    for i in range(600):
        pid = f"SYN{i:04d}"
        by = rng.randint(1960, 1995)
        gender = "男" if i % 2 == 0 else "女"
        src = SOURCES[i % 3]
        pillars = [rng.choice(af.JIAZI) for _ in range(4)]
        usable[pid] = {
            "pid": pid,
            "primary": src,
            "gender": gender,
            "birth_year": by,
            "pillars": pillars,
            "start_age": rng.uniform(1.0, 9.0),
            "ziwei": None,
        }
        evs = []
        if rng.random() < 0.18:
            evs.append({"year": min(2024, by + rng.randint(10, 50)), "year_precision": "exact", "subject": "self", "cat": "death_parent", "quote": "父亲去世"})
        if rng.random() < 0.10:
            evs.append({"year": min(2024, by + rng.randint(10, 50)), "year_precision": "exact", "subject": "self", "cat": "death_parent", "quote": "母亲去世"})
        if rng.random() < 0.25:
            evs.append({"year": min(2024, by + rng.randint(20, 45)), "year_precision": "exact", "subject": "self", "cat": "divorce", "quote": "离婚"})
        if rng.random() < 0.30:
            evs.append({"year": min(2024, by + rng.randint(18, 50)), "year_precision": "exact", "subject": "self", "cat": "illness", "quote": "生病"})
        labels_list.append({
            "pid": pid,
            "events": evs,
            "static": {
                "career_type": rng.choice(careers),
                "wealth": rng.choice(wealths),
                "edu": rng.choice(edus),
                "marriage_history": rng.choice(mhs),
            },
        })
        (disc_pids if i < 420 else hold_pids).append(pid)

    feats = precompute_features(usable)
    outcomes = parse_outcomes(labels_list)

    # 冒烟测试用 20 次换盘快速验证全部代码路径
    global N_SWAP
    old_n = N_SWAP
    N_SWAP = 20
    try:
        res_d = evaluate_split("discovery", disc_pids, usable, outcomes, feats)
        res_h = evaluate_split("holdout", hold_pids, usable, outcomes, feats)
        res_f = evaluate_split("full", sorted(usable.keys()), usable, outcomes, feats)
        judg = [judge_rule(d, h) for d, h in zip(res_d["primary"], res_h["primary"])]
        sub_d = evaluate_sub_tables("discovery", disc_pids, usable, outcomes, feats, res_d["swaps"])
        sub_f = evaluate_sub_tables("full", sorted(usable.keys()), usable, outcomes, feats, res_f["swaps"])
        md = render_markdown(["SMOKE_TEST"], res_d, res_h, res_f, judg, sub_d, sub_f)
        payload = {
            "discovery": {k: v for k, v in res_d.items() if k != "swaps"},
            "holdout": {k: v for k, v in res_h.items() if k != "swaps"},
            "full": {k: v for k, v in res_f.items() if k != "swaps"},
            "judgments": judg,
            "sub_discovery": sub_d,
            "sub_full": sub_f,
        }
        json.dumps(payload, ensure_ascii=False)
        assert len(md) > 2000 and "A1-sub" in md and "A9-sub" in md
        print(f"[SYNTHETIC SMOKE TEST OK] End-to-end pipeline verified on 600 synthetic records (ZERO real data touched; md_len={len(md)}).")
    finally:
        N_SWAP = old_n


def main() -> None:
    ap = argparse.ArgumentParser(description="精琢外部实证复核 v1（七加一）一次性评估脚本")
    ap.add_argument("--synthetic-smoke-test", action="store_true", help="仅用内存合成数据跑端到端代码冒烟测试（零读真实数据）")
    args = ap.parse_args()

    if args.synthetic_smoke_test:
        run_synthetic_smoke_test()
        return

    # 第一步：强制校验全部锁定文件 SHA-256（不通过即 exit 1）
    verified_files = verify_lockfile()
    print(f"[LOCK CHECK] {len(verified_files)}/{len(verified_files)} locked_inputs.sha256 OK")

    # 同步执行纯合成特征断言确保特征实现健康
    af.run_synthetic_self_tests()

    raw_list = json.loads(RAW_PATH.read_text(encoding="utf-8"))
    labels_list = json.loads(LABELS_PATH.read_text(encoding="utf-8"))
    split_obj = json.loads(SPLIT_PATH.read_text(encoding="utf-8"))

    usable: Dict[str, dict] = {}
    for r in raw_list:
        if (
            isinstance(r.get("birth_year"), int)
            and r.get("gender") in ("男", "女")
            and r.get("pillars")
            and len(r["pillars"]) == 4
            and all(x in af.JIAZI_SET for x in r["pillars"])
        ):
            usable[r["pid"]] = r

    disc_set = set(split_obj["discovery"])
    hold_set = set(split_obj["holdout"])
    pids_disc = sorted(pid for pid in usable if pid in disc_set)
    pids_hold = sorted(pid for pid in usable if pid in hold_set)
    pids_full = sorted(usable.keys())
    print(f"[SAMPLES] usable full={len(pids_full)}, discovery={len(pids_disc)}, holdout={len(pids_hold)}")

    feats = precompute_features(usable)
    outcomes = parse_outcomes(labels_list)

    res_disc = evaluate_split("discovery", pids_disc, usable, outcomes, feats)
    res_hold = evaluate_split("holdout", pids_hold, usable, outcomes, feats)
    res_full = evaluate_split("full", pids_full, usable, outcomes, feats)

    judgments = [judge_rule(d, h) for d, h in zip(res_disc["primary"], res_hold["primary"])]
    for d, j in zip(res_disc["primary"], judgments):
        d["holdout_eligible"] = j["holdout_eligible"]
        d["final_verdict"] = j["final_verdict"]
    sub_disc = evaluate_sub_tables("discovery", pids_disc, usable, outcomes, feats, res_disc["swaps"])
    sub_full = evaluate_sub_tables("full", pids_full, usable, outcomes, feats, res_full["swaps"])

    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    md_text = render_markdown(verified_files, res_disc, res_hold, res_full, judgments, sub_disc, sub_full)
    OUT_MD.write_text(md_text, encoding="utf-8")

    payload = {
        "compliance": {
            "prereg_sha256": EXPECTED_PREREG_SHA256,
            "locked_files_verified": verified_files,
            "swap_seed": SWAP_SEED,
            "n_swap": N_SWAP,
            "lvshi_touched": False,
            "contest_touched": False,
            "engine_modified": False,
        },
        "samples": {
            "usable_full": len(pids_full),
            "usable_discovery": len(pids_disc),
            "usable_holdout": len(pids_hold),
        },
        "judgments": judgments,
        "discovery": {k: v for k, v in res_disc.items() if k != "swaps"},
        "holdout": {k: v for k, v in res_hold.items() if k != "swaps"},
        "full": {k: v for k, v in res_full.items() if k != "swaps"},
        "sub_discovery": sub_disc,
        "sub_full": sub_full,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[DONE] Wrote {OUT_MD} and {OUT_JSON}")


if __name__ == "__main__":
    main()
