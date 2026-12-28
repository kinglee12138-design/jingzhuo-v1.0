#!/usr/bin/env python3
"""
精琢外部实证复核 v1（七加一 a7plus1.com）· 零自由度纯特征定义（A1–A9 及附表）
==========================================================================
严格合规声明：
1. 本文件仅包含纯命盘特征函数（仅接收四柱/大运/流年干支），绝不读取任何语料或事件标注文件，
   绝不计算任何真实数据的命中率、O/E 或 p 值；
2. 旺衰、藏干、十神与大运步进口径 100% 复用正式引擎 bazi_calibration.py 与
   jz_deep_mining_v1/scripts/feature_defs.py（零新增可调权重）；
3. 直接运行本脚本仅执行 PREREG.md v1.1 §5 要求的纯合成盘正/反例单元测试（含 A9 真印藏干根、
   A8 s56max 两臂、A1 大运支伏吟/父母星墓/交叉错配安慰剂、A6 排子卯刑+A6-sub 子卯刑及 A2–A5/A7 边界）。
"""

from __future__ import annotations

import datetime
import re
from typing import Dict, Sequence, Tuple

GAN = "甲乙丙丁戊己庚辛壬癸"
ZHI = "子丑寅卯辰巳午未申酉戌亥"
JIAZI = tuple(GAN[i % 10] + ZHI[i % 12] for i in range(60))
JIAZI_SET = frozenset(JIAZI)

GAN_WX: Dict[str, str] = {
    "甲": "木", "乙": "木",
    "丙": "火", "丁": "火",
    "戊": "土", "己": "土",
    "庚": "金", "辛": "金",
    "壬": "水", "癸": "水",
}
GAN_YY: Dict[str, int] = {g: (0 if i % 2 == 0 else 1) for i, g in enumerate(GAN)}
WX_GEN: Dict[str, str] = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
WX_INV_GEN: Dict[str, str] = {v: k for k, v in WX_GEN.items()}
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

# PREREG.md v1.1 §1.3 地支关系原语（零歧义枚举）
CHONG_PAIRS = frozenset(frozenset(p) for p in ("子午", "丑未", "寅申", "卯酉", "辰戌", "巳亥"))
# A6 主定义异支三刑对：明确排除子卯刑与辰午酉亥自刑（注：V5.5-S1 含子卯刑，A6-sub 单列子卯刑对照）
SANXING_PAIRS = frozenset(frozenset(p) for p in ("寅巳", "巳申", "寅申", "丑戌", "戌未", "丑未"))
ZIMAO_PAIR = frozenset(("子", "卯"))
HAI_PAIRS = frozenset(frozenset(p) for p in ("子未", "丑午", "寅巳", "卯辰", "申亥", "酉戌"))
LIUHE_PAIRS = frozenset(frozenset(p) for p in ("子丑", "寅亥", "卯戌", "辰酉", "巳申", "午未"))
# 半三合（须含旺支 子/午/卯/酉，显式排除无旺支拱合 申辰/寅戌/巳丑/亥未）
BANSANHE_PAIRS = frozenset(frozenset(p) for p in ("申子", "子辰", "寅午", "午戌", "巳酉", "酉丑", "亥卯", "卯未"))
HE_FOR_A4_PAIRS = LIUHE_PAIRS | BANSANHE_PAIRS

# 五行五墓表（对齐文28与文33）
WX_GRAVE: Dict[str, str] = {"木": "未", "火": "戌", "土": "戌", "金": "丑", "水": "辰"}
# 四墓库财库表（严格对齐文33：甲乙日主无土专库）
CAIKU_BY_DM: Dict[str, str] = {
    "戊": "辰", "己": "辰",
    "壬": "戌", "癸": "戌",
    "丙": "丑", "丁": "丑",
    "庚": "未", "辛": "未",
}

# 丧父 / 丧母冻结正则（PREREG.md v1.1 §1.5，零人工干预）
FATHER_RE = re.compile(r"父|爸|爹|老爸|家父|父亲|丧父|克父|杀父")
MOTHER_RE = re.compile(r"母|妈|娘|老妈|家母|母亲|丧母|克母")
BOTH_PARENT_RE = re.compile(r"父母|双亲|爸妈")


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


def compute_s56max_strength(pillars: Sequence[str]) -> float:
    """与正式引擎 bazi_calibration.py 100% 同构的 s56max 强弱分值。"""
    dm = pillars[2][0]
    help_w = 0.0
    total = 0.0
    for idx, p in enumerate(pillars):
        g, z = p[0], p[1]
        if idx != 2:
            w = S56MAX_STEM_WEIGHTS[idx]
            if cat5(dm, g) in ("比劫", "印"):
                help_w += w
            total += w
        bw = S56MAX_BRANCH_WEIGHTS[idx]
        hg = S56MAX_HIDE_GANS[z]
        hw = S56MAX_HIDE_WEIGHTS[len(hg)]
        for cg, frac in zip(hg, hw):
            if cat5(dm, cg) in ("比劫", "印"):
                help_w += bw * frac
        total += bw
    return help_w / total - 0.5


def dayun_gz_for_year(
    pillars: Sequence[str],
    gender: str,
    birth_year: int,
    start_age: float,
    ziwei_birth_iso: str | None,
    year: int,
) -> str | None:
    """与 explore_jobentry/run.py、jz_deep_mining_v1/scripts/feature_defs.py 完全同构的大运步进函数。"""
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


def classify_parent_death(quote: str, note: str = "") -> str:
    """按 PREREG.md v1.1 §1.5 冻结正则分类丧亲事件：father / mother / both_or_unspecified。"""
    text = f"{quote or ''} {note or ''}"
    has_f = bool(FATHER_RE.search(text))
    has_m = bool(MOTHER_RE.search(text))
    has_both = bool(BOTH_PARENT_RE.search(text))
    if has_f and not has_m and not has_both:
        return "father"
    if has_m and not has_f and not has_both:
        return "mother"
    return "both_or_unspecified"


def compute_natal_features(pillars: Sequence[str]) -> Dict[str, object]:
    """计算单盘全部原局静态特征（A2–A9 及 A1 静态底表、所有 sub 拆项）。"""
    assert len(pillars) == 4 and all(p in JIAZI_SET for p in pillars), f"Invalid pillars: {pillars}"
    yg, yz = pillars[0][0], pillars[0][1]
    mg, mz = pillars[1][0], pillars[1][1]
    dm, dz = pillars[2][0], pillars[2][1]
    hg, hz = pillars[3][0], pillars[3][1]

    dm_wx = GAN_WX[dm]
    other_g = (yg, mg, hg)
    other_z = (yz, mz, hz)
    four_z = (yz, mz, dz, hz)
    z_set = frozenset(four_z)

    strength = compute_s56max_strength(pillars)

    # A2: 原局 7 字（年月时干 + 四支本气）官杀≥2 且 印≥2
    seven_gans = (yg, mg, hg, ZHI_MAIN_GAN[yz], ZHI_MAIN_GAN[mz], ZHI_MAIN_GAN[dz], ZHI_MAIN_GAN[hz])
    seven_cats = tuple(cat5(dm, g) for g in seven_gans)
    seven_ss10 = tuple(ss10(dm, g) for g in seven_gans)
    guan_cnt = sum(1 for c in seven_cats if c == "官杀")
    yin_cnt = sum(1 for c in seven_cats if c == "印")
    a2 = (guan_cnt >= 2) and (yin_cnt >= 2)

    # A2-sub: 梯度 + [S-02] 护栏反低组 + 文03时柱正官一位且原局无七杀
    hour_has_zg = (ss10(dm, hg) == "正官") or (ss10(dm, ZHI_MAIN_GAN[hz]) == "正官")
    total_zg = sum(1 for s in seven_ss10 if s == "正官")
    total_qs = sum(1 for s in seven_ss10 if s == "七杀")
    a2_hour_zg_only = hour_has_zg and (total_zg == 1) and (total_qs == 0)

    # A3: 日支本气十神 ∈ {正财, 伤官}（女命限定在评估人群控制；男命用于 A3-sub 阴性对照）
    day_z_ss10 = ss10(dm, ZHI_MAIN_GAN[dz])
    a3 = day_z_ss10 in ("正财", "伤官")

    # A4: 夫妻宫一冲一合（月支六冲日支 ∧ 年或时支与日支六合或半三合）
    m_chong_d = frozenset((mz, dz)) in CHONG_PAIRS
    y_he_d = frozenset((yz, dz)) in HE_FOR_A4_PAIRS
    h_he_d = frozenset((hz, dz)) in HE_FOR_A4_PAIRS
    a4 = m_chong_d and (y_he_d or h_he_d)
    a4_liuhe = m_chong_d and any(frozenset((z, dz)) in LIUHE_PAIRS for z in (yz, hz))
    a4_bansanhe = m_chong_d and any(frozenset((z, dz)) in BANSANHE_PAIRS for z in (yz, hz))

    # A5: 原局比劫穿日支（[B-07] 同口径重复验证）
    a5 = any((z_cat5(dm, z) == "比劫") and (frozenset((z, dz)) in HAI_PAIRS) for z in other_z)

    # A6: 原局异支三刑（SANXING_PAIRS 6 组，明确排除子卯刑与自刑；A6-sub 单列子卯刑）
    a6 = any(pair.issubset(z_set) for pair in SANXING_PAIRS)
    a6_full_sanxing = ({"寅", "巳", "申"}.issubset(z_set)) or ({"丑", "戌", "未"}.issubset(z_set))
    a6_half_sanxing = a6 and (not a6_full_sanxing)
    a6_zimao = ZIMAO_PAIR.issubset(z_set)

    # A7: 原局财库（[B-09] 重复验证；甲乙无土专库恒 False）
    a7 = (dm in CAIKU_BY_DM) and (CAIKU_BY_DM[dm] in z_set)

    # A8: 条件子集 = 年月天干相邻一财一印；两臂 = 身旺(arm1) vs 身弱/中和(arm0)
    a8_group = {cat5(dm, yg), cat5(dm, mg)} == {"财", "印"}
    a8_arm1 = a8_group and (strength > 0.0)
    a8_arm0 = a8_group and (strength <= 0.0)

    # A9: 条件子集 = 金水伤官 ∪ 土金伤官；喜用臂(arm1) = 金水透官杀 ∨ 土金真印(透印且四支藏干含印)
    is_jinshui = (dm in ("庚", "辛")) and (mz in ("亥", "子"))
    is_tujin = (dm in ("戊", "己")) and (mz in ("申", "酉"))
    a9_group = is_jinshui or is_tujin
    jinshui_tou_guan = is_jinshui and any(cat5(dm, g) == "官杀" for g in other_g)
    tujin_tou_yin = is_tujin and any(cat5(dm, g) == "印" for g in other_g)
    tujin_root_yin = is_tujin and any(
        cat5(dm, cg) == "印" for z in four_z for cg in S56MAX_HIDE_GANS[z]
    )
    tujin_true_yin = tujin_tou_yin and tujin_root_yin
    tujin_fake_yin = tujin_tou_yin and (not tujin_root_yin)
    a9_arm1 = jinshui_tou_guan or tujin_true_yin
    a9_arm0 = a9_group and (not a9_arm1)

    # A1 静态底表（父=财五行墓，母=印五行墓，以及文26原局财/印星柱）
    father_grave_z = WX_GRAVE[WX_CTRL[dm_wx]]
    mother_grave_z = WX_GRAVE[WX_INV_GEN[dm_wx]]
    father_star_pillars = frozenset(p for p in pillars if z_cat5(dm, p[1]) == "财")
    mother_star_pillars = frozenset(p for p in pillars if z_cat5(dm, p[1]) == "印")

    return {
        "dm": dm,
        "pillars": tuple(pillars),
        "strength": strength,
        # A1 静态信息
        "father_grave_z": father_grave_z,
        "mother_grave_z": mother_grave_z,
        "father_star_pillars": father_star_pillars,
        "mother_star_pillars": mother_star_pillars,
        # A2
        "A2": a2,
        "A2_guan_cnt": guan_cnt,
        "A2_yin_cnt": yin_cnt,
        "A2_guan_only": (guan_cnt >= 1) and (yin_cnt == 0),
        "A2_yin_only": (yin_cnt >= 1) and (guan_cnt == 0),
        "A2_s02_low": (guan_cnt >= 2) and (yin_cnt < 2),
        "A2_both_ge1": (guan_cnt >= 1) and (yin_cnt >= 1),
        "A2_hour_zg_only": a2_hour_zg_only,
        # A3
        "A3": a3,
        "day_z_ss10": day_z_ss10,
        "A3_zhengcai": day_z_ss10 == "正财",
        "A3_shangguan": day_z_ss10 == "伤官",
        "A3_zhengyin": day_z_ss10 == "正印",
        # A4
        "A4": a4,
        "A4_mchong_nohe": m_chong_d and not (y_he_d or h_he_d),
        "A4_mchong_yhe": m_chong_d and y_he_d,
        "A4_mchong_hhe": m_chong_d and h_he_d,
        "A4_mchong_liuhe": a4_liuhe,
        "A4_mchong_bansanhe": a4_bansanhe,
        # A5
        "A5": a5,
        # A6
        "A6": a6,
        "A6_full_sanxing": a6_full_sanxing,
        "A6_half_sanxing": a6_half_sanxing,
        "A6_zimao": a6_zimao,
        # A7
        "A7": a7,
        # A8
        "A8_group": a8_group,
        "A8_arm1": a8_arm1,
        "A8_arm0": a8_arm0,
        # A9
        "A9_group": a9_group,
        "A9_arm1": a9_arm1,
        "A9_arm0": a9_arm0,
        "A9_is_jinshui": is_jinshui,
        "A9_jinshui_arm1": jinshui_tou_guan,
        "A9_jinshui_arm0": is_jinshui and (not jinshui_tou_guan),
        "A9_is_tujin": is_tujin,
        "A9_tujin_arm1": tujin_true_yin,
        "A9_tujin_arm0": is_tujin and (not tujin_true_yin),
        "A9_tujin_fake_yin": tujin_fake_yin,
    }


def eval_a1_year(natal: Dict[str, object], dy_gz: str | None, ln_gz: str) -> Dict[str, bool]:
    """计算单一年份的 A1 主特征（大运支伏吟 ∨ 流年支=对应父母星墓）及全部 A1-sub 拆项。"""
    ln_z = ln_gz[1]
    dy_z = dy_gz[1] if dy_gz is not None else None
    fg = natal["father_grave_z"]
    mg = natal["mother_grave_z"]

    cue1_fuyin = (dy_z is not None) and (ln_z == dy_z)
    cue2_father = ln_z == fg
    cue2_mother = ln_z == mg

    return {
        "cue1_fuyin": cue1_fuyin,
        "cue2_father": cue2_father,
        "cue2_mother": cue2_mother,
        "A1_father": cue1_fuyin or cue2_father,
        "A1_mother": cue1_fuyin or cue2_mother,
        # A1-sub 交叉错配安慰剂：父错用印墓 / 母错用财墓
        "placebo_father_uses_mother_grave": cue2_mother,
        "placebo_mother_uses_father_grave": cue2_father,
        # A1-sub [L-16] 大运星墓对照
        "l16_dy_father_grave": (dy_z is not None) and (dy_z == fg),
        "l16_dy_mother_grave": (dy_z is not None) and (dy_z == mg),
        # A1-sub 文26 线索③：大运整柱伏吟原局父母星柱
        "cue3_father_pillar": (dy_gz is not None) and (dy_gz in natal["father_star_pillars"]),  # type: ignore[operator]
        "cue3_mother_pillar": (dy_gz is not None) and (dy_gz in natal["mother_star_pillars"]),  # type: ignore[operator]
    }


def run_synthetic_self_tests() -> None:
    """PREREG.md v1.1 §5 要求的纯合成盘正/反例单元测试（零读取真实语料）。"""
    # 1. A1：大运支伏吟、父母星墓、交叉错配安慰剂、起运前 False、L-16 大运星墓、文26线索③
    # 甲木日主：财=土(墓戌)，印=水(墓辰)
    p_a1 = ("甲子", "乙丑", "甲戌", "丙寅")
    n_a1 = compute_natal_features(p_a1)
    assert n_a1["father_grave_z"] == "戌" and n_a1["mother_grave_z"] == "辰"
    # 起运前 dy_gz=None：cue1 必 False，cue2 仅看流年支
    y_pre = eval_a1_year(n_a1, None, "甲戌")
    assert y_pre["cue1_fuyin"] is False and y_pre["cue2_father"] is True and y_pre["A1_father"] is True
    assert y_pre["cue2_mother"] is False and y_pre["placebo_mother_uses_father_grave"] is True
    # 大运支伏吟（非干支全同：大运丙午 vs 流年壬午）
    y_fy = eval_a1_year(n_a1, "丙午", "壬午")
    assert y_fy["cue1_fuyin"] is True and y_fy["A1_father"] is True and y_fy["A1_mother"] is True
    assert y_fy["cue2_father"] is False and y_fy["cue2_mother"] is False
    # 双全假反例
    y_neg = eval_a1_year(n_a1, "丙午", "甲子")
    assert y_neg["A1_father"] is False and y_neg["A1_mother"] is False
    # L-16 大运星墓 & 文26 线索③（甲戌为财星柱）
    y_c3 = eval_a1_year(n_a1, "甲戌", "癸亥")
    assert y_c3["l16_dy_father_grave"] is True and y_c3["cue3_father_pillar"] is True
    assert y_c3["cue3_mother_pillar"] is False
    # 丧父/丧母正则边界
    assert classify_parent_death("2015年父亲去世") == "father"
    assert classify_parent_death("2018年母亡") == "mother"
    assert classify_parent_death("父母双亡") == "both_or_unspecified"
    assert classify_parent_death("家里老人去世") == "both_or_unspecified"

    # 2. A2：7 字本气 官杀≥2 ∧ 印≥2（含 S-02 反低组与时柱正官一位）
    # 日主甲：官杀=金(庚辛申酉)，印=水(壬癸亥子)
    n_a2_pos = compute_natal_features(("庚子", "辛亥", "甲寅", "丙午"))  # 官杀2(庚辛) 印2(子亥)
    assert n_a2_pos["A2"] is True and n_a2_pos["A2_s02_low"] is False
    n_a2_s02_low = compute_natal_features(("庚申", "辛酉", "甲寅", "丙午"))  # 官杀4 印0
    assert n_a2_s02_low["A2"] is False and n_a2_s02_low["A2_s02_low"] is True and n_a2_s02_low["A2_guan_only"] is True
    n_a2_hzg = compute_natal_features(("甲子", "乙亥", "甲寅", "辛未"))  # 仅时干辛为正官，无七杀
    assert n_a2_hzg["A2_hour_zg_only"] is True
    n_a2_hzg_neg = compute_natal_features(("庚子", "乙亥", "甲寅", "辛未"))  # 混七杀庚
    assert n_a2_hzg_neg["A2_hour_zg_only"] is False

    # 3. A3：日支本气 正财/伤官 vs 正印/偏财
    # 甲日：丑(己=正财), 午(丁=伤官), 子(癸=正印), 辰(戊=偏财)
    assert compute_natal_features(("甲子", "丙寅", "甲午", "戊辰"))["A3"] is True  # 伤官
    assert compute_natal_features(("甲子", "丙寅", "甲午", "戊辰"))["A3_shangguan"] is True
    assert compute_natal_features(("乙丑", "丙寅", "甲辰", "戊辰"))["A3"] is False  # 偏财
    # 己日：亥(壬=正财), 酉(辛=食神) -> 癸日：午(丁=偏财), 巳(丙=正财)
    assert compute_natal_features(("甲子", "丙寅", "己亥", "戊辰"))["A3_zhengcai"] is True
    assert compute_natal_features(("甲子", "丙寅", "己亥", "戊辰"))["A3"] is True
    assert compute_natal_features(("甲子", "丙寅", "甲子", "戊辰"))["A3"] is False
    assert compute_natal_features(("甲子", "丙寅", "甲子", "戊辰"))["A3_zhengyin"] is True

    # 4. A4：月支六冲日支 ∧ (年或时支与日支六合或半三合)；排除拱合
    # 月午冲日子，年丑六合子 -> True
    assert compute_natal_features(("乙丑", "壬午", "甲子", "丙寅"))["A4"] is True
    # 月午冲日子，时申半三合子 -> True
    assert compute_natal_features(("甲寅", "壬午", "甲子", "壬申"))["A4"] is True
    # 月申冲日寅，年戌拱合寅（无旺支午）-> False！
    assert compute_natal_features(("甲戌", "壬申", "甲寅", "丙子"))["A4"] is False
    # 单月冲无合 -> False
    n_a4_nohe = compute_natal_features(("甲寅", "壬午", "甲子", "丙寅"))
    assert n_a4_nohe["A4"] is False and n_a4_nohe["A4_mchong_nohe"] is True

    # 5. A5：原局比劫穿日支（六害）
    # 用合法 60 甲子：日主乙，日支巳（乙巳），月支寅（丙寅，本气甲=比劫，寅巳穿）-> True
    assert compute_natal_features(("甲子", "丙寅", "乙巳", "戊寅"))["A5"] is True
    # 反例：日主丙，日支巳（丙巳不合法；用癸巳），月支寅（甲木=伤官非比劫）-> False
    assert compute_natal_features(("甲子", "丙寅", "癸巳", "戊午"))["A5"] is False

    # 6. A6：异支三刑（排子卯刑与自刑），A6-sub 单列子卯刑
    n_a6_half = compute_natal_features(("甲寅", "己巳", "甲子", "戊辰"))  # 寅巳半三刑
    assert n_a6_half["A6"] is True and n_a6_half["A6_half_sanxing"] is True and n_a6_half["A6_full_sanxing"] is False
    n_a6_full = compute_natal_features(("甲寅", "己巳", "甲申", "戊辰"))  # 寅巳申全三刑
    assert n_a6_full["A6"] is True and n_a6_full["A6_full_sanxing"] is True
    # 关键边界：仅子卯刑 -> A6 必须为 False，A6_zimao 必须为 True！
    n_a6_zm = compute_natal_features(("甲子", "丁卯", "甲子", "甲子"))
    assert n_a6_zm["A6"] is False and n_a6_zm["A6_zimao"] is True
    # 仅自刑（双亥）-> A6 必须为 False！
    n_a6_self = compute_natal_features(("乙亥", "丁亥", "甲子", "甲子"))
    assert n_a6_self["A6"] is False and n_a6_self["A6_zimao"] is False

    # 7. A7：原局财库（甲乙日主恒 False）
    assert compute_natal_features(("甲辰", "丙寅", "戊午", "庚申"))["A7"] is True   # 戊见辰
    assert compute_natal_features(("甲戌", "丙寅", "壬午", "庚申"))["A7"] is True   # 壬见戌
    assert compute_natal_features(("乙丑", "丙寅", "丙午", "庚申"))["A7"] is True   # 丙见丑
    assert compute_natal_features(("乙未", "丙寅", "庚午", "庚申"))["A7"] is True   # 庚见未
    assert compute_natal_features(("甲辰", "己未", "甲戌", "乙丑"))["A7"] is False  # 甲见四库恒 False

    # 8. A8：年月天干相邻一财一印 × s56max 强弱两臂（正例 arm1 / 正例 arm0 / 反例非相邻）
    # 日主甲：财=戊己，印=壬癸
    # 正例 arm1（身旺 strength > 0）：年干戊(财) 月干壬(印)，地支寅亥子卯全印比
    n_a8_arm1 = compute_natal_features(("戊寅", "壬子", "甲寅", "乙亥"))
    assert n_a8_arm1["A8_group"] is True and n_a8_arm1["strength"] > 0.0
    assert n_a8_arm1["A8_arm1"] is True and n_a8_arm1["A8_arm0"] is False
    # 正例 arm0（身弱 strength <= 0）：年干戊(财) 月干壬(印)，地支申酉戌午全财官食伤
    n_a8_arm0 = compute_natal_features(("戊申", "壬戌", "甲午", "庚午"))
    assert n_a8_arm0["A8_group"] is True and n_a8_arm0["strength"] <= 0.0
    assert n_a8_arm0["A8_arm0"] is True and n_a8_arm0["A8_arm1"] is False
    # 反例：非相邻（年干戊财、时干壬印、月干甲比）-> A8_group 必 False
    n_a8_neg = compute_natal_features(("戊寅", "甲子", "甲寅", "壬申"))
    assert n_a8_neg["A8_group"] is False and n_a8_neg["A8_arm1"] is False and n_a8_neg["A8_arm0"] is False

    # 9. A9：金水伤官（透官 vs 不透官）与 土金伤官「真印」（藏干有根 vs 假印无根）
    # 金水伤官正例（庚日亥月 + 透丙火官杀）
    n_a9_js_pos = compute_natal_features(("丙寅", "己亥", "庚申", "戊寅"))
    assert n_a9_js_pos["A9_is_jinshui"] is True and n_a9_js_pos["A9_group"] is True
    assert n_a9_js_pos["A9_arm1"] is True and n_a9_js_pos["A9_arm0"] is False
    # 金水伤官反例（庚日亥月 + 无透官杀，仅地支寅藏丙火不透）
    n_a9_js_neg = compute_natal_features(("甲寅", "己亥", "庚申", "戊寅"))
    assert n_a9_js_neg["A9_is_jinshui"] is True and n_a9_js_neg["A9_arm0"] is True and n_a9_js_neg["A9_arm1"] is False
    # 土金伤官「真印」正例（戊日申月 + 透丙火印 + 日支午/寅/戌/未藏火印）
    n_a9_tj_true = compute_natal_features(("丙子", "庚申", "戊午", "辛酉"))
    assert n_a9_tj_true["A9_is_tujin"] is True and n_a9_tj_true["A9_tujin_arm1"] is True
    assert n_a9_tj_true["A9_arm1"] is True and n_a9_tj_true["A9_tujin_fake_yin"] is False
    # 土金伤官「真印」含余气藏干正例（戊日申月 + 透丁火印 + 时支戌藏戊辛丁 -> 丁为火印余气根！）
    n_a9_tj_true_rem = compute_natal_features(("甲子", "庚申", "戊子", "丁戌")) if "丁戌" in JIAZI_SET else compute_natal_features(("丁酉", "戊申", "戊辰", "壬戌"))
    assert n_a9_tj_true_rem["A9_is_tujin"] is True and n_a9_tj_true_rem["A9_tujin_arm1"] is True and n_a9_tj_true_rem["A9_arm1"] is True
    # 土金伤官「假印」反例（戊日申月 + 透丙火印，但四柱地支子申子酉全无丙丁火藏干！）
    n_a9_tj_fake = compute_natal_features(("丙子", "庚申", "戊子", "辛酉"))
    assert n_a9_tj_fake["A9_is_tujin"] is True and n_a9_tj_fake["A9_tujin_fake_yin"] is True
    assert n_a9_tj_fake["A9_tujin_arm1"] is False and n_a9_tj_fake["A9_arm1"] is False and n_a9_tj_fake["A9_arm0"] is True
    # 非调候伤官反例
    assert compute_natal_features(("甲子", "丙寅", "戊午", "辛酉"))["A9_group"] is False

    print("[SELF-TEST OK] All synthetic positive/negative assertions for A1-A9 (including A8 s56max arms, A9 true-Yin hidden-stem root vs fake-Yin, A1 Fuyin/grave/placebo, A6 no-ZiMao + A6_zimao) passed!")


if __name__ == "__main__":
    run_synthetic_self_tests()
