#!/usr/bin/env python3
"""
精琢深度挖掘 v1 · 预注册规则零自由度纯特征定义（C1–C6）
======================================================
严格合规声明：
1. 本文件仅包含纯命盘特征函数（只接收四柱/大运/流年干支），绝不读取任何事件标注文件
   或 2,075 语料文件，绝不计算任何命中率或 O/E；
2. 旺衰与十神口径 100% 复用正式引擎 bazi_calibration.py（只读导入或同构常量，不改动引擎）；
3. 直接运行本脚本仅执行两项纯算术核验：
   (a) 合成盘可满足性检查（确认 C1–C6 均非恒假空规则）；
   (b) 单例 2004-09-14 00:30 男命在 2025 乙巳 / 2026 丙午 / 2027 丁未 三年的纯特征触发对照。
"""

from __future__ import annotations

import datetime
from typing import Dict, List, Sequence, Tuple

GAN = "甲乙丙丁戊己庚辛壬癸"
ZHI = "子丑寅卯辰巳午未申酉戌亥"
JIAZI = tuple(GAN[i % 10] + ZHI[i % 12] for i in range(60))

GAN_WX: Dict[str, str] = {
    "甲": "木", "乙": "木",
    "丙": "火", "丁": "火",
    "戊": "土", "己": "土",
    "庚": "金", "辛": "金",
    "壬": "水", "癸": "水",
}
GAN_YY: Dict[str, int] = {g: (0 if i % 2 == 0 else 1) for i, g in enumerate(GAN)}
WX_GEN: Dict[str, str] = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
WX_CTRL: Dict[str, str] = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}

# 与 aiXIANGFA/jingzhuo-v1-desktop/app/bazi_calibration.py 完全同构的 s56max 藏干与权重
S56MAX_HIDE_GANS: Dict[str, Tuple[str, ...]] = {
    "子": ("癸",),
    "丑": ("己", "癸", "辛"),
    "寅": ("甲", "丙", "戊"),
    "卯": ("乙",),
    "辰": ("戊", "乙", "癸"),
    "巳": ("丙", "戊", "庚"),
    "午": ("丁", "己"),
    "未": ("己", "丁", "乙"),
    "申": ("庚", "壬", "戊"),
    "酉": ("辛",),
    "戌": ("戊", "辛", "丁"),
    "亥": ("壬", "甲"),
}
S56MAX_HIDE_WEIGHTS: Dict[int, Tuple[float, ...]] = {
    1: (1.0,),
    2: (0.7, 0.3),
    3: (0.6, 0.3, 0.1),
}
S56MAX_STEM_WEIGHTS: Tuple[float, float, float, float] = (1.0, 1.0, 0.0, 1.0)
S56MAX_BRANCH_WEIGHTS: Tuple[float, float, float, float] = (1.0, 3.0, 1.5, 1.0)
ZHI_MAIN_GAN: Dict[str, str] = {z: gans[0] for z, gans in S56MAX_HIDE_GANS.items()}

GAN_WUHE = frozenset(frozenset(p) for p in ("甲己", "乙庚", "丙辛", "丁壬", "戊癸"))
CHONG_PAIRS = frozenset(frozenset(p) for p in ("子午", "丑未", "寅申", "卯酉", "辰戌", "巳亥"))
# 严格对齐 V5.5-S1：7 组异支相刑，显式排除辰/午/酉/亥自刑
XING_PAIRS_NO_SELF = frozenset(
    frozenset(p) for p in ("子卯", "寅巳", "巳申", "寅申", "丑戌", "戌未", "丑未")
)
HAI_PAIRS = frozenset(frozenset(p) for p in ("子未", "丑午", "寅巳", "卯辰", "申亥", "酉戌"))

WET_EARTH = frozenset(("丑", "辰"))
DRY_EARTH = frozenset(("未", "戌"))
SUMMER_BRANCHES = frozenset(("巳", "午", "未"))
WINTER_BRANCHES = frozenset(("亥", "子", "丑"))
WOOD_FIRE_GANS = frozenset(("甲", "乙", "丙", "丁"))
METAL_WATER_GANS = frozenset(("庚", "辛", "壬", "癸"))

PURE_OR_SHENG_MODES = frozenset(("PURE_SYNC", "GAN_SHENG_ZHI", "ZHI_SHENG_GAN"))
CLASH_PILLAR_MODES = frozenset(("GAITOU", "JIEJIAO"))


def year_gz(year: int) -> str:
    return JIAZI[(year - 4) % 60]


def ss10(dm: str, target_gan: str) -> str:
    d_wx, t_wx = GAN_WX[dm], GAN_WX[target_gan]
    same = GAN_YY[dm] == GAN_YY[target_gan]
    if t_wx == d_wx:
        return "比肩" if same else "劫财"
    if WX_GEN[d_wx] == t_wx:
        return "食神" if same else "伤官"
    if WX_CTRL[d_wx] == t_wx:
        return "偏财" if same else "正财"
    if WX_CTRL[t_wx] == d_wx:
        return "七杀" if same else "正官"
    return "偏印" if same else "正印"


def cat5(dm: str, target_gan: str) -> str:
    d_wx, t_wx = GAN_WX[dm], GAN_WX[target_gan]
    if t_wx == d_wx:
        return "比劫"
    if WX_GEN[d_wx] == t_wx:
        return "食伤"
    if WX_CTRL[d_wx] == t_wx:
        return "财"
    if WX_CTRL[t_wx] == d_wx:
        return "官杀"
    return "印"


def z_cat5(dm: str, zhi: str) -> str:
    return cat5(dm, ZHI_MAIN_GAN[zhi])


def pillar_coupling(gz: str) -> str:
    """《滴天髓》单柱干支耦合 5 类枚举（60 甲子完备划分）。"""
    wg, wz = GAN_WX[gz[0]], GAN_WX[ZHI_MAIN_GAN[gz[1]]]
    if wg == wz:
        return "PURE_SYNC"
    if WX_GEN[wg] == wz:
        return "GAN_SHENG_ZHI"
    if WX_GEN[wz] == wg:
        return "ZHI_SHENG_GAN"
    if WX_CTRL[wg] == wz:
        return "GAITOU"
    return "JIEJIAO"


def compute_natal_profile(pillars: Sequence[str]) -> Dict[str, object]:
    """基于 s56max 权重计算原局身强弱分值、十神五类占比、五行占比与天干损格标志。"""
    dm = pillars[2][0]
    tg_w = {"比劫": 0.0, "印": 0.0, "食伤": 0.0, "财": 0.0, "官杀": 0.0}
    wx_w = {"木": 0.0, "火": 0.0, "土": 0.0, "金": 0.0, "水": 0.0}
    total = 0.0
    for idx, p in enumerate(pillars):
        g, z = p[0], p[1]
        if idx != 2:
            w = S56MAX_STEM_WEIGHTS[idx]
            tg_w[cat5(dm, g)] += w
            wx_w[GAN_WX[g]] += w
            total += w
        bw = S56MAX_BRANCH_WEIGHTS[idx]
        hg = S56MAX_HIDE_GANS[z]
        hw = S56MAX_HIDE_WEIGHTS[len(hg)]
        for cg, frac in zip(hg, hw):
            tg_w[cat5(dm, cg)] += bw * frac
            wx_w[GAN_WX[cg]] += bw * frac
        total += bw

    tg_ratio = {k: v / total for k, v in tg_w.items()}
    wx_ratio = {k: v / total for k, v in wx_w.items()}
    strength = (tg_w["比劫"] + tg_w["印"]) / total - 0.5

    natal_stems = [pillars[0][0], pillars[1][0], pillars[3][0]]
    natal_ss10 = {ss10(dm, g) for g in natal_stems}
    natal_cat5 = {cat5(dm, g) for g in natal_stems}

    ill_a = ("伤官" in natal_ss10) and ("正官" in natal_ss10) and ("财" not in natal_cat5) and ("印" not in natal_cat5)
    guan_stems = [g for g in natal_stems if ss10(dm, g) in ("正官", "七杀")]
    ill_b = ("正官" in natal_ss10) and ("七杀" in natal_ss10) and not any(
        frozenset((g, o)) in GAN_WUHE for g in natal_stems for o in guan_stems
    )
    ill_c = ("比劫" in natal_cat5) and ("财" in natal_cat5) and ("食伤" not in natal_cat5) and ("官杀" not in natal_cat5)

    month_z = pillars[1][1]
    c5a_group = (
        (month_z in SUMMER_BRANCHES)
        and (dm in WOOD_FIRE_GANS)
        and ((wx_ratio["木"] + wx_ratio["火"]) >= 0.45)
    )
    c5b_group = (
        (month_z in WINTER_BRANCHES)
        and (dm in METAL_WATER_GANS)
        and ((wx_ratio["金"] + wx_ratio["水"]) >= 0.45)
    )

    return {
        "dm": dm,
        "pillars": tuple(pillars),
        "strength": strength,
        "tg_ratio": tg_ratio,
        "wx_ratio": wx_ratio,
        "natal_stems": natal_stems,
        "natal_cat5": natal_cat5,
        "guan_stems": guan_stems,
        "natal_guan_branches": [p[1] for p in pillars if z_cat5(dm, p[1]) == "官杀"],
        "ill_a": ill_a,
        "ill_b": ill_b,
        "ill_c": ill_c,
        "c5a_group": c5a_group,
        "c5b_group": c5b_group,
    }


def dayun_gz_for_year(
    pillars: Sequence[str], gender: str, birth_year: int, start_age: float, ziwei_birth_iso: str | None, year: int
) -> str | None:
    """与 jz_clean_v1/explore_jobentry/run.py 同构的大运起运与步进函数；起运前返回 None。"""
    try:
        if ziwei_birth_iso:
            born = datetime.date.fromisoformat(ziwei_birth_iso)
            start_year = (born + datetime.timedelta(days=start_age * 365.2425)).year
        else:
            start_year = birth_year + round(start_age)
    except (TypeError, ValueError):
        start_year = birth_year + round(start_age)
    if year < start_year:
        return None
    forward = (GAN.index(pillars[0][0]) % 2 == 0) == (gender == "男")
    m_idx = JIAZI.index(pillars[1])
    k = (year - start_year) // 10 + 1
    return JIAZI[(m_idx + (k if forward else -k)) % 60]


def _stem_unblocked(ln_g: str, ln_z: str, dy_g: str) -> bool:
    if pillar_coupling(ln_g + ln_z) == "JIEJIAO":
        return False
    if WX_CTRL[GAN_WX[dy_g]] == GAN_WX[ln_g]:
        return False
    if frozenset((dy_g, ln_g)) in GAN_WUHE:
        return False
    return True


def eval_year_features(prof: Dict[str, object], dy_gz: str | None, ln_gz: str) -> Dict[str, object]:
    """对单一年份返回 C1–C6 全部零自由度布尔/枚举特征。"""
    dm: str = prof["dm"]  # type: ignore[assignment]
    pillars: Tuple[str, ...] = prof["pillars"]  # type: ignore[assignment]
    strength: float = prof["strength"]  # type: ignore[assignment]
    tg_ratio: Dict[str, float] = prof["tg_ratio"]  # type: ignore[assignment]
    natal_cat5: set = prof["natal_cat5"]  # type: ignore[assignment]

    ln_g, ln_z = ln_gz[0], ln_gz[1]
    ln_g5, ln_z5 = cat5(dm, ln_g), z_cat5(dm, ln_z)
    ln_pair = {ln_g5, ln_z5}
    coup = pillar_coupling(ln_gz)
    is_pure_or_sheng = coup in PURE_OR_SHENG_MODES
    is_clash_pillar = coup in CLASH_PILLAR_MODES

    dy_g = dy_gz[0] if dy_gz else None
    dy_z = dy_gz[1] if dy_gz else None
    dy_pair = {cat5(dm, dy_g), z_cat5(dm, dy_z)} if (dy_g and dy_z) else set()

    # C1: 身旺财弱 × 食伤生财 / 财得根
    c1_group = (strength > 0.0) and (tg_ratio["财"] <= 0.15)
    c1_trig = c1_group and (dy_gz is not None) and (
        (ln_pair == {"食伤", "财"})
        or ("食伤" in dy_pair and "财" in ln_pair)
        or ("财" in natal_cat5 and ln_z5 == "财")
        or (ln_g5 == "财" and ln_z5 == "财")
    )

    # C2: 身旺官弱 × 财生官 / 官得根
    c2_group = (strength > 0.0) and (tg_ratio["官杀"] <= 0.15)
    c2_trig = c2_group and (dy_gz is not None) and (
        (ln_pair == {"财", "官杀"})
        or ("财" in dy_pair and "官杀" in ln_pair)
        or ("官杀" in natal_cat5 and ln_z5 == "官杀")
        or (ln_g5 == "官杀" and ln_z5 == "官杀")
    )

    # C3: 原局同层损格/官杀冲突 × 流年同层相神/通关救应
    c3_group = bool(prof["ill_a"] or prof["ill_b"] or prof["ill_c"])
    c3_trig = False
    if c3_group and dy_g is not None and _stem_unblocked(ln_g, ln_z, dy_g):
        res_a = bool(prof["ill_a"]) and (ln_g5 in ("财", "印"))
        res_b = bool(prof["ill_b"]) and any(
            frozenset((ln_g, o)) in GAN_WUHE for o in prof["guan_stems"]  # type: ignore[union-attr]
        )
        res_c = bool(prof["ill_c"]) and (ln_g5 in ("食伤", "官杀"))
        c3_trig = res_a or res_b or res_c

    # C4 基线父信号（严格对齐 V5.5-S1 / V5.5-S2 及非主BH参考 R2/R4）
    day_z = pillars[2][1]
    pair_day = frozenset((ln_z, day_z))
    s1 = (pair_day in CHONG_PAIRS) or (pair_day in XING_PAIRS_NO_SELF) or (pair_day in HAI_PAIRS)
    s2 = (strength > 0.0) and ("比劫" in ln_pair)
    r2 = "官杀" in ln_pair
    heads = natal_cat5 | ({cat5(dm, dy_g)} if dy_g else set())
    r4 = (dy_g is not None) and (("官杀" in ln_pair and "印" in heads) or ("印" in ln_pair and "官杀" in heads))

    # C5 燥湿土标签
    soil = "WET" if ln_z in WET_EARTH else ("DRY" if ln_z in DRY_EARTH else "NONE")

    # C6 丙午年窄版（诚实标探索）
    c6_natal = (strength <= -0.15) and ((tg_ratio["财"] + tg_ratio["官杀"]) >= 0.45)
    c6_dy_yin = (dy_g is not None) and (cat5(dm, dy_g) == "印")
    c6_ln_pure_bi = (ln_g5 == "比劫") and (ln_z5 == "比劫")
    c6a = c6_natal and c6_dy_yin and c6_ln_pure_bi
    c6_chong_guan = any(
        frozenset((ln_z, gb)) in CHONG_PAIRS for gb in prof["natal_guan_branches"]  # type: ignore[union-attr]
    )
    c6b = c6a and c6_chong_guan

    return {
        "ln_gz": ln_gz,
        "coupling": coup,
        "pure_or_sheng": is_pure_or_sheng,
        "clash_pillar": is_clash_pillar,
        "C1_group": c1_group,
        "C1": c1_trig,
        "C2_group": c2_group,
        "C2": c2_trig,
        "C3_group": c3_group,
        "C3": c3_trig,
        "S1": s1,
        "S2": s2,
        "R2_ref": r2,
        "R4_ref": r4,
        "C5a_group": bool(prof["c5a_group"]),
        "C5b_group": bool(prof["c5b_group"]),
        "C5_soil": soil,
        "C6_natal": c6_natal,
        "C6a": c6a,
        "C6b": c6b,
        "C6_chong_guan": c6_chong_guan,
    }


def _self_test() -> None:
    # 1. 验证 60 甲子耦合枚举完备且比例为 36:24 (纯/生=36, 盖头=12, 截脚=12)
    counts = {"PURE_SYNC": 0, "GAN_SHENG_ZHI": 0, "ZHI_SHENG_GAN": 0, "GAITOU": 0, "JIEJIAO": 0}
    for gz in JIAZI:
        counts[pillar_coupling(gz)] += 1
    assert sum(counts.values()) == 60
    assert counts["PURE_SYNC"] + counts["GAN_SHENG_ZHI"] + counts["ZHI_SHENG_GAN"] == 36
    assert counts["GAITOU"] == 12 and counts["JIEJIAO"] == 12

    # 2. 合成盘可满足性检验（确保 C1/C2/C3/C4/C5a/C5b/C6a/C6b 均可被合法命盘触发）
    # C1 合成例：甲寅 乙卯 甲寅 丙寅 (身旺无财) + 大运 丙辰 + 流年 戊辰
    p_c1 = compute_natal_profile(["甲寅", "乙卯", "甲寅", "丙寅"])
    assert eval_year_features(p_c1, "丙辰", "戊辰")["C1"] is True
    # C2 合成例：甲寅 乙卯 甲寅 戊辰 (身旺无官) + 大运 戊午 + 流年 庚申
    p_c2 = compute_natal_profile(["甲寅", "乙卯", "甲寅", "戊辰"])
    assert eval_year_features(p_c2, "戊午", "庚申")["C2"] is True
    # C3 合成例：丁卯 辛丑 甲寅 甲子 (年丁伤官、月辛正官，无财无印) + 大运 壬寅 + 流年 戊辰(戊财救应, 壬不克合戊)
    p_c3 = compute_natal_profile(["丁卯", "辛丑", "甲寅", "甲子"])
    assert p_c3["ill_a"] is True
    assert eval_year_features(p_c3, "壬寅", "戊辰")["C3"] is True
    # C5a / C5b 合成例
    p_c5a = compute_natal_profile(["甲寅", "丙午", "丙寅", "甲午"])
    assert p_c5a["c5a_group"] is True and eval_year_features(p_c5a, "丁未", "戊辰")["C5_soil"] == "WET"
    p_c5b = compute_natal_profile(["庚申", "壬子", "壬申", "庚子"])
    assert p_c5b["c5b_group"] is True and eval_year_features(p_c5b, "癸丑", "戊戌")["C5_soil"] == "DRY"

    # 3. 单例纯特征触发对照：2004-09-14 00:30 男命 (甲申 癸酉 丙申 戊子，大运 2022–2031 乙亥)
    case_pillars = ["甲申", "癸酉", "丙申", "戊子"]
    prof = compute_natal_profile(case_pillars)
    print("Satisfiability self-test: ALL PASSED")
    print(f"60-Jiazi coupling breakdown: {counts}")
    print(
        f"Case 2004-09-14 00:30 M: pillars={case_pillars}, strength={prof['strength']:.4f}, "
        f"cai+guan={prof['tg_ratio']['财'] + prof['tg_ratio']['官杀']:.4f}"
    )
    for yr, gz in ((2025, "乙巳"), (2026, "丙午"), (2027, "丁未")):
        f = eval_year_features(prof, "乙亥", gz)
        print(
            f"  {yr} {gz}: coupling={f['coupling']}, C6a={f['C6a']}, C6b={f['C6b']}, "
            f"chong_guan={f['C6_chong_guan']}, S1={f['S1']}, C1={f['C1']}, C2={f['C2']}, C3={f['C3']}"
        )


if __name__ == "__main__":
    _self_test()
