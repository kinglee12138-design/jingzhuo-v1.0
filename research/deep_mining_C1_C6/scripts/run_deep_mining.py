#!/usr/bin/env python3
"""
精琢深度挖掘 v1 · C1–C6 预注册方案一次性评估脚本
================================================
严格合规声明：
1. 启动首行校验 locked_inputs.sha256（10/10 项全 OK 方可继续）；
2. 100% 复用 scripts/feature_defs.py 的零自由度定义，零临时改阈值；
3. 严格接入 jz_clean_v1/split_70_30.json（discovery 1,454 / holdout 621），
   各自独立计算基线事件率与 500 次同性别同出生年换盘零分布（seed=20261228），
   严禁跨集借用或用 holdout 调参；
4. 零改动正式引擎 aiXIANGFA/，零触碰 2018–2024 算命师大赛题库，零调用付费 API；
5. 全部产出写入 jz_deep_mining_v1/outputs/results.md 与 outputs/results.json。
"""

from __future__ import annotations

import collections
import hashlib
import json
import math
import random
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
BASE_DIR = SCRIPT_DIR.parent
ROOT = BASE_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))
sys.dont_write_bytecode = True

import feature_defs as fd  # noqa: E402

LOCKFILE = BASE_DIR / "locked_inputs.sha256"
RAW_PATH = ROOT / "jz_clean_v1" / "core_corpus_raw.json"
LABELS_PATH = ROOT / "jz_clean_v1" / "full_run" / "all_2075_labels.json"
SPLIT_PATH = ROOT / "jz_clean_v1" / "split_70_30.json"
OUT_MD = BASE_DIR / "outputs" / "results.md"
OUT_JSON = BASE_DIR / "outputs" / "results.json"

SOURCES = ("k693", "tkl", "pdf")
SOURCE_CN = {"k693": "693", "tkl": "铁口箓", "pdf": "PDF"}
SWAP_SEED = 20261228
N_SWAP = 500


# =====================================================================
# 1. 锁定校验与统计函数
# =====================================================================

def verify_lockfile() -> List[str]:
    assert LOCKFILE.exists(), f"Missing lockfile: {LOCKFILE}"
    verified: List[str] = []
    for line in LOCKFILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        expected, relpath = line.split(None, 1)
        target = ROOT / relpath.strip()
        assert target.exists(), f"Locked file missing: {target}"
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        assert actual == expected, f"SHA-256 mismatch on {relpath}: {actual} != {expected}"
        verified.append(relpath.strip())
    assert len(verified) == 10, f"Expected 10 locked inputs, got {len(verified)}"
    return verified


def pois_cdf(k: int, mu: float) -> float:
    if mu <= 0:
        return 1.0 if k >= 0 else 0.0
    if k < 0:
        return 0.0
    # 对大 mu 用 log-space 防 exp(-mu) 下溢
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


def pois_p1_gt(o: int, e: float) -> float:
    if e <= 0:
        return 1.0
    return max(0.0, min(1.0, 1.0 - (pois_cdf(o - 1, e) if o > 0 else 0.0)))


def byar_ci(o: int, e: float) -> Tuple[float, float]:
    if e <= 0:
        return (float("nan"), float("nan"))
    lo = o * (1.0 - 1.0 / (9.0 * o) - 1.96 / (3.0 * math.sqrt(o))) ** 3 / e if o > 0 else 0.0
    hi = (o + 1) * (1.0 - 1.0 / (9.0 * (o + 1)) + 1.96 / (3.0 * math.sqrt(o + 1))) ** 3 / e
    return (max(0.0, lo), hi)


def binom_p2_exact(k: int, n: int, p0: float) -> float:
    """两独立泊松率比较的精确条件二项双侧 p 值：O1 | (O1+O2=n) ~ Bin(n, E1/(E1+E2))。"""
    if n <= 0 or p0 <= 0.0 or p0 >= 1.0:
        return 1.0
    log_p = math.log(p0)
    log_q = math.log(1.0 - p0)
    lgamma_n1 = math.lgamma(n + 1)

    def pmf(x: int) -> float:
        return math.exp(lgamma_n1 - math.lgamma(x + 1) - math.lgamma(n - x + 1) + x * log_p + (n - x) * log_q)

    cdf_le = sum(pmf(x) for x in range(0, k + 1))
    cdf_ge = sum(pmf(x) for x in range(k, n + 1))
    return min(1.0, 2.0 * min(cdf_le, cdf_ge))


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


def normal_p2_from_z(z: float) -> float:
    if math.isnan(z) or math.isinf(z):
        return 1.0
    return math.erfc(abs(z) / math.sqrt(2.0))


# =====================================================================
# 2. 预计算全部合法命盘特征（100% 复用 feature_defs.py）
# =====================================================================

def precompute_chart_features(usable: Dict[str, dict]) -> Dict[str, dict]:
    """返回每个 pid 的原局档案及各规则在 16..50 岁（≤2024）的触发年份集合。"""
    out: Dict[str, dict] = {}
    for pid, r in usable.items():
        pillars = r["pillars"]
        by = r["birth_year"]
        gender = r["gender"]
        start_age = r["start_age"]
        ziwei_iso = None
        if isinstance(r.get("ziwei"), list) and r["ziwei"]:
            ziwei_iso = r["ziwei"][0]

        prof = fd.compute_natal_profile(pillars)
        dm = prof["dm"]
        sets: Dict[str, Set[int]] = collections.defaultdict(set)

        for y in range(by + 16, min(2024, by + 50) + 1):
            ln_gz = fd.year_gz(y)
            dy_gz = fd.dayun_gz_for_year(pillars, gender, by, start_age, ziwei_iso, y)
            f = fd.eval_year_features(prof, dy_gz, ln_gz)

            if f["C1"]:
                sets["C1"].add(y)
            if f["C2"]:
                sets["C2"].add(y)
            if f["C3"]:
                sets["C3"].add(y)
            # C3 病A/B/C 拆项（纯描述子表，严格复用 feature_defs._stem_unblocked）
            if dy_gz is not None and fd._stem_unblocked(ln_gz[0], ln_gz[1], dy_gz[0]):
                ln_g5 = fd.cat5(dm, ln_gz[0])
                if prof["ill_a"] and ln_g5 in ("财", "印"):
                    sets["C3_A"].add(y)
                if prof["ill_b"] and any(frozenset((ln_gz[0], o)) in fd.GAN_WUHE for o in prof["guan_stems"]):
                    sets["C3_B"].add(y)
                if prof["ill_c"] and ln_g5 in ("食伤", "官杀"):
                    sets["C3_C"].add(y)

            coup = f["coupling"]
            if f["S1"]:
                sets["S1"].add(y)
                sets["S1_pure" if f["pure_or_sheng"] else "S1_clash"].add(y)
                sets[f"S1_{coup}"].add(y)
            if f["S2"]:
                sets["S2"].add(y)
                sets["S2_pure" if f["pure_or_sheng"] else "S2_clash"].add(y)
                sets[f"S2_{coup}"].add(y)
            if f["R2_ref"]:
                sets["R2_pure" if f["pure_or_sheng"] else "R2_clash"].add(y)
                sets[f"R2_{coup}"].add(y)
            if f["R4_ref"]:
                sets["R4_pure" if f["pure_or_sheng"] else "R4_clash"].add(y)
                sets[f"R4_{coup}"].add(y)

            if prof["c5a_group"]:
                if f["C5_soil"] == "WET":
                    sets["C5a_wet"].add(y)
                elif f["C5_soil"] == "DRY":
                    sets["C5a_dry"].add(y)
            if prof["c5b_group"]:
                if f["C5_soil"] == "WET":
                    sets["C5b_wet"].add(y)
                elif f["C5_soil"] == "DRY":
                    sets["C5b_dry"].add(y)

            if f["C6a"]:
                sets["C6a"].add(y)
            if f["C6b"]:
                sets["C6b"].add(y)

        out[pid] = {
            "C1_group": (prof["strength"] > 0.0) and (prof["tg_ratio"]["财"] <= 0.15),
            "C2_group": (prof["strength"] > 0.0) and (prof["tg_ratio"]["官杀"] <= 0.15),
            "C3_group": bool(prof["ill_a"] or prof["ill_b"] or prof["ill_c"]),
            "C3_A_group": bool(prof["ill_a"]),
            "C3_B_group": bool(prof["ill_b"]),
            "C3_C_group": bool(prof["ill_c"]),
            "S1_group": True,
            "S2_group": bool(prof["strength"] > 0.0),
            "C5a_group": bool(prof["c5a_group"]),
            "C5b_group": bool(prof["c5b_group"]),
            "C6_group": (prof["strength"] <= -0.15) and ((prof["tg_ratio"]["财"] + prof["tg_ratio"]["官杀"]) >= 0.45),
            "sets": dict(sets),
        }
    return out


# =====================================================================
# 3. 数据集展开、换盘生成与三类评估器（单条件 / C4两臂 / C5四格交互）
# =====================================================================

def make_swaps(pids: Sequence[str], usable: Dict[str, dict], n_swap: int = N_SWAP, seed: int = SWAP_SEED) -> List[Dict[str, str]]:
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


def build_cohort(
    pids: Sequence[str],
    usable: Dict[str, dict],
    events_by_pid: Dict[str, Dict[str, Set[int]]],
    cats: Set[str],
    lo: int,
    hi: int,
    pid_filter: Optional[Callable[[str], bool]] = None,
) -> dict:
    """构建在 [lo, hi]（≤2024）至少出现 1 次目标合集事件的命主逐年展开队列。"""
    raw_rows: List[Tuple[str, int, Tuple[int, int], int]] = []
    num: Dict[Tuple[int, int], int] = collections.Counter()
    den: Dict[Tuple[int, int], int] = collections.Counter()

    for pid in sorted(pids):
        if pid_filter is not None and not pid_filter(pid):
            continue
        by = usable[pid]["birth_year"]
        ev_years: Set[int] = set()
        for c in cats:
            ev_years |= events_by_pid[pid].get(c, set())
        hi_y = min(2024, by + hi)
        lo_y = by + lo
        if lo_y > hi_y:
            continue
        span = range(lo_y, hi_y + 1)
        if not any(y in ev_years for y in span):
            continue
        for y in span:
            hit = 1 if y in ev_years else 0
            cell = (y - by, by // 10)
            raw_rows.append((pid, y, cell, hit))
            num[cell] += hit
            den[cell] += 1

    rate = {cell: num[cell] / den[cell] for cell in den}
    pid_ymap: Dict[str, Dict[int, Tuple[float, int]]] = collections.defaultdict(dict)
    pid_events: Dict[str, int] = collections.Counter()
    for pid, y, cell, hit in raw_rows:
        pid_ymap[pid][y] = (rate[cell], hit)
        if hit:
            pid_events[pid] += 1

    return {
        "pids": list(pid_ymap.keys()),
        "pid_ymap": dict(pid_ymap),
        "pid_events": dict(pid_events),
        "n_people": len(pid_ymap),
        "person_years": len(raw_rows),
        "total_events": sum(pid_events.values()),
    }


def eval_set_oe(
    cohort: dict,
    feats: Dict[str, dict],
    usable: Dict[str, dict],
    set_key: str,
    mapping: Optional[Dict[str, str]] = None,
    source: Optional[str] = None,
) -> Tuple[int, float, int]:
    o = 0
    e = 0.0
    n = 0
    pid_ymap = cohort["pid_ymap"]
    for pid, ymap in pid_ymap.items():
        if source is not None and usable[pid]["primary"] != source:
            continue
        donor = mapping[pid] if mapping is not None else pid
        trig = feats[donor]["sets"].get(set_key)
        if not trig:
            continue
        for y in trig:
            val = ymap.get(y)
            if val is not None:
                e += val[0]
                o += val[1]
                n += 1
    return o, e, n


def run_single_rule(
    rule_id: str,
    label: str,
    group_key: str,
    set_key: str,
    cohort: dict,
    feats: Dict[str, dict],
    usable: Dict[str, dict],
    swaps: List[Dict[str, str]],
) -> dict:
    n_group_people = sum(1 for pid in cohort["pids"] if feats[pid][group_key])
    n_group_events = sum(cohort["pid_events"][pid] for pid in cohort["pids"] if feats[pid][group_key])

    o, e, n = eval_set_oe(cohort, feats, usable, set_key)
    ratio = o / e if e > 0 else float("nan")
    ci = byar_ci(o, e)
    p_pois = pois_p2(o, e)
    p_pois_gt = pois_p1_gt(o, e)

    null_vals = []
    for m in swaps:
        so, se, _ = eval_set_oe(cohort, feats, usable, set_key, mapping=m)
        null_vals.append(so / se if se > 0 else 0.0)
    swap_mean = sum(null_vals) / len(null_vals) if (null_vals and not math.isnan(ratio)) else float("nan")
    swap_p = (
        (1 + sum(1 for x in null_vals if x >= ratio)) / (1 + len(null_vals))
        if (null_vals and not math.isnan(ratio))
        else float("nan")
    )

    bysrc = {}
    src_eligible = 0
    src_same_dir = 0
    for s in SOURCES:
        so, se, sn = eval_set_oe(cohort, feats, usable, set_key, source=s)
        sr = so / se if se > 0 else None
        bysrc[s] = {"o": so, "e": round(se, 2), "n": sn, "oe": round(sr, 2) if sr is not None else None}
        if se >= 5.0:
            src_eligible += 1
            if sr is not None and sr > 1.0:
                src_same_dir += 1

    # 盲于实际命中 O 的样本量门槛：N_group_events >= 50 且 E >= 15.0
    meets_gate = (n_group_events >= 50) and (e >= 15.0)
    gate_reason = ""
    if not meets_gate:
        reasons = []
        if n_group_events < 50:
            reasons.append(f"适用人群事件数N={n_group_events}<50")
        if e < 15.0:
            reasons.append(f"期望E={e:.2f}<15")
        gate_reason = "；".join(reasons)

    py = cohort["person_years"]
    return {
        "id": rule_id,
        "label": label,
        "kind": "single",
        "cohort_people": cohort["n_people"],
        "cohort_events": cohort["total_events"],
        "person_years": py,
        "n_group_people": n_group_people,
        "n_events_gate": n_group_events,
        "n_trig_py": n,
        "cover": n / py if py > 0 else 0.0,
        "usual": e / n if n > 0 else 0.0,
        "seen": o / n if n > 0 else 0.0,
        "o": o,
        "e": e,
        "stat": ratio,
        "ci": ci,
        "p_pois": p_pois,
        "p_pois_gt": p_pois_gt,
        "swap_mean": swap_mean,
        "swap_p": swap_p,
        "bysrc": bysrc,
        "src_eligible": src_eligible,
        "src_same_dir": src_same_dir,
        "src_pass": (src_eligible >= 2) and (src_same_dir >= 2),
        "meets_gate": meets_gate,
        "gate_reason": gate_reason,
    }


def run_c4_contrast(
    rule_id: str,
    label: str,
    pure_key: str,
    clash_key: str,
    cohort: dict,
    feats: Dict[str, dict],
    usable: Dict[str, dict],
    swaps: List[Dict[str, str]],
) -> dict:
    op, ep, np_ = eval_set_oe(cohort, feats, usable, pure_key)
    oc, ec, nc = eval_set_oe(cohort, feats, usable, clash_key)
    oep = op / ep if ep > 0 else float("nan")
    oec = oc / ec if ec > 0 else float("nan")
    delta = (oep - oec) if (ep > 0 and ec > 0) else float("nan")
    rr = (oep / oec) if (ep > 0 and ec > 0 and oec > 0) else float("nan")
    n_parent_events = op + oc
    p0 = ep / (ep + ec) if (ep + ec) > 0 else 0.5
    p_pois = binom_p2_exact(op, n_parent_events, p0)

    null_vals = []
    for m in swaps:
        sop, sep, _ = eval_set_oe(cohort, feats, usable, pure_key, mapping=m)
        soc, sec, _ = eval_set_oe(cohort, feats, usable, clash_key, mapping=m)
        if sep > 0 and sec > 0:
            null_vals.append(sop / sep - soc / sec)
        else:
            null_vals.append(0.0)
    swap_mean = sum(null_vals) / len(null_vals) if (null_vals and not math.isnan(delta)) else float("nan")
    swap_p = (
        (1 + sum(1 for x in null_vals if x >= delta)) / (1 + len(null_vals))
        if (null_vals and not math.isnan(delta))
        else float("nan")
    )

    bysrc = {}
    src_eligible = 0
    src_same_dir = 0
    for s in SOURCES:
        sop, sep, _ = eval_set_oe(cohort, feats, usable, pure_key, source=s)
        soc, sec, _ = eval_set_oe(cohort, feats, usable, clash_key, source=s)
        soep = sop / sep if sep > 0 else None
        soec = soc / sec if sec > 0 else None
        sd = (soep - soec) if (soep is not None and soec is not None) else None
        bysrc[s] = {
            "o_pure": sop, "e_pure": round(sep, 2), "oe_pure": round(soep, 2) if soep is not None else None,
            "o_clash": soc, "e_clash": round(sec, 2), "oe_clash": round(soec, 2) if soec is not None else None,
            "delta": round(sd, 2) if sd is not None else None,
            "o": sop + soc,
        }
        if sep >= 5.0 and sec >= 5.0:
            src_eligible += 1
            if sd is not None and sd > 0.0:
                src_same_dir += 1

    meets_gate = (n_parent_events >= 50) and (ep >= 15.0) and (ec >= 15.0)
    gate_reason = ""
    if not meets_gate:
        reasons = []
        if n_parent_events < 50:
            reasons.append(f"父信号内事件N={n_parent_events}<50")
        if ep < 15.0:
            reasons.append(f"顺柱E={ep:.2f}<15")
        if ec < 15.0:
            reasons.append(f"逆柱E={ec:.2f}<15")
        gate_reason = "；".join(reasons)

    py = cohort["person_years"]
    return {
        "id": rule_id,
        "label": label,
        "kind": "c4_contrast",
        "cohort_people": cohort["n_people"],
        "cohort_events": cohort["total_events"],
        "person_years": py,
        "n_events_gate": n_parent_events,
        "n_trig_py": np_ + nc,
        "cover": (np_ + nc) / py if py > 0 else 0.0,
        "o_pure": op, "e_pure": ep, "n_pure": np_, "oe_pure": oep, "ci_pure": byar_ci(op, ep),
        "o_clash": oc, "e_clash": ec, "n_clash": nc, "oe_clash": oec, "ci_clash": byar_ci(oc, ec),
        "usual": (ep + ec) / (np_ + nc) if (np_ + nc) > 0 else 0.0,
        "seen": (op + oc) / (np_ + nc) if (np_ + nc) > 0 else 0.0,
        "o": n_parent_events,
        "e": ep + ec,
        "stat": delta,
        "rr": rr,
        "p_pois": p_pois,
        "swap_mean": swap_mean,
        "swap_p": swap_p,
        "bysrc": bysrc,
        "src_eligible": src_eligible,
        "src_same_dir": src_same_dir,
        "src_pass": (src_eligible >= 2) and (src_same_dir >= 2),
        "meets_gate": meets_gate,
        "gate_reason": gate_reason,
    }


def run_c5_interaction(
    rule_id: str,
    label: str,
    favorable_soil_key: str,
    unfavorable_soil_key: str,
    cohort_pos: dict,
    cohort_neg: dict,
    feats: Dict[str, dict],
    usable: Dict[str, dict],
    swaps: List[Dict[str, str]],
) -> dict:
    ofp, efp, nfp = eval_set_oe(cohort_pos, feats, usable, favorable_soil_key)
    oup, eup, nup = eval_set_oe(cohort_pos, feats, usable, unfavorable_soil_key)
    ofn, efn, nfn = eval_set_oe(cohort_neg, feats, usable, favorable_soil_key)
    oun, eun, nun = eval_set_oe(cohort_neg, feats, usable, unfavorable_soil_key)

    def calc_d(a_o, a_e, b_o, b_e, c_o, c_e, d_o, d_e) -> float:
        if min(a_e, b_e, c_e, d_e) <= 0:
            return float("nan")
        return (a_o / a_e - b_o / b_e) - (c_o / c_e - d_o / d_e)

    d_obs = calc_d(ofp, efp, oup, eup, ofn, efn, oun, eun)
    se_null = math.sqrt(sum(1.0 / x for x in (efp, eup, efn, eun))) if min(efp, eup, efn, eun) > 0 else float("nan")
    p_pois = normal_p2_from_z(d_obs / se_null) if (not math.isnan(d_obs) and se_null > 0) else 1.0

    null_vals = []
    for m in swaps:
        sfp_o, sfp_e, _ = eval_set_oe(cohort_pos, feats, usable, favorable_soil_key, mapping=m)
        sup_o, sup_e, _ = eval_set_oe(cohort_pos, feats, usable, unfavorable_soil_key, mapping=m)
        sfn_o, sfn_e, _ = eval_set_oe(cohort_neg, feats, usable, favorable_soil_key, mapping=m)
        sun_o, sun_e, _ = eval_set_oe(cohort_neg, feats, usable, unfavorable_soil_key, mapping=m)
        dv = calc_d(sfp_o, sfp_e, sup_o, sup_e, sfn_o, sfn_e, sun_o, sun_e)
        null_vals.append(dv if not math.isnan(dv) else 0.0)
    swap_mean = sum(null_vals) / len(null_vals) if (null_vals and not math.isnan(d_obs)) else float("nan")
    swap_p = (
        (1 + sum(1 for x in null_vals if x >= d_obs)) / (1 + len(null_vals))
        if (null_vals and not math.isnan(d_obs))
        else float("nan")
    )

    bysrc = {}
    src_eligible = 0
    src_same_dir = 0
    for s in SOURCES:
        sfp_o, sfp_e, _ = eval_set_oe(cohort_pos, feats, usable, favorable_soil_key, source=s)
        sup_o, sup_e, _ = eval_set_oe(cohort_pos, feats, usable, unfavorable_soil_key, source=s)
        sfn_o, sfn_e, _ = eval_set_oe(cohort_neg, feats, usable, favorable_soil_key, source=s)
        sun_o, sun_e, _ = eval_set_oe(cohort_neg, feats, usable, unfavorable_soil_key, source=s)
        sd = calc_d(sfp_o, sfp_e, sup_o, sup_e, sfn_o, sfn_e, sun_o, sun_e)
        tot_o = sfp_o + sup_o + sfn_o + sun_o
        bysrc[s] = {
            "d": round(sd, 2) if not math.isnan(sd) else None,
            "o": tot_o,
            "min_e": round(min(sfp_e, sup_e, sfn_e, sun_e), 2),
        }
        if min(sfp_e, sup_e, sfn_e, sun_e) >= 5.0:
            src_eligible += 1
            if not math.isnan(sd) and sd > 0.0:
                src_same_dir += 1

    n_soil_events = ofp + oup + ofn + oun
    min_cell_e = min(efp, eup, efn, eun)
    e_fav = efp + efn
    e_unfav = eup + eun
    meets_gate = (n_soil_events >= 50) and (min_cell_e >= 10.0) and (e_fav >= 20.0) and (e_unfav >= 20.0)
    gate_reason = ""
    if not meets_gate:
        reasons = []
        if n_soil_events < 50:
            reasons.append(f"四土年事件N={n_soil_events}<50")
        if min_cell_e < 10.0:
            reasons.append(f"最小分格E={min_cell_e:.2f}<10")
        if e_fav < 20.0 or e_unfav < 20.0:
            reasons.append(f"单臂合并E=({e_fav:.1f},{e_unfav:.1f})<20")
        gate_reason = "；".join(reasons)

    py = cohort_pos["person_years"] + cohort_neg["person_years"]
    n_trig = nfp + nup + nfn + nun
    return {
        "id": rule_id,
        "label": label,
        "kind": "c5_interaction",
        "person_years": py,
        "n_events_gate": n_soil_events,
        "n_trig_py": n_trig,
        "cover": n_trig / py if py > 0 else 0.0,
        "o": n_soil_events,
        "e": e_fav + e_unfav,
        "cells": {
            "fav_pos": {"o": ofp, "e": efp, "n": nfp, "oe": ofp / efp if efp > 0 else float("nan"), "ci": byar_ci(ofp, efp)},
            "unfav_pos": {"o": oup, "e": eup, "n": nup, "oe": oup / eup if eup > 0 else float("nan"), "ci": byar_ci(oup, eup)},
            "fav_neg": {"o": ofn, "e": efn, "n": nfn, "oe": ofn / efn if efn > 0 else float("nan"), "ci": byar_ci(ofn, efn)},
            "unfav_neg": {"o": oun, "e": eun, "n": nun, "oe": oun / eun if eun > 0 else float("nan"), "ci": byar_ci(oun, eun)},
        },
        "stat": d_obs,
        "p_pois": p_pois,
        "swap_mean": swap_mean,
        "swap_p": swap_p,
        "bysrc": bysrc,
        "src_eligible": src_eligible,
        "src_same_dir": src_same_dir,
        "src_pass": (src_eligible >= 2) and (src_same_dir >= 2),
        "meets_gate": meets_gate,
        "gate_reason": gate_reason,
    }


def evaluate_split(
    split_name: str,
    pids: Sequence[str],
    usable: Dict[str, dict],
    events_by_pid: Dict[str, Dict[str, Set[int]]],
    feats: Dict[str, dict],
) -> Dict[str, Any]:
    swaps = make_swaps(pids, usable, n_swap=N_SWAP, seed=SWAP_SEED)

    # 预建目标事件队列
    c_c1 = build_cohort(pids, usable, events_by_pid, {"wealth_gain", "startup"}, 18, 50)
    c_c2 = build_cohort(pids, usable, events_by_pid, {"promo", "transfer"}, 22, 50)
    c_c3 = build_cohort(pids, usable, events_by_pid, {"promo", "startup", "transfer"}, 22, 50)
    c_s1 = build_cohort(pids, usable, events_by_pid, {"illness", "surgery", "accident"}, 18, 50)
    c_s2 = build_cohort(pids, usable, events_by_pid, {"loss"}, 18, 50)
    c_c5_pos = build_cohort(pids, usable, events_by_pid, {"wealth_gain", "startup", "promo"}, 18, 50)
    c_c5_neg = build_cohort(pids, usable, events_by_pid, {"loss", "jobloss"}, 18, 50)
    c_c6 = build_cohort(pids, usable, events_by_pid, {"job_start", "promo", "exam_success"}, 18, 45)

    primary = [
        run_single_rule("C1", "身旺财弱×食伤生财/财得根 → 增收/创业", "C1_group", "C1", c_c1, feats, usable, swaps),
        run_single_rule("C2", "身旺官弱×财生官/官得根 → 升职/职务变动", "C2_group", "C2", c_c2, feats, usable, swaps),
        run_single_rule("C3", "原局同层损格×相神/通关救应 → 事业转折", "C3_group", "C3", c_c3, feats, usable, swaps),
        run_c4_contrast("C4a", "盖头/截脚折扣（S1灾病内部：顺柱vs逆柱）", "S1_pure", "S1_clash", c_s1, feats, usable, swaps),
        run_c4_contrast("C4b", "盖头/截脚折扣（S2身强比劫内部：顺柱vs逆柱）", "S2_pure", "S2_clash", c_s2, feats, usable, swaps),
        run_c5_interaction("C5a", "燥湿土二分（夏木火旺：湿土优燥土交互）", "C5a_wet", "C5a_dry", c_c5_pos, c_c5_neg, feats, usable, swaps),
        run_c5_interaction("C5b", "燥湿土二分（冬金水旺：燥土优湿土交互）", "C5b_dry", "C5b_wet", c_c5_pos, c_c5_neg, feats, usable, swaps),
        run_single_rule("C6a（探索性）", "丙午窄版主式（财官旺身弱+运干透印+岁纯比劫）", "C6_group", "C6a", c_c6, feats, usable, swaps),
        run_single_rule("C6b（探索性）", "丙午窄版子集（C6a+岁支六冲原局官支）", "C6_group", "C6b", c_c6, feats, usable, swaps),
    ]

    # 仅对满足盲判样本量门槛的条目做 BH FDR（家族大小 M <= 9）
    active_idx = [i for i, r in enumerate(primary) if r["meets_gate"]]
    m_active = len(active_idx)
    q_swap_active = bh_adjust([primary[i]["swap_p"] for i in active_idx])
    q_pois_active = bh_adjust([primary[i]["p_pois"] for i in active_idx])
    for r in primary:
        r["bh_family_m"] = m_active
        r["q_swap"] = None
        r["q_pois"] = None
    for idx, qs, qp in zip(active_idx, q_swap_active, q_pois_active):
        primary[idx]["q_swap"] = qs
        primary[idx]["q_pois"] = qp

    return {
        "split": split_name,
        "n_usable": len(pids),
        "bh_family_m": m_active,
        "primary": primary,
        "swaps": swaps,
    }


# =====================================================================
# 4. 非主 BH 纯描述/机制附表
# =====================================================================

def evaluate_descriptive_tables(
    pids_disc: Sequence[str],
    pids_full: Sequence[str],
    usable: Dict[str, dict],
    events_by_pid: Dict[str, Dict[str, Set[int]]],
    static_by_pid: Dict[str, dict],
    feats: Dict[str, dict],
) -> Dict[str, Any]:
    desc: Dict[str, Any] = {}

    def quick_single(pids: Sequence[str], cats: Set[str], lo: int, hi: int, group_key: str, set_key: str, pid_filter=None) -> dict:
        coh = build_cohort(pids, usable, events_by_pid, cats, lo, hi, pid_filter=pid_filter)
        n_grp_p = sum(1 for pid in coh["pids"] if feats[pid][group_key])
        n_grp_e = sum(coh["pid_events"][pid] for pid in coh["pids"] if feats[pid][group_key])
        o, e, n = eval_set_oe(coh, feats, usable, set_key)
        r = o / e if e > 0 else float("nan")
        bysrc = {}
        for s in SOURCES:
            so, se, _ = eval_set_oe(coh, feats, usable, set_key, source=s)
            bysrc[s] = {"o": so, "e": round(se, 2), "oe": round(so / se, 2) if se > 0 else None}
        return {
            "cohort_people": coh["n_people"],
            "n_group_people": n_grp_p,
            "n_group_events": n_grp_e,
            "n_py": n,
            "o": o,
            "e": e,
            "oe": r,
            "ci": byar_ci(o, e),
            "p_pois": pois_p2(o, e),
            "bysrc": bysrc,
        }

    # 附表 1: C3 病A / 病B / 病C 纯描述子表（建议①）
    desc["c3_sub"] = {}
    for sname, spids in (("discovery", pids_disc), ("full", pids_full)):
        desc["c3_sub"][sname] = {
            "病A_伤官见官无救": quick_single(spids, {"promo", "startup", "transfer"}, 22, 50, "C3_A_group", "C3_A"),
            "病B_官杀混杂无合去": quick_single(spids, {"promo", "startup", "transfer"}, 22, 50, "C3_B_group", "C3_B"),
            "病C_比劫夺财无救": quick_single(spids, {"promo", "startup", "transfer"}, 22, 50, "C3_C_group", "C3_C"),
        }

    # 附表 2: C4a / C4b 五档单柱耦合细拆 + C4-ref 昨夜升职线索 R2/R4 盖头截脚机制对照
    modes = ("PURE_SYNC", "GAN_SHENG_ZHI", "ZHI_SHENG_GAN", "GAITOU", "JIEJIAO")
    desc["c4_5modes"] = {}
    for sname, spids in (("discovery", pids_disc), ("full", pids_full)):
        coh_s1 = build_cohort(spids, usable, events_by_pid, {"illness", "surgery", "accident"}, 18, 50)
        coh_s2 = build_cohort(spids, usable, events_by_pid, {"loss"}, 18, 50)
        coh_pr = build_cohort(spids, usable, events_by_pid, {"promo"}, 22, 50)
        block = {}
        for prefix, coh in (("S1", coh_s1), ("S2", coh_s2), ("R2", coh_pr), ("R4", coh_pr)):
            mrows = {}
            for m in modes:
                o, e, n = eval_set_oe(coh, feats, usable, f"{prefix}_{m}")
                mrows[m] = {"o": o, "e": round(e, 2), "n": n, "oe": round(o / e, 2) if e > 0 else None}
            op, ep, np_ = eval_set_oe(coh, feats, usable, f"{prefix}_pure")
            oc, ec, nc = eval_set_oe(coh, feats, usable, f"{prefix}_clash")
            oep = op / ep if ep > 0 else float("nan")
            oec = oc / ec if ec > 0 else float("nan")
            p0 = ep / (ep + ec) if (ep + ec) > 0 else 0.5
            block[prefix] = {
                "modes": mrows,
                "pure": {"o": op, "e": round(ep, 2), "n": np_, "oe": round(oep, 2) if not math.isnan(oep) else None, "ci": byar_ci(op, ep)},
                "clash": {"o": oc, "e": round(ec, 2), "n": nc, "oe": round(oec, 2) if not math.isnan(oec) else None, "ci": byar_ci(oc, ec)},
                "delta": round(oep - oec, 3) if (not math.isnan(oep) and not math.isnan(oec)) else None,
                "p_binom2": binom_p2_exact(op, op + oc, p0),
            }
        desc["c4_5modes"][sname] = block

    # 附表 3: C6 job_start 18–35 纯描述拆表（建议②）+ promo / exam_success / gov 子层
    desc["c6_sub"] = {}
    is_gov = lambda pid: static_by_pid.get(pid, {}).get("career_type") == "gov"
    for sname, spids in (("discovery", pids_disc), ("full", pids_full)):
        rows = {}
        for rk in ("C6a", "C6b"):
            rows[f"{rk}_job_start_18_35"] = quick_single(spids, {"job_start"}, 18, 35, "C6_group", rk)
            rows[f"{rk}_promo_22_50"] = quick_single(spids, {"promo"}, 22, 50, "C6_group", rk)
            rows[f"{rk}_exam_success_16_35"] = quick_single(spids, {"exam_success"}, 16, 35, "C6_group", rk)
            rows[f"{rk}_gov_combined_18_45"] = quick_single(spids, {"job_start", "promo", "exam_success"}, 18, 45, "C6_group", rk, pid_filter=is_gov)
        desc["c6_sub"][sname] = rows

    # 附表 4: C1 / C2 子事件拆表（全样本 + 发现集）
    desc["c1_c2_sub"] = {}
    for sname, spids in (("discovery", pids_disc), ("full", pids_full)):
        desc["c1_c2_sub"][sname] = {
            "C1_wealth_gain_18_50": quick_single(spids, {"wealth_gain"}, 18, 50, "C1_group", "C1"),
            "C1_startup_18_50": quick_single(spids, {"startup"}, 18, 50, "C1_group", "C1"),
            "C2_promo_22_50": quick_single(spids, {"promo"}, 22, 50, "C2_group", "C2"),
            "C2_transfer_22_50": quick_single(spids, {"transfer"}, 22, 50, "C2_group", "C2"),
        }

    return desc


# =====================================================================
# 5. 判定逻辑与报告生成
# =====================================================================

def judge_rule(d_res: dict, h_res: dict) -> Tuple[str, bool, str]:
    """
    严格按 PREREG v1.1 第 5.6 节锁死规则判定：
    - 降级：discovery 未过样本门槛（N<50 或 E<15 / 臂不足）
    - 获 holdout 确认资格：discovery 过门槛 ∧ q_swap<=0.05 ∧ swap_p<=0.05 ∧ src_pass
    - 过线（Tier B 内部候选）：获资格 ∧ holdout 同向 ∧ holdout swap_p<=0.05
    - 线索（待外部复核）：(获资格但 holdout 未确认) 或 (discovery 方向对 ∧ 未校正 swap_p<=0.05 ∧ src_pass)
    - 未过：其余进入主检验者
    """
    if not d_res["meets_gate"]:
        return ("降级", False, f"发现集样本不足（{d_res['gate_reason']}），不入主BH")

    kind = d_res["kind"]
    d_pos = (d_res["stat"] > 1.0) if kind == "single" else (d_res["stat"] > 0.0)
    h_pos = (h_res["stat"] > 1.0) if kind == "single" else (h_res["stat"] > 0.0)
    if math.isnan(d_res["stat"]):
        d_pos = False
    if math.isnan(h_res["stat"]):
        h_pos = False

    disc_pass = (
        d_pos
        and (d_res["q_swap"] is not None and d_res["q_swap"] <= 0.05)
        and (d_res["swap_p"] <= 0.05)
        and bool(d_res["src_pass"])
    )
    if disc_pass:
        if h_pos and h_res["swap_p"] <= 0.05:
            return ("过线（Tier B 内部候选）", True, "发现集过BH+换盘+跨库，留出集同向确认；仍属既有库Tier B，待独立外部盲测")
        return ("线索（待外部复核）", True, "发现集过线获holdout资格，但留出集未确认")

    if d_pos and (d_res["swap_p"] <= 0.05) and bool(d_res["src_pass"]):
        return ("线索（待外部复核）", False, "发现集未校正换盘p≤0.05且≥2/3来源同向，但未过BH q≤0.05（无holdout确认资格）")

    return ("未过", False, "发现集未达过线或线索条件")


def fmt_num(x: Optional[float], digits: int = 2) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "—"
    return f"{x:.{digits}f}"


def fmt_p(x: Optional[float]) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "—"
    return f"{x:.3f}"


def fmt_stat_ci(r: dict) -> str:
    if r["kind"] == "single":
        lo, hi = r["ci"]
        return f"{fmt_num(r['stat'])} [{fmt_num(lo)}, {fmt_num(hi)}]"
    if r["kind"] == "c4_contrast":
        return f"Δ={fmt_num(r['stat'])} (顺{fmt_num(r['oe_pure'])} vs 逆{fmt_num(r['oe_clash'])})"
    return f"D={fmt_num(r['stat'])}"


def fmt_src(r: dict) -> str:
    parts = []
    for s in SOURCES:
        d = r["bysrc"][s]
        if r["kind"] == "single":
            parts.append(f"{SOURCE_CN[s]}:{fmt_num(d['oe'])}({d['o']})")
        elif r["kind"] == "c4_contrast":
            parts.append(f"{SOURCE_CN[s]}:{fmt_num(d['delta'])}({d['o']})")
        else:
            parts.append(f"{SOURCE_CN[s]}:{fmt_num(d['d'])}({d['o']})")
    tag = "是" if r["src_pass"] else f"否({r['src_same_dir']}/{r['src_eligible']})"
    return " / ".join(parts) + f" · 同向:{tag}"


def fmt_usual_seen(r: dict) -> str:
    if r["kind"] == "single":
        return f"{r['usual']:.1%} / {r['seen']:.1%}"
    if r["kind"] == "c4_contrast":
        return f"逆{fmt_num(r['oe_clash'])} / 顺{fmt_num(r['oe_pure'])}"
    c = r["cells"]
    return f"喜正{fmt_num(c['fav_pos']['oe'])} 忌正{fmt_num(c['unfav_pos']['oe'])} / 喜负{fmt_num(c['fav_neg']['oe'])} 忌负{fmt_num(c['unfav_neg']['oe'])}"


def write_report(
    verified_files: List[str],
    res_disc: dict,
    res_hold: dict,
    res_full: dict,
    desc: dict,
    judgments: List[Tuple[str, bool, str]],
) -> None:
    lines: List[str] = []
    lines.append("# 精琢深度挖掘 v1 · C1–C6 预注册二次探索检验结果报告")
    lines.append("")
    lines.append("> **合规与诚实边界声明**：")
    lines.append("> 1. 运行前已通过 `locked_inputs.sha256` 全部 10/10 项校验（零篡改、零临时调参、零重跑挑结果）；")
    lines.append("> 2. 本次检验在既有 2,075 例库上执行，严格按 `jz_clean_v1/split_70_30.json`（seed=20261225）切分为 **Discovery（发现集）** 与 **Holdout（留出集）**，各自独立计算基线与 500 次换盘零分布；**即使有条目通过内部 holdout，因 2,075 库既往整体被看过，亦仅定性为 Tier B 候选，不算真正未见外部盲测**；")
    lines.append("> 3. 严禁改动正式引擎 `aiXIANGFA/`、严禁触碰 2018–2024 算命师大赛题库、零调用付费 API；**绝不因八字检验结果否定或削弱紫微斗数**；")
    lines.append("> 4. **C6a / C6b（探索性）** 即使过线亦**绝不得解读为宽版 R5 复现**；昨夜升职线索 `R2 (1.16) / R4 (1.14)` 本次不入主 BH，保持「待独立外部新数据复核」。")
    lines.append("")

    # 大白话结论总结
    verdicts = [j[0] for j in judgments]
    n_pass = sum(1 for v in verdicts if v.startswith("过线"))
    n_clue = sum(1 for v in verdicts if v.startswith("线索"))
    n_fail = sum(1 for v in verdicts if v == "未过")
    n_drop = sum(1 for v in verdicts if v == "降级")

    lines.append("## 一、大白话总结（先说真话，不放水、不夸大）")
    lines.append("")
    lines.append(
        f"- **总账**：9 条预注册规则在 **Discovery 发现集**（可用命盘 {res_disc['n_usable']:,} 例）中，有 **{res_disc['bh_family_m']} 条** 达到样本量硬门槛进入主 BH 检验，**{n_drop} 条** 因事件数 `< 50` 或期望 `E < 15` 自动降级为仅作描述统计。"
    )
    lines.append(
        f"- **最终判定分布**：**过线（Tier B 内部候选）`{n_pass}` 条** · **线索（待外部复核）`{n_clue}` 条** · **未过 `{n_fail}` 条** · **降级 `{n_drop}` 条**。"
    )
    if n_pass == 0:
        lines.append(
            "- **核心实话**：**本次 9 条经典组合与窄版规则中，没有任何一条在 Discovery 发现集通过 BH 多重校正并获 Holdout 确认过线（0 过线）。** 这意味着在 2,075 例现代命例库里，把传统经典断语（身旺财/官弱取救、天干同层通关、盖头截脚折扣、燥湿土二分、丙午窄版纯比劫禄刃）写成零自由度硬公式后，并没有出现能稳稳跑赢同龄同年代基线和 500 次换盘的强信号。"
        )
    else:
        passed_names = [res_disc["primary"][i]["id"] for i, j in enumerate(judgments) if j[0].startswith("过线")]
        lines.append(
            f"- **过线条目（仅 Tier B 内部候选，待独立外部盲测）**：{', '.join(passed_names)}。"
        )
    if n_clue > 0:
        clue_names = [
            f"{res_disc['primary'][i]['id']}（Disc {fmt_stat_ci(res_disc['primary'][i])}, 换盘p={fmt_p(res_disc['primary'][i]['swap_p'])}, q={fmt_p(res_disc['primary'][i]['q_swap'])}；Hold {fmt_stat_ci(res_hold['primary'][i])}, 换盘p={fmt_p(res_hold['primary'][i]['swap_p'])}）"
            for i, j in enumerate(judgments)
            if j[0].startswith("线索")
        ]
        lines.append("- **弱线索（未过 BH 或留出集未确认，绝不进引擎，仅记入外部观察清单）**：" + "；".join(clue_names) + "。")
    if n_drop > 0:
        drop_names = [
            f"{res_disc['primary'][i]['id']}（{res_disc['primary'][i]['gate_reason']}）"
            for i, j in enumerate(judgments)
            if j[0] == "降级"
        ]
        lines.append("- **因样本过窄自动降级（仅描述统计，不入 BH）**：" + "；".join(drop_names) + "。")
    lines.append(
        "- **执行建议**：继续保持 `aiXIANGFA/` 正式引擎零改动；现阶段仍不建议花钱在既有 2,075 库上补标细分事件，优先把精力与预算留给收集全新、未看过的独立外部封存样本，用来一次性复核既有上线规则与待核线索（如 R2/R4）。"
    )
    lines.append("")
    lines.append("---")
    lines.append("")

    # 二、主检验核心结果表：Discovery（主判定）
    lines.append(f"## 二、主检验结果总表（Discovery 发现集主判定 · 主 BH 家族 M = {res_disc['bh_family_m']}）")
    lines.append("")
    lines.append(f"> 样本切分（`split_70_30.json`, seed=20261225）：可用命盘 **Discovery = {res_disc['n_usable']:,}** 例 / **Holdout = {res_hold['n_usable']:,}** 例 / **Full 全样本 = {res_full['n_usable']:,}** 例。")
    lines.append("> **硬判定闸门**：仅 Discovery 集通过样本门槛且 `BH q_swap ≤ 0.05` 且 `换盘 p ≤ 0.05` 且 `≥ 2/3 达标来源同向` 者，方获 Holdout 确认资格；未获资格者 Holdout 数值仅供透明核查。")
    lines.append("")
    lines.append("### 2.1 Discovery 发现集（主 BH 家族）明细")
    lines.append("")
    lines.append("| ID（含 C6a/C6b 探索性） | 适用事件N | 触发命中O / 期望E | 门槛状态 | 占年份% | 平常 / 触发 | 效应 [95%CI] | 双侧泊松p | BH q(换盘) | 换盘均值 / p | 三来源（693 / 铁口箓 / PDF） | 最终判定 |")
    lines.append("|---|---:|---:|---|---:|---|---|---|---|---|---|---|")
    for d, h, (verdict, _, _) in zip(res_disc["primary"], res_hold["primary"], judgments):
        gate_str = "入BH" if d["meets_gate"] else f"降级({d['gate_reason']})"
        lines.append(
            f"| **{d['id']}** | {d['n_events_gate']} | {d['o']} / {d['e']:.2f} | {gate_str} | {d['cover']:.1%} | "
            f"{fmt_usual_seen(d)} | {fmt_stat_ci(d)} | {fmt_p(d['p_pois'])} | {fmt_p(d['q_swap'])} | "
            f"{fmt_num(d['swap_mean'])} / {fmt_p(d['swap_p'])} | {fmt_src(d)} | **{verdict}** |"
        )
    lines.append("")

    lines.append("### 2.2 发现集 vs 留出集（Holdout）vs 全样本参考（Full）并排对照")
    lines.append("")
    lines.append("| ID（含 C6a/C6b 探索性） | Discovery（主判定） | 获Holdout资格 | Holdout（留出集确认） | Full 全样本参考（仅参考） | 最终判定与说明 |")
    lines.append("|---|---|---|---|---|---|")
    for d, h, f, (verdict, elig, reason) in zip(res_disc["primary"], res_hold["primary"], res_full["primary"], judgments):
        d_txt = f"{fmt_stat_ci(d)} (O={d['o']}/E={d['e']:.1f}, 换盘p={fmt_p(d['swap_p'])}, q={fmt_p(d['q_swap'])})"
        h_txt = f"{fmt_stat_ci(h)} (O={h['o']}/E={h['e']:.1f}, 换盘p={fmt_p(h['swap_p'])})"
        f_gate = "" if f["meets_gate"] else "[全样本亦<门槛]"
        f_txt = f"{fmt_stat_ci(f)} (N={f['n_events_gate']}, O={f['o']}/E={f['e']:.1f}, 换盘p={fmt_p(f['swap_p'])}, q={fmt_p(f['q_swap'])}, {fmt_src(f)}) {f_gate}"
        lines.append(f"| **{d['id']}** | {d_txt} | {'是' if elig else '否'} | {h_txt} | {f_txt} | **{verdict}**：{reason} |")
    lines.append("")

    lines.append("### 2.3 Full 全样本参考明细表（透明留档，非主判定；参考 BH 家族 M = " + str(res_full["bh_family_m"]) + "）")
    lines.append("")
    lines.append("| ID（含 C6a/C6b 探索性） | 适用事件N | 触发命中O / 期望E | 门槛 | 占年份% | 平常 / 触发 | 效应 [95%CI] | 双侧泊松p | 参考BH q | 换盘均值 / p | 三来源（693 / 铁口箓 / PDF） |")
    lines.append("|---|---:|---:|---|---:|---|---|---|---|---|---|")
    for f in res_full["primary"]:
        gate_str = "达标" if f["meets_gate"] else f"降级({f['gate_reason']})"
        lines.append(
            f"| **{f['id']}** | {f['n_events_gate']} | {f['o']} / {f['e']:.2f} | {gate_str} | {f['cover']:.1%} | "
            f"{fmt_usual_seen(f)} | {fmt_stat_ci(f)} | {fmt_p(f['p_pois'])} | {fmt_p(f['q_swap'])} | "
            f"{fmt_num(f['swap_mean'])} / {fmt_p(f['swap_p'])} | {fmt_src(f)} |"
        )
    lines.append("")
    lines.append("---")
    lines.append("")

    # 三、非主 BH 纯描述与机制附表
    lines.append("## 三、非主 BH 纯描述与机制附表（不计入 BH 家族，不作过线依据）")
    lines.append("")

    # 3.1 C3 病A/B/C
    lines.append("### 3.1 C3 按原局病A / 病B / 病C 拆分（建议①，目标：`promo ∪ startup ∪ transfer`, 22–50 岁）")
    lines.append("")
    lines.append("| 切分 | 子类 | 适用人数 | 适用事件N | 触发命中O / 期望E | O/E [95%CI] | 双侧泊松p | 分来源 O/E(O) |")
    lines.append("|---|---|---:|---:|---:|---|---:|---|")
    for sname in ("discovery", "full"):
        for k, v in desc["c3_sub"][sname].items():
            s_txt = " / ".join(f"{SOURCE_CN[s]}:{fmt_num(v['bysrc'][s]['oe'])}({v['bysrc'][s]['o']})" for s in SOURCES)
            lines.append(
                f"| {sname} | {k} | {v['n_group_people']} | {v['n_group_events']} | {v['o']} / {v['e']:.2f} | "
                f"{fmt_num(v['oe'])} [{fmt_num(v['ci'][0])}, {fmt_num(v['ci'][1])}] | {fmt_p(v['p_pois'])} | {s_txt} |"
            )
    lines.append("")

    # 3.2 C4 五档细拆与 R2/R4 升职机制对照
    lines.append("### 3.2 C4 五档单柱耦合细拆 & 昨夜升职线索 R2 / R4 盖头截脚机制对照（C4-ref）")
    lines.append("")
    lines.append("> 说明：`R2 官星年 (1.16)` 与 `R4 官印相见 (1.14)` 已锁定为「待独立外部新数据复核，不在同库二次主检验」；下表仅观察其内部顺柱（纯气/相生）与逆柱（盖头/截脚）的机制分层，绝不重宣 R2/R4 主效应。")
    lines.append("")
    lines.append("| 切分 | 父信号 | 顺柱 O/E (O/E期望) | 逆柱 O/E (O/E期望) | Δ=顺-逆 (双侧二项p) | PURE_SYNC | GAN_SHENG_ZHI | ZHI_SHENG_GAN | GAITOU(盖头) | JIEJIAO(截脚) |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|")
    for sname in ("discovery", "full"):
        for prefix, pname in (("S1", "S1 灾病(18-50)"), ("S2", "S2 身强比劫破财(18-50)"), ("R2", "R2-ref 官星年升职(22-50)"), ("R4", "R4-ref 官印相见升职(22-50)")):
            b = desc["c4_5modes"][sname][prefix]
            m = b["modes"]
            p_, c_ = b["pure"], b["clash"]
            lines.append(
                f"| {sname} | {pname} | {fmt_num(p_['oe'])} ({p_['o']}/{p_['e']}) | {fmt_num(c_['oe'])} ({c_['o']}/{c_['e']}) | "
                f"{fmt_num(b['delta'], 3)} (p={fmt_p(b['p_binom2'])}) | "
                f"{fmt_num(m['PURE_SYNC']['oe'])}({m['PURE_SYNC']['o']}) | "
                f"{fmt_num(m['GAN_SHENG_ZHI']['oe'])}({m['GAN_SHENG_ZHI']['o']}) | "
                f"{fmt_num(m['ZHI_SHENG_GAN']['oe'])}({m['ZHI_SHENG_GAN']['o']}) | "
                f"{fmt_num(m['GAITOU']['oe'])}({m['GAITOU']['o']}) | "
                f"{fmt_num(m['JIEJIAO']['oe'])}({m['JIEJIAO']['o']}) |"
            )
    lines.append("")

    # 3.3 C5 四格明细
    lines.append("### 3.3 C5a / C5b 燥湿土二分四格完整矩阵（Discovery & Full）")
    lines.append("")
    lines.append("| 切分 | 组别 | 喜土×POS (O/E期望) | 忌土×POS (O/E期望) | 喜土×NEG (O/E期望) | 忌土×NEG (O/E期望) | 交互差 D | 换盘 p |")
    lines.append("|---|---|---|---|---|---|---:|---:|")
    for sname, res in (("discovery", res_disc), ("full", res_full)):
        for r in res["primary"]:
            if r["kind"] != "c5_interaction":
                continue
            c = r["cells"]
            fp, up, fn, un = c["fav_pos"], c["unfav_pos"], c["fav_neg"], c["unfav_neg"]
            lines.append(
                f"| {sname} | {r['id']} | {fmt_num(fp['oe'])} ({fp['o']}/{fp['e']:.1f}) | "
                f"{fmt_num(up['oe'])} ({up['o']}/{up['e']:.1f}) | "
                f"{fmt_num(fn['oe'])} ({fn['o']}/{fn['e']:.1f}) | "
                f"{fmt_num(un['oe'])} ({un['o']}/{un['e']:.1f}) | {fmt_num(r['stat'])} | {fmt_p(r['swap_p'])} |"
            )
    lines.append("")

    # 3.4 C6 拆表（含 job_start 18–35 建议②）
    lines.append("### 3.4 C6a / C6b（探索性）子事件与 `job_start 18–35` 拆表（建议②；绝不解读为宽版 R5 复现）")
    lines.append("")
    lines.append("| 切分 | 拆分项 | 适用人数 | 适用事件N | 触发命中O / 期望E | O/E [95%CI] | 双侧泊松p | 分来源 O/E(O) |")
    lines.append("|---|---|---:|---:|---:|---|---:|---|")
    c6_names = {
        "C6a_job_start_18_35": "C6a（探索性）× job_start (18–35岁，对齐explore_jobentry)",
        "C6b_job_start_18_35": "C6b（探索性）× job_start (18–35岁，对齐explore_jobentry)",
        "C6a_promo_22_50": "C6a（探索性）× promo (22–50岁)",
        "C6b_promo_22_50": "C6b（探索性）× promo (22–50岁)",
        "C6a_exam_success_16_35": "C6a（探索性）× exam_success (16–35岁)",
        "C6b_exam_success_16_35": "C6b（探索性）× exam_success (16–35岁)",
        "C6a_gov_combined_18_45": "C6a（探索性）× career_type=='gov' 合集 (18–45岁)",
        "C6b_gov_combined_18_45": "C6b（探索性）× career_type=='gov' 合集 (18–45岁)",
    }
    for sname in ("discovery", "full"):
        for k, v in desc["c6_sub"][sname].items():
            s_txt = " / ".join(f"{SOURCE_CN[s]}:{fmt_num(v['bysrc'][s]['oe'])}({v['bysrc'][s]['o']})" for s in SOURCES)
            lines.append(
                f"| {sname} | {c6_names[k]} | {v['n_group_people']} | {v['n_group_events']} | {v['o']} / {v['e']:.2f} | "
                f"{fmt_num(v['oe'])} [{fmt_num(v['ci'][0])}, {fmt_num(v['ci'][1])}] | {fmt_p(v['p_pois'])} | {s_txt} |"
            )
    lines.append("")

    # 3.5 C1 / C2 子事件拆表
    lines.append("### 3.5 C1 / C2 子事件拆表（纯描述）")
    lines.append("")
    lines.append("| 切分 | 拆分项 | 适用人数 | 适用事件N | 触发命中O / 期望E | O/E [95%CI] | 双侧泊松p | 分来源 O/E(O) |")
    lines.append("|---|---|---:|---:|---:|---|---:|---|")
    for sname in ("discovery", "full"):
        for k, v in desc["c1_c2_sub"][sname].items():
            s_txt = " / ".join(f"{SOURCE_CN[s]}:{fmt_num(v['bysrc'][s]['oe'])}({v['bysrc'][s]['o']})" for s in SOURCES)
            lines.append(
                f"| {sname} | `{k}` | {v['n_group_people']} | {v['n_group_events']} | {v['o']} / {v['e']:.2f} | "
                f"{fmt_num(v['oe'])} [{fmt_num(v['ci'][0])}, {fmt_num(v['ci'][1])}] | {fmt_p(v['p_pois'])} | {s_txt} |"
            )
    lines.append("")
    lines.append("---")
    lines.append("")

    # 四、单例 2004-09-14 00:30 男命纯客观对照与说明
    case_pillars = ["甲申", "癸酉", "丙申", "戊子"]
    prof = fd.compute_natal_profile(case_pillars)
    lines.append("## 四、单例 `2004-09-14 00:30` 男命（2025–2027）纯客观对照与说明（绝不据此调参）")
    lines.append("")
    lines.append(
        f"- **排盘与原局指标**（与 `feature_defs.py` 锁定代码完全一致）：`甲申 癸酉 丙申 戊子`（日主 `丙` 火，`s56max_strength = {prof['strength']:.4f}`，财+官杀占比 `{prof['tg_ratio']['财'] + prof['tg_ratio']['官杀']:.1%}`，大运 2022–2031 `乙亥` 干透正印，原局官支 `子`）。"
    )
    lines.append("")
    lines.append("| 年份 | 干支 | 流年十神（干/支本气） | 单柱耦合 | C6a（探索性） | C6b（探索性，冲官支`子`） | V5.5-S1（vs 日支`申`） |")
    lines.append("|---|---|---|---|---|---|---|")
    for yr, gz in ((2025, "乙巳"), (2026, "丙午"), (2027, "丁未")):
        ef = fd.eval_year_features(prof, "乙亥", gz)
        lines.append(
            f"| {yr} | {gz} | {fd.ss10('丙', gz[0])} / {fd.ss10('丙', fd.ZHI_MAIN_GAN[gz[1]])} | `{ef['coupling']}` | "
            f"{'**True**' if ef['C6a'] else 'False'} | {'**True**' if ef['C6b'] else 'False'} | {'True（巳申刑）' if ef['S1'] else 'False'} |"
        )
    lines.append("")
    c6a_d = res_disc["primary"][7]
    c6b_d = res_disc["primary"][8]
    c6a_f = res_full["primary"][7]
    c6b_f = res_full["primary"][8]
    lines.append(
        f"- **客观说明**：虽然该单例在结构上仅于 `2026 丙午` 精确命中 `C6a / C6b`，但将其放回 2,075 例大样本按锁死口径检验时：`C6a` 发现集 `O={c6a_d['o']} / E={c6a_d['e']:.2f}`（全样本 `O={c6a_f['o']} / E={c6a_f['e']:.2f}`, O/E={fmt_num(c6a_f['stat'])}），`C6b` 发现集 `O={c6b_d['o']} / E={c6b_d['e']:.2f}`（全样本 `O={c6b_f['o']} / E={c6b_f['e']:.2f}`, O/E={fmt_num(c6b_f['stat'])}），"
        f"由于同时满足“财官旺身弱 + 运干透印 + 岁纯比劫禄刃（60年仅2年）”的人群×年份极其稀少，本库根本无法支撑高功效统计证实——**单案例严丝合缝不能推出大样本普遍有效，绝不反过来放宽参数去迁就个案。**"
    )
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 五、运行前锁定校验留痕（10/10 OK）")
    lines.append("")
    lines.append("```text")
    for rel in verified_files:
        lines.append(f"OK  {rel}")
    lines.append("```")
    lines.append("")

    OUT_MD.write_text("\n".join(lines), encoding="utf-8")


def sanitize_json(obj: Any) -> Any:
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return round(obj, 6)
    if isinstance(obj, dict):
        return {k: sanitize_json(v) for k, v in obj.items() if k != "swaps"}
    if isinstance(obj, (list, tuple)):
        return [sanitize_json(x) for x in obj]
    return obj


def main() -> None:
    verified_files = verify_lockfile()
    print(f"[LOCK CHECK] {len(verified_files)}/10 locked_inputs.sha256 OK")

    raw_list = json.loads(RAW_PATH.read_text(encoding="utf-8"))
    labels_list = json.loads(LABELS_PATH.read_text(encoding="utf-8"))
    split_obj = json.loads(SPLIT_PATH.read_text(encoding="utf-8"))

    usable: Dict[str, dict] = {}
    for r in raw_list:
        if (
            r.get("birth_year")
            and r.get("gender") in ("男", "女")
            and r.get("pillars")
            and len(r["pillars"]) == 4
            and all(x in fd.JIAZI for x in r["pillars"])
            and r.get("start_age") is not None
        ):
            usable[r["pid"]] = r

    events_by_pid: Dict[str, Dict[str, Set[int]]] = collections.defaultdict(lambda: collections.defaultdict(set))
    static_by_pid: Dict[str, dict] = {}
    for rec in labels_list:
        pid = rec["pid"]
        static_by_pid[pid] = rec.get("static") or {}
        for ev in rec.get("events", []):
            if ev.get("subject") == "self" and ev.get("year_precision") == "exact" and isinstance(ev.get("year"), int):
                if ev["year"] <= 2024:
                    events_by_pid[pid][ev["cat"]].add(ev["year"])

    disc_set = set(split_obj["discovery"])
    hold_set = set(split_obj["holdout"])
    pids_disc = sorted(pid for pid in usable if pid in disc_set)
    pids_hold = sorted(pid for pid in usable if pid in hold_set)
    pids_full = sorted(usable.keys())
    print(f"[SAMPLES] usable full={len(pids_full)}, discovery={len(pids_disc)}, holdout={len(pids_hold)}")

    feats = precompute_chart_features(usable)
    res_disc = evaluate_split("discovery", pids_disc, usable, events_by_pid, feats)
    res_hold = evaluate_split("holdout", pids_hold, usable, events_by_pid, feats)
    res_full = evaluate_split("full", pids_full, usable, events_by_pid, feats)

    judgments = [judge_rule(d, h) for d, h in zip(res_disc["primary"], res_hold["primary"])]
    desc = evaluate_descriptive_tables(pids_disc, pids_full, usable, events_by_pid, static_by_pid, feats)

    write_report(verified_files, res_disc, res_hold, res_full, desc, judgments)

    payload = {
        "locked_files_verified": verified_files,
        "split_meta": {
            "seed": split_obj["seed"],
            "n_usable_full": len(pids_full),
            "n_usable_discovery": len(pids_disc),
            "n_usable_holdout": len(pids_hold),
        },
        "discovery": res_disc,
        "holdout": res_hold,
        "full": res_full,
        "judgments": [
            {"id": res_disc["primary"][i]["id"], "verdict": j[0], "holdout_eligible": j[1], "reason": j[2]}
            for i, j in enumerate(judgments)
        ],
        "descriptive": desc,
    }
    OUT_JSON.write_text(json.dumps(sanitize_json(payload), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[DONE] Wrote {OUT_MD} ({OUT_MD.stat().st_size} bytes) and {OUT_JSON} ({OUT_JSON.stat().st_size} bytes)")
    for i, j in enumerate(judgments):
        d = res_disc["primary"][i]
        h = res_hold["primary"][i]
        f = res_full["primary"][i]
        print(
            f"  {d['id']}: verdict={j[0]} | DISC {fmt_stat_ci(d)} (N={d['n_events_gate']},O={d['o']},E={d['e']:.1f},p={fmt_p(d['swap_p'])},q={fmt_p(d['q_swap'])}) "
            f"| HOLD {fmt_stat_ci(h)} (O={h['o']},E={h['e']:.1f},p={fmt_p(h['swap_p'])}) "
            f"| FULL {fmt_stat_ci(f)} (O={f['o']},E={f['e']:.1f},p={fmt_p(f['swap_p'])})"
        )


if __name__ == "__main__":
    main()
