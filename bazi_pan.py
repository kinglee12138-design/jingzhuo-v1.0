# -*- coding: utf-8 -*-
"""
八字排盘核心引擎 —— 基于 6tail/lunar-python（lunar-javascript 官方 Python 移植版）
提供四柱、藏干、十神、五行力量、纳音、十二长生、空亡、胎元/胎息/命宫/身宫、
节气边界、干支关系，以及完整的大运 / 小运 / 流年 / 流月推演。
"""

from datetime import datetime
import re
from typing import Any, Dict, List, Optional, Tuple
from lunar_python import EightChar, Lunar, LunarYear, Solar
from lunar_python.util import LunarUtil, SolarUtil

# ===================================================================
# 基础常量（与 6tail/lunar-python 保持完全一致）
# ===================================================================

GAN_LIST = list(LunarUtil.GAN[1:])  # ['甲', ..., '癸']
ZHI_LIST = list(LunarUtil.ZHI[1:])  # ['子', ..., '亥']

GAN_YIN_YANG = {g: ('阳' if i % 2 == 0 else '阴') for i, g in enumerate(GAN_LIST)}
ZHI_YIN_YANG = {z: ('阳' if i % 2 == 0 else '阴') for i, z in enumerate(ZHI_LIST)}

WU_XING_ORDER = ['木', '火', '土', '金', '水']
HIDE_GAN_ROLES = ['本气', '中气', '余气']

# 十二长生偏移量（与 EightChar 内置算法一致）
CHANG_SHENG_OFFSET = {
    '甲': 1, '丙': 10, '戊': 10, '庚': 7, '壬': 4,
    '乙': 6, '丁': 9, '己': 9, '辛': 0, '癸': 3,
}

# 藏干权重（用于五行能量分布参考：本气 / 中气 / 余气）
HIDE_GAN_WEIGHTS = {
    1: [1.0],
    2: [0.7, 0.3],
    3: [0.6, 0.25, 0.15],
}

# 干支生克与合冲关系表
GAN_WU_HE = {
    frozenset(('甲', '己')): '甲己合化土',
    frozenset(('乙', '庚')): '乙庚合化金',
    frozenset(('丙', '辛')): '丙辛合化水',
    frozenset(('丁', '壬')): '丁壬合化木',
    frozenset(('戊', '癸')): '戊癸合化火',
}

ZHI_LIU_HE = {
    frozenset(('子', '丑')): '子丑六合土',
    frozenset(('寅', '亥')): '寅亥六合木',
    frozenset(('卯', '戌')): '卯戌六合火',
    frozenset(('辰', '酉')): '辰酉六合金',
    frozenset(('巳', '申')): '巳申六合水',
    frozenset(('午', '未')): '午未六合土',
}

ZHI_LIU_CHONG = {
    frozenset(('子', '午')): '子午相冲',
    frozenset(('丑', '未')): '丑未相冲',
    frozenset(('寅', '申')): '寅申相冲',
    frozenset(('卯', '酉')): '卯酉相冲',
    frozenset(('辰', '戌')): '辰戌相冲',
    frozenset(('巳', '亥')): '巳亥相冲',
}

ZHI_LIU_HAI = {
    frozenset(('子', '未')): '子未相害',
    frozenset(('丑', '午')): '丑午相害',
    frozenset(('寅', '巳')): '寅巳相害',
    frozenset(('卯', '辰')): '卯辰相害',
    frozenset(('申', '亥')): '申亥相害',
    frozenset(('酉', '戌')): '酉戌相害',
}

ZHI_SAN_HE = [
    ({'申', '子', '辰'}, '申子辰三合水局'),
    ({'亥', '卯', '未'}, '亥卯未三合木局'),
    ({'寅', '午', '戌'}, '寅午戌三合火局'),
    ({'巳', '酉', '丑'}, '巳酉丑三合金局'),
]

ZHI_SAN_HUI = [
    ({'寅', '卯', '辰'}, '寅卯辰三会木局'),
    ({'巳', '午', '未'}, '巳午未三会火局'),
    ({'申', '酉', '戌'}, '申酉戌三会金局'),
    ({'亥', '子', '丑'}, '亥子丑三会水局'),
]

ZHI_XING_PAIRS = {
    frozenset(('子', '卯')): '子卯无礼之刑',
    frozenset(('寅', '巳')): '寅巳相刑',
    frozenset(('巳', '申')): '巳申相刑',
    frozenset(('寅', '申')): '寅申相刑',
    frozenset(('丑', '戌')): '丑戌相刑',
    frozenset(('戌', '未')): '戌未相刑',
    frozenset(('丑', '未')): '丑未相刑',
}
ZHI_ZI_XING = {'辰', '午', '酉', '亥'}

WEEK_MAP = ['日', '一', '二', '三', '四', '五', '六']

# 五行生克与墓库映射（用于精密八字结构与应期预计算）
WX_GEN = {'木': '火', '火': '土', '土': '金', '金': '水', '水': '木'}
WX_CTRL = {'木': '土', '土': '水', '水': '火', '火': '金', '金': '木'}
WX_KU = {
    '木': ('未',),
    '火': ('戌',),
    '金': ('丑',),
    '水': ('辰',),
    '土': ('辰', '戌'),
}
# V5.1 丧亲应期八字双尺专用五行墓库表（木→未，火→戌，土→戌，金→丑，水→辰）
WX_TOMB = {'木': '未', '火': '戌', '土': '戌', '金': '丑', '水': '辰'}
KU_CHONG = {'辰': '戌', '戌': '辰', '丑': '未', '未': '丑'}
BI_JIE_SS = {'比肩', '劫财'}
YIN_XIAO_SS = {'正印', '偏印'}
SHI_SHANG_SS = {'食神', '伤官'}
CAI_SS = {'正财', '偏财'}
GUAN_SHA_SS = {'正官', '七杀'}


def _is_gan_ke(g1: str, g2: str) -> bool:
    """判断两干是否阳克阳或阴克阴（天克地冲中的天克，含常规相克）。"""
    wx1, wx2 = get_wu_xing(g1), get_wu_xing(g2)
    return WX_CTRL.get(wx1) == wx2 or WX_CTRL.get(wx2) == wx1


def compute_bazi_analysis(
    gender: str,
    pillars_list: List[Dict[str, Any]],
    wuxing: Dict[str, Any],
    relations: Dict[str, List[str]],
    da_yun_steps: List[Dict[str, Any]],
    hour_known: bool = True,
) -> Dict[str, Any]:
    """
    基于 693 例实证与 GitHub 开源八字实战体系（跃渊 v1.8 / 盲派补缺开库）的确定性预计算：
    - 日主旺衰/根气 + 假从财官反例闸门
    - 食伤生财三条件（食伤生财 + 家里日时有财 + 日主有根）
    - 财库静态位置与开库预警
    - 盲派原局缺星（补缺清单）与配偶星/夫妻宫静态画像
    - 每步大运与关键流年的精准锁年信号链（结婚/离婚/灾病/事业跳档）
    """
    pos_names = ['年', '月', '日', '时']
    active_indices = [
        idx for idx, p in enumerate(pillars_list)
        if not (idx == 3 and not hour_known)
        and not p.get('unknown')
        and p.get('gan') in GAN_YIN_YANG
        and p.get('zhi') in ZHI_YIN_YANG
    ]
    non_day_indices = [idx for idx in active_indices if idx != 2]
    day_p = pillars_list[2]
    year_p = pillars_list[0]
    day_gan, day_zhi = day_p['gan'], day_p['zhi']
    year_gan, year_zhi = year_p['gan'], year_p['zhi']
    day_wx = day_p['gan_wx']

    yin_wx = next(k for k, v in WX_GEN.items() if v == day_wx)
    shi_wx = WX_GEN[day_wx]
    cai_wx = WX_CTRL[day_wx]
    guan_wx = next(k for k, v in WX_CTRL.items() if v == day_wx)

    wx_pct = {item['element']: item['percent'] for item in wuxing.get('items', [])}
    help_pct = round(wx_pct.get(day_wx, 0.0) + wx_pct.get(yin_wx, 0.0), 1)
    drain_pct = round(100.0 - help_pct, 1)

    # 1. 日主根气与得令判定
    benqi_roots = []
    yuqi_roots = []
    yin_roots = []
    tou_bi_yin = []
    for idx in active_indices:
        p = pillars_list[idx]
        if idx != 2 and p['shi_shen_gan'] in (BI_JIE_SS | YIN_XIAO_SS):
            tou_bi_yin.append(f"{pos_names[idx]}干{p['gan']}({p['shi_shen_gan']})")
        for c_idx, cg in enumerate(p['cang_gan_list']):
            if cg['shi_shen'] in BI_JIE_SS:
                if c_idx == 0:
                    benqi_roots.append(f"{pos_names[idx]}支{p['zhi']}({cg['gan']}{cg['shi_shen']})")
                else:
                    yuqi_roots.append(f"{pos_names[idx]}支{p['zhi']}({cg['gan']}{cg['shi_shen']})")
            elif cg['shi_shen'] in YIN_XIAO_SS and c_idx == 0:
                yin_roots.append(f"{pos_names[idx]}支{p['zhi']}({cg['gan']}{cg['shi_shen']})")

    month_main_ss = pillars_list[1]['cang_gan_list'][0]['shi_shen'] if pillars_list[1]['cang_gan_list'] else ''
    de_ling = month_main_ss in (BI_JIE_SS | YIN_XIAO_SS)
    has_any_root = bool(benqi_roots or yuqi_roots)
    has_benqi_root = bool(benqi_roots)

    # 统计原局十神分布（天干明透 + 地支本气 + 全部藏干）
    ss_ming = set()
    ss_all = set()
    cai_in_home = False
    cai_in_chart = False
    shishang_in_chart = False
    cai_ku_positions = []
    target_cai_kus = WX_KU[cai_wx]

    spouse_ss = CAI_SS if gender == '男' else GUAN_SHA_SS
    spouse_label = '财星(妻)' if gender == '男' else '官杀(夫)'
    spouse_positions = []

    for idx in active_indices:
        p = pillars_list[idx]
        if idx != 2:
            ss_ming.add(p['shi_shen_gan'])
            ss_all.add(p['shi_shen_gan'])
            if p['shi_shen_gan'] in CAI_SS:
                cai_in_chart = True
                if idx >= 2:
                    cai_in_home = True
            if p['shi_shen_gan'] in SHI_SHANG_SS:
                shishang_in_chart = True
            if p['shi_shen_gan'] in spouse_ss:
                spouse_positions.append(f"{pos_names[idx]}干{p['gan']}({p['shi_shen_gan']})")
        if p['zhi'] in target_cai_kus:
            cai_ku_positions.append(f"{pos_names[idx]}支{p['zhi']}")
            if idx >= 2:
                cai_in_home = True
        for c_idx, cg in enumerate(p['cang_gan_list']):
            ss_all.add(cg['shi_shen'])
            if c_idx == 0:
                ss_ming.add(cg['shi_shen'])
            if cg['shi_shen'] in CAI_SS:
                cai_in_chart = True
                if idx >= 2:
                    cai_in_home = True
            if cg['shi_shen'] in SHI_SHANG_SS:
                shishang_in_chart = True
            if cg['shi_shen'] in spouse_ss and c_idx == 0:
                spouse_positions.append(f"{pos_names[idx]}支{p['zhi']}({cg['gan']}{cg['shi_shen']})")

    # 2. 旺衰定性 + 假从财官反例闸门（V5.1：修复帮扶>=52%落空误判中和偏弱 & 得令不误触假从格）
    cong_gate = False
    cai_duo_shen_ruo = False
    if not has_any_root and not yin_roots and not de_ling and help_pct < 20.0:
        strength = '极弱（触发假从/真从反例闸门）'
        cong_gate = True
    elif not has_benqi_root and not de_ling and help_pct < 26.0 and not tou_bi_yin:
        strength = '极弱（疑似假从格，严禁机械断穷）'
        cong_gate = True
    elif help_pct >= 52.0:
        strength = '身旺' if (de_ling or has_benqi_root or help_pct >= 58.0) else '中和偏旺'
    elif help_pct >= 42.0:
        strength = '中和偏旺' if (de_ling or has_benqi_root) else '中和偏弱'
    else:
        strength = '身弱'

    # 真·财多身弱：剔除得令或明印>=2 的伪财多身弱（686例实证：得令/多印组负债仅4.0%低于基线8.5%；真失令少印组15.6% vs 7.9%, p=0.154，仅作弱防杠杆提示）
    yin_ming_cnt = sum(
        1 for i in non_day_indices if pillars_list[i]['shi_shen_gan'] in YIN_XIAO_SS
    ) + sum(
        1 for i in active_indices if pillars_list[i]['cang_gan_list'] and pillars_list[i]['cang_gan_list'][0]['shi_shen'] in YIN_XIAO_SS
    )
    if not cong_gate and not has_benqi_root and not de_ling and yin_ming_cnt < 2 and cai_in_chart and help_pct < 42.0:
        cai_duo_shen_ruo = True

    # V5.1 新增：现代干部提拔 2×2 硬判据（统计年/月/时 3 天干 + 四支本气，共 7 字）
    guan_ming_cnt = sum(
        1 for i in non_day_indices if pillars_list[i]['shi_shen_gan'] in GUAN_SHA_SS
    ) + sum(
        1 for i in active_indices if pillars_list[i]['cang_gan_list'] and pillars_list[i]['cang_gan_list'][0]['shi_shen'] in GUAN_SHA_SS
    )
    if guan_ming_cnt >= 2 and yin_ming_cnt >= 2:
        guanyin_cadre_signal = '官印同现(科级以上干部提拔强信号 2.00x)'
    elif guan_ming_cnt >= 2 and yin_ming_cnt < 2:
        guanyin_cadre_signal = '官杀偏多但缺印化(科级干部率反低 0.45x，防盲断高官)'
    else:
        guanyin_cadre_signal = ''

    # V5.1 新增：女命婚灾硬警报（仅限女命·身旺/中和偏旺且帮扶>=50% + 伤官透干 + 无财；严禁对男命输出）
    shangguan_tou_gan = any(pillars_list[i]['shi_shen_gan'] == '伤官' for i in non_day_indices)
    no_cai_all_cang = not (ss_all & CAI_SS)
    no_cai_benqi = not (ss_ming & CAI_SS)
    female_sw_sg_nocai = ''
    if gender == '女' and strength in ('身旺', '中和偏旺') and help_pct >= 50.0 and shangguan_tou_gan:
        if no_cai_all_cang:
            female_sw_sg_nocai = '⚠️女命身旺伤官透干+全藏彻底无财（婚姻不顺极高危：本地7/7、外部18/20）'
        elif no_cai_benqi:
            female_sw_sg_nocai = '⚠️女命身旺伤官透干+本气无财（婚姻不顺高危 85.7%，仅限女命）'

    # 食伤生财三条件（686例控性别+年代实证：小富+率 12.3% vs 5.6%, adj=+6.3%, p=0.006）
    shishang_shengcai_3 = bool(shishang_in_chart and cai_in_chart and cai_in_home and (has_benqi_root or bool(yin_roots)))

    # V2 新增：食伤透干或当令(月支本气) -> 经商/创业/自由业率 42.4% vs 32.4% (+10.0%)
    shishang_tou_or_ling = any(
        pillars_list[i]['shi_shen_gan'] in SHI_SHANG_SS for i in non_day_indices
    ) or (month_main_ss in SHI_SHANG_SS)

    # V3 新增：官印双透天干(小富+仅3.1% vs 11.0%) / 印星透干(5.2% vs 13.2%)
    yin_tou_gan = any(pillars_list[i]['shi_shen_gan'] in YIN_XIAO_SS for i in non_day_indices)
    guan_tou_gan = any(pillars_list[i]['shi_shen_gan'] in GUAN_SHA_SS for i in non_day_indices)
    guanyin_both_tou = bool(yin_tou_gan and guan_tou_gan)

    # V3/V4.3 新增：分性别 24~40 岁大运夫妻宫破婚诀（女大运伏吟日支+12.6% / 区分当前年份是否尚未入运）
    cur_year = datetime.now().year
    dy24_40_fuyin = []
    dy24_40_fuyin_steps = []
    dy24_40_hai = []
    dy24_40_chong = []
    for step in da_yun_steps:
        if step.get('is_childhood') or not step.get('gan_zhi'):
            continue
        if step['end_age'] >= 24 and step['start_age'] <= 40:
            dz_s = step['zhi']
            lbl = f"{step['start_age']}-{step['end_age']}岁{step['gan_zhi']}"
            if dz_s == day_zhi:
                dy24_40_fuyin.append(lbl)
                dy24_40_fuyin_steps.append({
                    'label': lbl,
                    'start_age': step['start_age'],
                    'end_age': step['end_age'],
                    'start_year': step['start_year'],
                    'end_year': step['end_year'],
                    'gan_zhi': step['gan_zhi'],
                    'unentered': step['start_year'] > cur_year,
                })
            if frozenset((dz_s, day_zhi)) in ZHI_LIU_HAI:
                dy24_40_hai.append(lbl)
            if frozenset((dz_s, day_zhi)) in ZHI_LIU_CHONG:
                dy24_40_chong.append(lbl)
    dy24_40_fuyin_unentered = bool(dy24_40_fuyin_steps) and all(
        s['unentered'] for s in dy24_40_fuyin_steps
    )

    # 盲派原局缺星（明字+本气缺失）
    missing_ten_gods = []
    if not (ss_ming & CAI_SS):
        missing_ten_gods.append('财星')
    if not (ss_ming & GUAN_SHA_SS):
        missing_ten_gods.append('官杀')
    if not (ss_ming & YIN_XIAO_SS):
        missing_ten_gods.append('印星')
    if not (ss_ming & SHI_SHANG_SS):
        missing_ten_gods.append('食伤')

    # 初判喜用提示（非从格常规法）
    if cong_gate:
        xiyong_hint = f'疑似从格候选（日主无强根，帮扶占比仅{help_pct}%）：先结合紫微三盘核查是否顺从旺势，严禁按常规身弱断负债'
    elif strength == '身旺':
        xiyong_hint = f'常规身旺（帮扶{help_pct}%）：优先喜食伤({shi_wx})、财星({cai_wx})、官杀({guan_wx})；忌印({yin_wx})比({day_wx})过重'
    elif strength == '身弱':
        xiyong_hint = f'常规身弱（帮扶{help_pct}%）：优先喜印星({yin_wx})、比劫({day_wx})扶身；忌官杀({guan_wx})财星({cai_wx})克泄无制'
    else:
        xiyong_hint = f'中和之局（帮扶{help_pct}%）：视原局病药与大运流向动态取用（喜通畅平衡）'

    # 夫妻宫（日支）原局刑冲穿合
    day_zhi_rels = []
    for key in ('zhi_he', 'zhi_chong', 'zhi_xing_hai'):
        for item in relations.get(key, []):
            if '日' in item.split('·')[0]:
                day_zhi_rels.append(item)
    day_zhi_main_ss = day_p['cang_gan_list'][0]['shi_shen'] if day_p['cang_gan_list'] else ''

    # V5.1 第二档弱参考（不进硬打分；仅限男命，女命反向）
    male_jiecai_bijie_note = (
        '[二级参考·小样本n=6：男命婚不顺/未婚风险偏高，女命反向]'
        if (gender == '男' and month_main_ss == '劫财' and day_zhi_main_ss in BI_JIE_SS)
        else ''
    )

    # V4.2 新增：事业路线八字 2 真金信号（668例四关验证通过，留出集单调）
    hour_p = pillars_list[3] if len(pillars_list) > 3 else {}
    hour_known_flag = bool(hour_known) and not bool(hour_p.get('unknown')) and (3 in active_indices)
    hour_gan_ss = hour_p.get('shi_shen_gan', '') if hour_known_flag else ''
    hour_zhi_main_ss = (
        hour_p['cang_gan_list'][0]['shi_shen']
        if (hour_known_flag and hour_p.get('cang_gan_list'))
        else ''
    )
    shishang_cai_ss = SHI_SHANG_SS | CAI_SS
    guanyin_ss = GUAN_SHA_SS | YIN_XIAO_SS
    hour_shishang_cai = bool(
        hour_known_flag and hour_gan_ss in shishang_cai_ss and hour_zhi_main_ss in shishang_cai_ss
    )
    day_zhi_guanyin = bool(day_zhi_main_ss in guanyin_ss)

    # V5.1 新增：婚期跨系统真金（18-42岁流年干支/本气透男财女官：475例O/E=1.33x, z=+5.67, p<10^-7；含藏干1.18x）
    spouse_wx = cai_wx if gender == '男' else guan_wx
    marriage_spouse_tou_years = []
    marriage_spouse_tou_cang_years = []
    spouse_tou_lookup: Dict[int, Tuple[bool, bool]] = {}
    seen_spouse_years = set()
    for step in da_yun_steps:
        for ln in step.get('liu_nian', []):
            age_ln = ln['age']
            yr_ln = ln['year']
            if not (18 <= age_ln <= 42) or yr_ln in seen_spouse_years:
                continue
            seen_spouse_years.add(yr_ln)
            g_ln, z_ln = ln['gan'], ln['zhi']
            g_wx = ln.get('gan_wx') or get_wu_xing(g_ln)
            z_wx = ln.get('zhi_wx') or get_wu_xing(z_ln)
            z_hide = ln.get('zhi_hide_gan') or []
            z_benqi_wx = z_hide[0]['wx'] if z_hide else z_wx
            gss_ln = ln['gan_shi_shen']
            zss_ln = ln['zhi_shi_shen']
            tou_gan = (g_wx == spouse_wx)
            tou_zhi_benqi = (z_wx == spouse_wx or z_benqi_wx == spouse_wx)
            ln_spouse_tou_benqi = bool(tou_gan or tou_zhi_benqi)
            cang_hits = [cg for cg in z_hide if cg.get('wx') == spouse_wx]
            ln_spouse_tou_cang = bool(ln_spouse_tou_benqi or cang_hits)
            spouse_tou_lookup[yr_ln] = (ln_spouse_tou_benqi, ln_spouse_tou_cang)
            if ln_spouse_tou_benqi:
                parts = []
                if tou_gan:
                    parts.append(f"透{g_ln}{g_wx}({gss_ln})")
                if tou_zhi_benqi:
                    parts.append(f"支{z_ln}{z_wx}本气({zss_ln})")
                hit_desc = '+'.join(parts)
                item = {
                    'year': yr_ln,
                    'age': age_ln,
                    'gan_zhi': ln['gan_zhi'],
                    'gan': g_ln,
                    'zhi': z_ln,
                    'gan_wx': g_wx,
                    'zhi_wx': z_wx,
                    'gan_ss': gss_ln,
                    'zhi_ss': zss_ln,
                    'ln_spouse_tou_benqi': True,
                    'ln_spouse_tou_cang': True,
                    'hit_desc': hit_desc,
                    'label': f"{yr_ln}{ln['gan_zhi']}({age_ln}岁:{hit_desc})",
                }
                marriage_spouse_tou_years.append(item)
                marriage_spouse_tou_cang_years.append(item)
            elif ln_spouse_tou_cang:
                cang_desc = '、'.join(f"{cg['gan']}({cg['role']}{cg['shi_shen']})" for cg in cang_hits)
                marriage_spouse_tou_cang_years.append({
                    'year': yr_ln,
                    'age': age_ln,
                    'gan_zhi': ln['gan_zhi'],
                    'gan': g_ln,
                    'zhi': z_ln,
                    'gan_wx': g_wx,
                    'zhi_wx': z_wx,
                    'gan_ss': gss_ln,
                    'zhi_ss': zss_ln,
                    'ln_spouse_tou_benqi': False,
                    'ln_spouse_tou_cang': True,
                    'hit_desc': f"藏{cang_desc}",
                    'label': f"{yr_ln}{ln['gan_zhi']}({age_ln}岁:藏{cang_desc})",
                })

    # V5.1 新增：丧亲应期八字双尺（73例置换：大运地支=父财墓/母印墓 RR=2.14x, p=0.0030；丧父×流年财墓 1.55x）
    father_tomb_zhi = WX_TOMB[cai_wx]
    mother_tomb_zhi = WX_TOMB[yin_wx]
    father_tomb_steps = []
    mother_tomb_steps = []
    parent_tomb_steps = []
    father_tomb_years = []
    seen_ft_years = set()
    for step in da_yun_steps:
        for ln in step.get('liu_nian', []):
            if 15 <= ln['age'] <= 78 and ln['zhi'] == father_tomb_zhi and ln['year'] not in seen_ft_years:
                seen_ft_years.add(ln['year'])
                father_tomb_years.append({
                    'year': ln['year'],
                    'age': ln['age'],
                    'gan_zhi': ln['gan_zhi'],
                    'label': f"{ln['year']}{ln['gan_zhi']}({ln['age']}岁)",
                })
        if step.get('is_childhood') or not step.get('gan_zhi'):
            continue
        if step['zhi'] == father_tomb_zhi:
            entry = {
                'role': '父(财墓)',
                'tomb_type': 'father',
                'star_wx': cai_wx,
                'tomb_zhi': father_tomb_zhi,
                'step_label': step['label'],
                'gan_zhi': step['gan_zhi'],
                'start_age': step['start_age'],
                'end_age': step['end_age'],
                'start_year': step['start_year'],
                'end_year': step['end_year'],
                'age_range': f"{step['start_age']}-{step['end_age']}岁",
                'year_range': f"{step['start_year']}-{step['end_year']}",
                'label': f"{step['label']} {step['gan_zhi']}({step['start_age']}-{step['end_age']}岁, {step['start_year']}-{step['end_year']})",
            }
            father_tomb_steps.append(entry)
            parent_tomb_steps.append(entry)
        elif step['zhi'] == mother_tomb_zhi:
            entry = {
                'role': '母(印墓)',
                'tomb_type': 'mother',
                'star_wx': yin_wx,
                'tomb_zhi': mother_tomb_zhi,
                'step_label': step['label'],
                'gan_zhi': step['gan_zhi'],
                'start_age': step['start_age'],
                'end_age': step['end_age'],
                'start_year': step['start_year'],
                'end_year': step['end_year'],
                'age_range': f"{step['start_age']}-{step['end_age']}岁",
                'year_range': f"{step['start_year']}-{step['end_year']}",
                'label': f"{step['label']} {step['gan_zhi']}({step['start_age']}-{step['end_age']}岁, {step['start_year']}-{step['end_year']})",
            }
            mother_tomb_steps.append(entry)
            parent_tomb_steps.append(entry)
    parent_tomb_dayun = {
        'father_wx': cai_wx,
        'father_tomb_zhi': father_tomb_zhi,
        'mother_wx': yin_wx,
        'mother_tomb_zhi': mother_tomb_zhi,
        'father_steps': father_tomb_steps,
        'mother_steps': mother_tomb_steps,
        'steps': parent_tomb_steps,
        'father_tomb_years': father_tomb_years,
        'guardrail': '仅作父母应期择时与分父/分母标尺，严禁单凭此条断定父母必然出事或恐吓命主，须结合紫微父母/兄弟宫及人盘流福发忌宫综合判断',
    }

    # 3. 大运与流年 V2 去噪精准应期信号链（剔除弱余气噪音，683例高倍率实证）
    buque_map = {
        '财星': CAI_SS,
        '官杀': GUAN_SHA_SS,
        '印星': YIN_XIAO_SS,
        '食伤': SHI_SHANG_SS,
    }
    chart_cai_ku_zhis = {p['zhi'] for p in pillars_list if p['zhi'] in target_cai_kus}
    sanhe_groups = [g for g, _ in ZHI_SAN_HE]

    def _eval_gz_signals(gan: str, zhi: str, gan_ss: str, zhi_hide: List[Dict[str, Any]]) -> Dict[str, List[str]]:
        mar_sigs: List[str] = []
        div_sigs: List[str] = []
        ill_sigs: List[str] = []
        car_sigs: List[str] = []

        # V2 关键修复：仅认天干透出 + 地支本气，彻底剔除弱余气噪音！
        zhi_main_ss = zhi_hide[0]['shi_shen'] if zhi_hide else ''
        spouse_in_gan = gan_ss in spouse_ss
        spouse_in_zhi_benqi = zhi_main_ss in spouse_ss
        spouse_strong = spouse_in_gan or spouse_in_zhi_benqi

        pair_d = frozenset((zhi, day_zhi))
        pair_y = frozenset((zhi, year_zhi))
        is_chong_d = pair_d in ZHI_LIU_CHONG
        is_he_d = pair_d in ZHI_LIU_HE
        is_hai_d = pair_d in ZHI_LIU_HAI
        is_fuyin_d = (zhi == day_zhi)
        is_sanhe_d = any(zhi != day_zhi and zhi in g and day_zhi in g for g in sanhe_groups)
        day_palace_moves = is_chong_d or is_he_d or is_fuyin_d or is_sanhe_d

        # 结婚信号（V2 去噪梯度：1.39x > 1.35x > 1.33x > 1.30x > 1.13x）
        if spouse_in_gan and frozenset((gan, day_gan)) in GAN_WU_HE:
            mar_sigs.append(f'★{spouse_label}透干合日主(1.35x)')
        if spouse_strong and day_palace_moves:
            mar_sigs.append('★星现(透/本气)+夫妻宫动(1.39x)')
        elif spouse_in_gan:
            mar_sigs.append(f'{spouse_label}透干(1.30x)')
        elif spouse_in_zhi_benqi:
            mar_sigs.append(f'{spouse_label}坐支本气(1.33x)')
        if is_he_d and not (spouse_strong and day_palace_moves):
            mar_sigs.append(f'日支六合{day_zhi}{zhi}(1.13x利婚/0.86x抑离)')
        elif is_fuyin_d and not (spouse_strong and day_palace_moves):
            mar_sigs.append(f'伏吟日支{day_zhi}(1.13x婚/0.82x抑离)')

        # 离婚 / 震荡 / 破财信号（n=321 离 / n=98 破财）
        if is_chong_d and _is_gan_ke(gan, day_gan):
            div_sigs.append('🔥天克地冲日柱反吟(1.68x离)')
            ill_sigs.append('🔥天克地冲日柱反吟(1.62x灾)')
        elif is_chong_d:
            div_sigs.append(f'冲日支{day_zhi}{zhi}(1.38x离/1.28x动)')
            ill_sigs.append(f'冲日支{day_zhi}{zhi}(1.62x灾)')
        if is_hai_d:
            div_sigs.append(f'穿害日支{day_zhi}{zhi}(1.08x离)')
            ill_sigs.append(f'穿害日支{day_zhi}{zhi}(1.73x灾/1.22x防亏)')

        # 女伤官/男比劫透干（离婚辅助 1.06x）
        if gender == '女' and gan_ss in SHI_SHANG_SS:
            div_sigs.append(f'{gan_ss}透干(女情震)')
        elif gender == '男' and gan_ss in BI_JIE_SS:
            div_sigs.append(f'{gan_ss}透干(竞争/情震)')

        # 长辈 / 根基位（年支）
        if pair_y in ZHI_LIU_CHONG:
            if _is_gan_ke(gan, year_gan):
                ill_sigs.append('天克地冲年柱(长辈/根基大关)')
            else:
                ill_sigs.append(f'冲年支{year_zhi}{zhi}(1.12x长辈/变动)')

        # V2 发财 vs 破财分化：冲开财库压倒性主发财跳档(1.39x)，比劫旺主防破财(1.22x)
        for ku_z in chart_cai_ku_zhis:
            if KU_CHONG.get(ku_z) == zhi:
                car_sigs.append(f'★冲开财库{ku_z}(1.39x发财/买房/跳档)')
                break
        if gan_ss in BI_JIE_SS and zhi_main_ss in BI_JIE_SS:
            car_sigs.append('⚠️比劫旺透通根(1.22x防破财亏损)')
        elif is_hai_d and (gan_ss in BI_JIE_SS or zhi_main_ss in BI_JIE_SS):
            car_sigs.append('⚠️穿日支+比劫(防破财/被骗)')

        # 盲派补缺到场
        for m_name in missing_ten_gods:
            t_set = buque_map[m_name]
            if gan_ss in t_set or zhi_main_ss in t_set:
                car_sigs.append(f'补缺[{m_name}]')

        return {
            'marriage': mar_sigs,
            'divorce': div_sigs,
            'illness': ill_sigs,
            'career': car_sigs,
        }

    dayun_signals = []
    for step in da_yun_steps:
        if step.get('is_childhood') or not step.get('gan_zhi'):
            continue
        if step['start_age'] > 78:
            continue
        dy_sigs = _eval_gz_signals(
            step['gan'], step['zhi'], step['gan_shi_shen'], step.get('zhi_hide_gan', [])
        )
        key_years = []
        for ln in step.get('liu_nian', []):
            if ln['age'] < 15 or ln['age'] > 78:
                continue
            ln_sigs = _eval_gz_signals(
                ln['gan'], ln['zhi'], ln['gan_shi_shen'], ln.get('zhi_hide_gan', [])
            )
            tags = []
            if ln_sigs['marriage']:
                tags.append('婚:' + '+'.join(ln_sigs['marriage'][:2]))
            if ln_sigs['divorce']:
                tags.append('离:' + '+'.join(ln_sigs['divorce'][:2]))
            if ln_sigs['illness']:
                # 避免与离重复写同一个冲日支，只在额外含年柱或高危穿害时单列
                extra_ill = [s for s in ln_sigs['illness'] if ('年' in s or '穿害' in s or '反吟' in s)]
                if extra_ill:
                    tags.append('灾/长辈:' + '+'.join(extra_ill[:2]))
            if ln_sigs['career']:
                tags.append('业财:' + '+'.join(ln_sigs['career'][:2]))
            if tags:
                st_benqi, st_cang = spouse_tou_lookup.get(ln['year'], (False, False))
                key_years.append({
                    'year': ln['year'],
                    'age': ln['age'],
                    'gan_zhi': ln['gan_zhi'],
                    'gan_ss': ln['gan_shi_shen'],
                    'zhi_ss': ln['zhi_shi_shen'],
                    'ln_spouse_tou_benqi': st_benqi,
                    'ln_spouse_tou_cang': st_cang,
                    'summary': ' | '.join(tags),
                })

        dy_tags = []
        for cat, lbl in (('marriage', '婚'), ('divorce', '震'), ('career', '业财')):
            if dy_sigs[cat]:
                dy_tags.append(f"{lbl}:{'+'.join(dy_sigs[cat][:2])}")

        dayun_signals.append({
            'label': step['label'],
            'gan_zhi': step['gan_zhi'],
            'age_range': f"{step['start_age']}-{step['end_age']}岁",
            'year_range': f"{step['start_year']}-{step['end_year']}",
            'gan_zhi_ss': f"{step['gan_shi_shen']}/{step['zhi_shi_shen']}",
            'dayun_tags': '；'.join(dy_tags) if dy_tags else '平稳过渡',
            'key_years': key_years,
        })

    # V3 新增：贝叶斯双引擎 Top 5 结婚年排序（5折CV实证 Top1=15.7% / Top2=27.3%，第3轮盲测 66.7%！）
    import math as _math
    # 分性别平滑适婚年龄中心（男26.5岁，女25.0岁，基于673例样本分布）
    _peak_age = 26.5 if gender == '男' else 25.0
    _sigma_age = 4.2
    bayes_mar_cands = []
    early_mar_cands = []
    late_mar_cands = []
    for step in da_yun_steps:
        for ln in step.get('liu_nian', []):
            age_ln = ln['age']
            if not (19 <= age_ln <= 38):
                continue
            g_ln, z_ln = ln['gan'], ln['zhi']
            gss_ln = ln['gan_shi_shen']
            zss_ln = ln['zhi_shi_shen']
            sp_g = gss_ln in spouse_ss
            sp_z = zss_ln in spouse_ss
            he_g = sp_g and (frozenset((g_ln, day_gan)) in GAN_WU_HE)
            pair_d = frozenset((z_ln, day_zhi))
            he_d = pair_d in ZHI_LIU_HE
            ch_d = pair_d in ZHI_LIU_CHONG
            fy_d = (z_ln == day_zhi)
            sh_d = any(z_ln != day_zhi and z_ln in grp and day_zhi in grp for grp in sanhe_groups)
            d_mv = he_d or ch_d or fy_d or sh_d
            ms = 0.0
            tags = []
            if he_g:
                ms += _math.log(1.39); tags.append('配透合日')
            if (sp_g or sp_z) and d_mv:
                ms += _math.log(1.32); tags.append('星+宫动')
            elif sp_z:
                ms += _math.log(1.31); tags.append('配本气')
            elif sp_g:
                ms += _math.log(1.31); tags.append('配透干')
            if he_d and not ((sp_g or sp_z) and d_mv):
                ms += _math.log(1.16); tags.append('六合日')
            if fy_d and not ((sp_g or sp_z) and d_mv):
                ms += _math.log(1.17); tags.append('伏吟日')
            age_lp = -((age_ln - _peak_age) ** 2) / (2.0 * (_sigma_age ** 2))
            sc = age_lp + 0.65 * ms
            tag_str = '+'.join(tags) if tags else '适婚峰'
            bayes_mar_cands.append((sc, ln['year'], age_ln, ln['gan_zhi'], tag_str))
            if ms > 0:
                if 19 <= age_ln <= 23:
                    early_mar_cands.append((round(ms, 9), -abs(age_ln - 22), ln['year'], age_ln, ln['gan_zhi'], tag_str))
                elif 29 <= age_ln <= 36:
                    late_mar_cands.append((round(ms, 9), -abs(age_ln - 31), ln['year'], age_ln, ln['gan_zhi'], tag_str))
    bayes_mar_cands.sort(reverse=True)
    bayes_top5_marriage = [
        f"{yr}{gz}({age}岁:{tg})" for _, yr, age, gz, tg in bayes_mar_cands[:5]
    ]
    early_mar_cands.sort(reverse=True)
    early_marriage_top1 = (
        f"{early_mar_cands[0][2]}{early_mar_cands[0][4]}({early_mar_cands[0][3]}岁:{early_mar_cands[0][5]})"
        if early_mar_cands else None
    )
    late_mar_cands.sort(reverse=True)
    late_marriage_top1 = (
        f"{late_mar_cands[0][2]}{late_mar_cands[0][4]}({late_mar_cands[0][3]}岁:{late_mar_cands[0][5]})"
        if late_mar_cands else None
    )

    return {
        'engine_version': 'V5.1',
        'strength': strength,
        'help_pct': help_pct,
        'drain_pct': drain_pct,
        'de_ling': de_ling,
        'benqi_roots': benqi_roots,
        'yuqi_roots': yuqi_roots,
        'yin_roots': yin_roots,
        'tou_bi_yin': tou_bi_yin,
        'cong_gate': cong_gate,
        'cai_duo_shen_ruo': cai_duo_shen_ruo,
        'shishang_shengcai_3': shishang_shengcai_3,
        'shishang_tou_or_ling': shishang_tou_or_ling,
        'yin_tou_gan': yin_tou_gan,
        'guanyin_both_tou': guanyin_both_tou,
        'guan_ming_cnt': guan_ming_cnt,
        'yin_ming_cnt': yin_ming_cnt,
        'guanyin_cadre_signal': guanyin_cadre_signal,
        'female_sw_sg_nocai': female_sw_sg_nocai,
        'male_jiecai_bijie_note': male_jiecai_bijie_note,
        'spouse_wx': spouse_wx,
        'marriage_spouse_tou_years': marriage_spouse_tou_years,
        'marriage_spouse_tou_cang_years': marriage_spouse_tou_cang_years,
        'parent_tomb_dayun': parent_tomb_dayun,
        'hour_known': hour_known_flag,
        'hour_shishang_cai': hour_shishang_cai,
        'day_zhi_guanyin': day_zhi_guanyin,
        'dy24_40_fuyin': dy24_40_fuyin,
        'dy24_40_fuyin_steps': dy24_40_fuyin_steps,
        'dy24_40_fuyin_unentered': dy24_40_fuyin_unentered,
        'dy24_40_hai': dy24_40_hai,
        'dy24_40_chong': dy24_40_chong,
        'bayes_top5_marriage': bayes_top5_marriage,
        'early_marriage_top1': early_marriage_top1,
        'late_marriage_top1': late_marriage_top1,
        'cai_ku_positions': cai_ku_positions,
        'cai_ku_chong_triggers': [KU_CHONG[z] for z in sorted(chart_cai_ku_zhis)],
        'missing_ten_gods': missing_ten_gods,
        'spouse_label': spouse_label,
        'spouse_positions': spouse_positions,
        'day_zhi_main_ss': day_zhi_main_ss,
        'day_zhi_rels': day_zhi_rels,
        'xiyong_hint': xiyong_hint,
        'dayun_signals': dayun_signals,
    }


def format_bazi_ai_digest(chart: Dict[str, Any]) -> str:
    """将精密八字 V5.1 确定性预计算结果格式化为紧凑、去噪、零歧义的 AI 合参摘要。"""
    ba = chart.get('bazi_analysis')
    if not ba:
        return ''
    gender = chart.get('性别', '男')
    hour_known = (chart.get('hour_known', True) is not False) and (ba.get('hour_known', True) is not False)
    lines = ['【精密八字 V5.1 严苛打假实证预计算（全项过控混杂+Bootstrap 95%CI · 零伪信号）】']
    if not hour_known:
        lines.append(
            '- ⚠️ 时辰未提供说明: 时柱、命宫、身宫均标记为不确定（绝不可按占位时刻推演时柱）；'
            '以下原局旺衰/喜用/缺星仅基于年月日三柱粗估，若实为23点后晚子时，日柱可能顺延一日。'
        )
    roots_str = '、'.join(ba['benqi_roots']) if ba['benqi_roots'] else '无本气根'
    yuqi_str = '、'.join(ba['yuqi_roots']) if ba['yuqi_roots'] else '无'
    strength_suffix = '（仅前三柱估算，缺时柱不可定论）' if not hour_known else ''
    lines.append(
        f"- 旺衰与根气: {ba['strength']}{strength_suffix}（帮扶{ba['help_pct']}% vs 克泄耗{ba['drain_pct']}% | "
        f"{'得令' if ba['de_ling'] else '失令'} | 本气根:[{roots_str}] | 余气根:[{yuqi_str}]）"
    )
    lines.append(f"- 喜用神参考: {ba['xiyong_hint']}")

    flags = []
    if ba['cong_gate']:
        flags.append('⚠️假从/真从反例闸门已触发（严禁机械断财多身弱必穷）')
    if ba['cai_duo_shen_ruo']:
        flags.append(
            '⚠️真·财多身弱/失令少印无本气根（弱预警：负债15.6% vs 7.9%, p=0.154，仅防盲目高杠杆，绝非必负债；且668例0/46(0.0%,p=0.0096)上小富+，可硬排除高档(小富及以上)）'
        )
    if ba['shishang_shengcai_3']:
        flags.append(
            '✅食伤生财+家里有财+日主有根三条件齐备（控性别+年代小富+率12.3% vs 5.6%, p=0.006；提上限但主体仍可为小康专业岗；且兼具防负债护盾(负债4.0% vs 9.8%,留出-10.4%)）'
        )
    if ba.get('guanyin_both_tou'):
        flags.append('🏆官印双透天干（控性别+年代后小富率-8.3%, p=0.0086！清贫稳薪难大富）')
    elif ba.get('yin_tou_gan'):
        flags.append('🏆印星透天干（控性别+年代后小富率-7.8%, p=0.0012！偏稳健难暴富）')
    else:
        flags.append('💰不透印星（小富+基础13.2%，财食直接做功潜力大）')
    if ba['cai_ku_positions']:
        flags.append(
            f"财库在[{'、'.join(ba['cai_ku_positions'])}]（逢[{'/'.join(ba['cai_ku_chong_triggers'])}]年冲开=1.39x发财/买房/跳档）"
        )
    if ba['missing_ten_gods']:
        flags.append(f"盲派原局明缺:[{'、'.join(ba['missing_ten_gods'])}]（逢大运流年补缺易应事）")
    if flags:
        lines.append('- 业财格局 V5.1 真金信号: ' + '；'.join(flags))

    pillars_for_digest = chart.get('pillars_list') or []
    hour_p = pillars_for_digest[3] if len(pillars_for_digest) >= 4 else {}
    if not hour_known or hour_p.get('unknown'):
        h_career_str = '时柱食伤财[门户自主](不确定，时辰未提供，未参与判定)'
    else:
        hour_gz_str = hour_p.get('pillar', '')
        hour_gan_ss = hour_p.get('shi_shen_gan', '')
        hour_zhi_ss = hour_p['cang_gan_list'][0]['shi_shen'] if hour_p.get('cang_gan_list') else ''
        h_career_str = (
            f"时柱食伤财[门户自主](-1, 触发:{hour_gz_str}={hour_gan_ss}/{hour_zhi_ss}, 稳岗-15.7%/留出-14.6%, 铁饭碗vs经商-20.6%/留出-18.4%)"
            if ba.get('hour_shishang_cai')
            else f"时柱食伤财[门户自主](0, 未触发:{hour_gz_str}={hour_gan_ss}/{hour_zhi_ss})"
        )
    d_career_str = (
        f"日支坐官杀或印(+1, 触发:日支本气={ba['day_zhi_main_ss']}, 稳岗+9.8%/留出+4.4%)"
        if ba.get('day_zhi_guanyin')
        else f"日支坐官杀或印(0, 未触发:日支本气={ba['day_zhi_main_ss']})"
    )
    lines.append(f'- 事业路线 V5.1 真金信号: {h_career_str}；{d_career_str}')
    if ba.get('guanyin_cadre_signal'):
        lines.append(
            f"- 现代干部提拔 2×2 硬判据(V5.1 · 7字本气官杀={ba.get('guan_ming_cnt', 0)}/印={ba.get('yin_ming_cnt', 0)}): "
            f"{ba['guanyin_cadre_signal']}"
        )

    sp_pos = '、'.join(ba['spouse_positions']) if ba['spouse_positions'] else '原局明字不显（待岁运透出引动）'
    dz_rel = '、'.join(ba['day_zhi_rels']) if ba['day_zhi_rels'] else '原局无刑冲穿合'
    mar_v5 = []
    if gender == '女' and ba.get('dy24_40_fuyin'):
        fy_steps = ba.get('dy24_40_fuyin_steps') or []
        if ba.get('dy24_40_fuyin_unentered') and fy_steps:
            fy_lbls = [f"{s['label']}({s['start_year']}年起)" for s in fy_steps]
            mar_v5.append(
                f"✅女24-40岁大运伏吟日支[{'、'.join(fy_lbls)}](控年代+真CD后+12.6%, p=0.042)"
                f"[尚未入运：未来该步大运高危，不可据此断当下已离]"
            )
        else:
            mar_v5.append(f"✅女24-40岁大运伏吟日支[{'、'.join(ba['dy24_40_fuyin'])}](控年代+真CD后+12.6%, p=0.042)")
    if gender == '女' and ba.get('female_sw_sg_nocai'):
        mar_v5.append(ba['female_sw_sg_nocai'])
    if gender == '男' and ba.get('male_jiecai_bijie_note'):
        mar_v5.append(f"月令劫财+日坐比劫{ba['male_jiecai_bijie_note']}")
    if ba.get('dy24_40_chong'):
        mar_v5.append(f"24-40岁大运冲日支[{'、'.join(ba['dy24_40_chong'])}]")
    lines.append(
        f"- 婚姻与大运 V5.1: {ba['spouse_label']}落[{sp_pos}] | 日支本气[{ba['day_zhi_main_ss']}] | 日支关系:[{dz_rel}]"
        + (f" | {'；'.join(mar_v5)}" if mar_v5 else '')
    )

    spouse_tou_list = ba.get('marriage_spouse_tou_years') or []
    spouse_tou_str = ' | '.join(x['label'] for x in spouse_tou_list) if spouse_tou_list else '18-42岁无干支/本气透出年'
    lines.append(
        f"- 婚期跨系统真金(V5.1 · 18-42岁流年干支/本气透{ba['spouse_label']}[{ba.get('spouse_wx', '')}行], "
        f"475例控年龄O/E=1.33x z=+5.67 p<10⁻⁷, 发现1.33x/留出1.34x; 含藏干1.18x; 叠紫微生年异性AB本对线标★双盘婚期共振1.52x): "
        f"{spouse_tou_str}"
    )

    ptd = ba.get('parent_tomb_dayun') or {}
    if ptd:
        f_steps_str = '、'.join(x['label'] for x in ptd.get('father_steps') or []) or '排盘大运内无直接踩父财墓大运'
        m_steps_str = '、'.join(x['label'] for x in ptd.get('mother_steps') or []) or '排盘大运内无直接踩母印墓大运'
        f_ln_str = '、'.join(x['label'] for x in ptd.get('father_tomb_years') or []) or '无'
        lines.append(
            f"- 丧亲应期八字双尺(V5.1 · 73例置换大运星墓2.14x p=0.0030, 丧父1.93x/丧母2.52x): "
            f"父财墓({ptd.get('father_wx', '')}→{ptd.get('father_tomb_zhi', '')})大运:[{f_steps_str}]"
            f"（丧父×流年踩父财墓{ptd.get('father_tomb_zhi', '')}年 1.55x 参考: {f_ln_str}）；"
            f"母印墓({ptd.get('mother_wx', '')}→{ptd.get('mother_tomb_zhi', '')})大运:[{m_steps_str}]"
        )
        lines.append(f"  * 伦理与定位护栏: {ptd.get('guardrail', '')}")

    if ba.get('bayes_top5_marriage'):
        lines.append(f"- 【V5.1 贝叶斯双引擎 Top5 结婚年（叠紫微三盘星分男女/★双盘婚期共振/★3盘生D与二四为肩排雷，用于收窄前3-5个高概率候选年，不夸大铁锁唯一年）】: {' | '.join(ba['bayes_top5_marriage'])}")
        early_str = ba.get('early_marriage_top1') or '无强信号'
        late_str = ba.get('late_marriage_top1') or '无强信号'
        lines.append(f"  * 分段纯信号参考（不受25岁先验压制）: 早婚窗(19-23岁): {early_str} | 晚婚窗(29-36岁): {late_str}")

    lines.append('- 大运与 V5.1 去噪锁年触发链（15~78岁，与紫微三盘候选年取交集）:')
    for dy in ba['dayun_signals']:
        lines.append(f"  * {dy['label']} {dy['gan_zhi']}({dy['age_range']}, {dy['year_range']}, {dy['gan_zhi_ss']}) — 运势标记:{dy['dayun_tags']}")
        for ky in dy['key_years']:
            lines.append(f"      - {ky['year']}{ky['gan_zhi']}({ky['age']}岁, {ky['gan_ss']}/{ky['zhi_ss']}): {ky['summary']}")

    return '\n'.join(lines)


# ===================================================================
# 工具函数
# ===================================================================

def get_wu_xing(char: str) -> str:
    return LunarUtil.WU_XING_GAN.get(char) or LunarUtil.WU_XING_ZHI.get(char, '')


def get_shi_shen(day_gan: str, target_gan: str) -> str:
    if not day_gan or not target_gan:
        return ''
    return LunarUtil.SHI_SHEN.get(f'{day_gan}{target_gan}', '')


def get_chang_sheng(gan: str, zhi: str) -> str:
    """按 6tail/lunar-python 内置规则计算指定天干在指定地支的十二长生。"""
    if gan not in CHANG_SHENG_OFFSET or zhi not in ZHI_LIST:
        return ''
    gan_idx = GAN_LIST.index(gan)
    zhi_idx = ZHI_LIST.index(zhi)
    offset = CHANG_SHENG_OFFSET[gan]
    idx = (offset + (zhi_idx if gan_idx % 2 == 0 else -zhi_idx)) % 12
    return EightChar.CHANG_SHENG[idx]


def get_nayin(gan_zhi: str) -> str:
    return LunarUtil.NAYIN.get(gan_zhi, '')


def get_leap_month(year: int) -> int:
    """查询某农历年的闰月月份（0 表示无闰月）。"""
    return LunarYear.fromYear(year).getLeapMonth()


def _split_gan_zhi_detail(gan_zhi: str, day_gan: str) -> Dict[str, Any]:
    """解析任意一组干支（用于大运、小运、流年、流月）。"""
    if not gan_zhi or len(gan_zhi) < 2:
        return {
            'gan_zhi': '',
            'gan': '',
            'zhi': '',
            'gan_wx': '',
            'zhi_wx': '',
            'gan_shi_shen': '',
            'zhi_shi_shen': '',
            'zhi_hide_gan': [],
            'chang_sheng': '',
            'nayin': '',
        }
    gan, zhi = gan_zhi[0], gan_zhi[1]
    hide_list = list(LunarUtil.ZHI_HIDE_GAN.get(zhi, []))
    hide_detail = [
        {
            'gan': hg,
            'wx': get_wu_xing(hg),
            'role': HIDE_GAN_ROLES[i] if i < len(HIDE_GAN_ROLES) else '余气',
            'shi_shen': get_shi_shen(day_gan, hg),
        }
        for i, hg in enumerate(hide_list)
    ]
    return {
        'gan_zhi': gan_zhi,
        'gan': gan,
        'zhi': zhi,
        'gan_wx': get_wu_xing(gan),
        'zhi_wx': get_wu_xing(zhi),
        'gan_shi_shen': get_shi_shen(day_gan, gan),
        'zhi_shi_shen': hide_detail[0]['shi_shen'] if hide_detail else '',
        'zhi_hide_gan': hide_detail,
        'chang_sheng': get_chang_sheng(day_gan, zhi),
        'nayin': get_nayin(gan_zhi),
    }


def compute_liuyue_for_year(year: int, day_gan: str, year_gan_zhi: str = '') -> List[Dict[str, Any]]:
    """
    按 6tail/lunar-python 原生五虎遁算法计算指定公历年份的十二流月干支与十神，
    结构与 pa_pan(..., include_liuyue=True) 中的 liu_yue 字段 100% 一致。
    """
    if day_gan not in GAN_LIST:
        raise ValueError(f'无效的日干：{day_gan}')
    yr = int(year)
    if yr < 1800 or yr > 2200:
        raise ValueError(f'流年年份超出有效范围：{yr}')

    gz = year_gan_zhi.strip() if year_gan_zhi else ''
    if not gz or gz[0] not in GAN_LIST:
        gz = LunarUtil.JIA_ZI[(yr - 4) % 60]
    year_gan = gz[0]

    offset = 0
    if year_gan in ('甲', '己'):
        offset = 2
    elif year_gan in ('乙', '庚'):
        offset = 4
    elif year_gan in ('丙', '辛'):
        offset = 6
    elif year_gan in ('丁', '壬'):
        offset = 8

    liu_yue_list: List[Dict[str, Any]] = []
    for i in range(12):
        gan = LunarUtil.GAN[(i + offset) % 10 + 1]
        zhi = LunarUtil.ZHI[(i + LunarUtil.BASE_MONTH_ZHI_INDEX) % 12 + 1]
        ly_detail = _split_gan_zhi_detail(gan + zhi, day_gan)
        liu_yue_list.append({
            'index': i,
            'month_cn': f'{LunarUtil.MONTH[i + 1]}月',
            **ly_detail,
        })
    return liu_yue_list


def _analyze_wuxing(pillars_list: List[Dict[str, Any]]) -> Dict[str, Any]:
    """统计本命四柱的五行数量（明字8字；时辰未提供时仅计前三柱）与含藏干加权分布。"""
    raw_counts = {wx: 0 for wx in WU_XING_ORDER}
    weighted = {wx: 0.0 for wx in WU_XING_ORDER}

    for idx, p in enumerate(pillars_list):
        if p.get('unknown') or p.get('gan_wx') not in raw_counts or p.get('zhi_wx') not in raw_counts:
            continue
        # 明字统计（天干 + 地支）
        raw_counts[p['gan_wx']] += 1
        raw_counts[p['zhi_wx']] += 1

        # 能量权重参考：天干 1.0；月令地支加权 1.5（得令气重），其余地支 1.0，按藏干比例分摊
        weighted[p['gan_wx']] += 1.0
        zhi_factor = 1.5 if idx == 1 else 1.0
        cang = p['cang_gan_list']
        weights = HIDE_GAN_WEIGHTS.get(len(cang), [1.0 / max(len(cang), 1)] * len(cang))
        for item, w in zip(cang, weights):
            if item.get('wx') in weighted:
                weighted[item['wx']] += zhi_factor * w

    total_weight = sum(weighted.values()) or 1.0
    items = []
    for wx in WU_XING_ORDER:
        score = round(weighted[wx], 2)
        pct = round(weighted[wx] / total_weight * 100, 1)
        items.append({
            'element': wx,
            'count': raw_counts[wx],
            'score': score,
            'percent': pct,
        })

    missing = [wx for wx in WU_XING_ORDER if raw_counts[wx] == 0]
    strongest = max(items, key=lambda x: x['score'])['element']
    weakest = min(items, key=lambda x: x['score'])['element']

    return {
        'items': items,
        'missing': missing,
        'strongest': strongest,
        'weakest': weakest,
    }


def _analyze_relations(pillars_list: List[Dict[str, Any]]) -> Dict[str, List[str]]:
    """分析四柱天干五合、地支六合/六冲/三合/三会/相刑/相害（自动跳过未知时柱）。"""
    names = ['年', '月', '日', '时']
    active_idx = [
        i for i, p in enumerate(pillars_list)
        if not p.get('unknown') and p.get('gan') in GAN_YIN_YANG and p.get('zhi') in ZHI_YIN_YANG
    ]
    gans = [p['gan'] for p in pillars_list]
    zhis = [p['zhi'] for p in pillars_list]

    gan_rels: List[str] = []
    zhi_he: List[str] = []
    zhi_chong: List[str] = []
    zhi_xing_hai: List[str] = []

    seen = set()

    # 天干五合
    for pos_a in range(len(active_idx)):
        i = active_idx[pos_a]
        for pos_b in range(pos_a + 1, len(active_idx)):
            j = active_idx[pos_b]
            pair = frozenset((gans[i], gans[j]))
            if pair in GAN_WU_HE:
                label = f'{names[i]}{names[j]} · {GAN_WU_HE[pair]}'
                if label not in seen:
                    seen.add(label)
                    gan_rels.append(label)

    # 地支三合、三会
    zhi_set = {zhis[i] for i in active_idx}
    for group, desc in ZHI_SAN_HE:
        if group.issubset(zhi_set):
            zhi_he.append(desc)
    for group, desc in ZHI_SAN_HUI:
        if group.issubset(zhi_set):
            zhi_he.append(desc)

    # 地支两两关系
    for pos_a in range(len(active_idx)):
        i = active_idx[pos_a]
        for pos_b in range(pos_a + 1, len(active_idx)):
            j = active_idx[pos_b]
            z1, z2 = zhis[i], zhis[j]
            pos = f'{names[i]}{names[j]}'
            pair = frozenset((z1, z2))
            if z1 == z2 and z1 in ZHI_ZI_XING:
                zhi_xing_hai.append(f'{pos} · {z1}{z2}自刑')
            if pair in ZHI_LIU_HE:
                zhi_he.append(f'{pos} · {ZHI_LIU_HE[pair]}')
            if pair in ZHI_LIU_CHONG:
                zhi_chong.append(f'{pos} · {ZHI_LIU_CHONG[pair]}')
            if pair in ZHI_LIU_HAI:
                zhi_xing_hai.append(f'{pos} · {ZHI_LIU_HAI[pair]}')
            if pair in ZHI_XING_PAIRS:
                zhi_xing_hai.append(f'{pos} · {ZHI_XING_PAIRS[pair]}')

    return {
        'gan_he': gan_rels,
        'zhi_he': zhi_he,
        'zhi_chong': zhi_chong,
        'zhi_xing_hai': zhi_xing_hai,
    }


# ===================================================================
# 主排盘函数（使用 6tail/lunar-python）
# ===================================================================

def _is_valid_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _translate_lunar_python_error(
    exc: Exception,
    *,
    is_lunar: bool,
    year: int,
    month: int,
    day: int,
    is_leap_month: bool = False,
) -> str:
    """将 lunar-python 抛出的英文日期/时间异常统一转译为清晰中文提示。"""
    msg = str(exc).strip()
    low = msg.lower()
    if any(k in low for k in ('wrong hour', 'wrong minute', 'wrong second')):
        return '出生时间无效：小时须在 0–23 之间，分钟与秒数须在 0–59 之间，请检查后重试'

    if is_lunar:
        m_days = re.search(r'only\s+(\d+)\s+days', low)
        leap_prefix = '闰' if is_leap_month else ''
        if m_days:
            max_days = m_days.group(1)
            return f'农历日期无效：{year}年{leap_prefix}{abs(month)}月只有{max_days}天，没有{day}日，请检查后重试'
        if 'wrong lunar year' in low or 'wrong month' in low:
            return f'农历日期无效：{year}年{leap_prefix}{abs(month)}月不存在，请检查月份、日期及闰月设置'
        if 'lunar day must' in low or 'wrong day' in low:
            return f'农历日期无效：日期 {day} 日无效，请检查月份、日期及闰月设置'
        if 'wrong year' in low:
            return f'农历日期无效：年份 {year} 超出支持范围，请检查后重试'
        return '农历日期无效：请检查月份、日期及闰月设置'

    if 'wrong solar year 1582 month 10' in low:
        return '公历日期无效：1582年10月5日至14日因格里高利历改历不存在，请检查后重试'
    if 'wrong month' in low:
        return f'公历日期无效：月份 {month} 无效，请输入 1–12 月'
    if 'wrong day' in low:
        if _is_valid_int(year) and _is_valid_int(month) and 1 <= month <= 12:
            if _is_valid_int(day) and day < 1:
                return f'公历日期无效：日期不能为 {day} 日，请输入 1 日及以上的有效日期'
            try:
                max_days = SolarUtil.getDaysOfMonth(year, month)
                return f'公历日期无效：{year}年{month}月没有{day}日（当月共{max_days}天），请检查后重试'
            except Exception:
                pass
        return f'公历日期无效：{year}年{month}月{day}日不存在，请检查后重试'
    if 'wrong year' in low:
        return f'公历日期无效：年份 {year} 超出支持范围，请检查后重试'
    return f'公历日期无效：{year}年{month}月{day}日不可排盘，请检查后重试'


def pa_pan(
    gender: str,
    year: int,
    month: int,
    day: int,
    hour: int = 0,
    minute: int = 0,
    second: int = 0,
    is_lunar: bool = False,
    lunar_month: int = 0,
    lunar_day: int = 0,
    is_leap_month: bool = False,
    sect: int = 2,
    yun_sect: int = 1,
    name: str = '',
    include_liuyue: bool = True,
    hour_known: bool = True,
) -> Dict[str, Any]:
    """
    执行八字排盘，返回结构化排盘数据（同时兼容旧版字段名与新版前端渲染字段）。
    当 hour_known=False 时，内部仅用 12:00 占位推导年月日柱与大运，绝不输出假时柱/假午时/假命宫/假身宫。
    """
    if gender not in ('男', '女'):
        raise ValueError('性别必须为「男」或「女」')

    if not _is_valid_int(year) or year < 1 or year > 9999:
        raise ValueError(f'年份无效：{year}，请输入 1–9999 之间的有效年份')

    eff_hour_known = bool(hour_known)
    calc_hour = 12 if not eff_hour_known else hour
    calc_minute = 0 if not eff_hour_known else minute
    calc_second = 0 if not eff_hour_known else second

    if not _is_valid_int(calc_hour) or not (0 <= calc_hour <= 23):
        raise ValueError(f'出生小时无效：{hour}，请输入 0–23 之间的整数')
    if not _is_valid_int(calc_minute) or not (0 <= calc_minute <= 59):
        raise ValueError(f'出生分钟无效：{minute}，请输入 0–59 之间的整数')
    if not _is_valid_int(calc_second) or not (0 <= calc_second <= 59):
        raise ValueError(f'出生秒数无效：{second}，请输入 0–59 之间的整数')

    if is_lunar:
        lm = lunar_month if lunar_month else month
        ld = lunar_day if lunar_day else day
        if not _is_valid_int(lm) or not (1 <= lm <= 12):
            raise ValueError(f'农历日期无效：月份 {lm} 无效，请输入 1–12 月并检查闰月设置')
        if not _is_valid_int(ld) or not (1 <= ld <= 30):
            raise ValueError(f'农历日期无效：日期 {ld} 日无效，农历每月为 1–29 或 1–30 日，请检查后重试')
        if is_leap_month:
            try:
                actual_leap = get_leap_month(year)
            except Exception as exc:
                raise ValueError(
                    _translate_lunar_python_error(
                        exc, is_lunar=True, year=year, month=lm, day=ld, is_leap_month=True
                    )
                ) from exc
            if actual_leap != abs(lm):
                if actual_leap == 0:
                    raise ValueError(f'农历 {year} 年没有闰月，请检查月份、日期及闰月设置')
                raise ValueError(f'农历 {year} 年的闰月是闰{actual_leap}月，不是闰{abs(lm)}月')
            lm = -abs(lm)
        try:
            lunar_year_obj = LunarYear.fromYear(year)
            lunar_month_obj = lunar_year_obj.getMonth(lm)
        except Exception as exc:
            raise ValueError(
                _translate_lunar_python_error(
                    exc, is_lunar=True, year=year, month=abs(lm), day=ld, is_leap_month=is_leap_month
                )
            ) from exc
        if lunar_month_obj is None:
            leap_prefix = '闰' if is_leap_month else ''
            raise ValueError(f'农历日期无效：{year}年{leap_prefix}{abs(lm)}月不存在，请检查月份、日期及闰月设置')
        max_ld = lunar_month_obj.getDayCount()
        if ld > max_ld:
            leap_prefix = '闰' if is_leap_month else ''
            raise ValueError(f'农历日期无效：{year}年{leap_prefix}{abs(lm)}月只有{max_ld}天，没有{ld}日，请检查后重试')
        try:
            lunar = Lunar.fromYmdHms(year, lm, ld, calc_hour, calc_minute, calc_second)
            solar = lunar.getSolar()
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(
                _translate_lunar_python_error(
                    exc, is_lunar=True, year=year, month=abs(lm), day=ld, is_leap_month=is_leap_month
                )
            ) from exc
    else:
        if not _is_valid_int(month) or not (1 <= month <= 12):
            raise ValueError(f'公历日期无效：月份 {month} 无效，请输入 1–12 月')
        if not _is_valid_int(day) or day < 1:
            raise ValueError(f'公历日期无效：日期不能为 {day} 日，请输入 1 日及以上的有效日期')
        if year == 1582 and month == 10 and 4 < day < 15:
            raise ValueError('公历日期无效：1582年10月5日至14日因格里高利历改历不存在，请检查后重试')
        max_day = SolarUtil.getDaysOfMonth(year, month)
        if day > max_day:
            raise ValueError(f'公历日期无效：{year}年{month}月没有{day}日（当月共{max_day}天），请检查后重试')
        try:
            solar = Solar.fromYmdHms(year, month, day, calc_hour, calc_minute, calc_second)
            lunar = solar.getLunar()
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(
                _translate_lunar_python_error(exc, is_lunar=False, year=year, month=month, day=day)
            ) from exc

    ec = lunar.getEightChar()
    ec.setSect(1 if sect == 1 else 2)

    day_gan = ec.getDayGan()
    day_zhi = ec.getDayZhi()
    gender_code = 1 if gender == '男' else 0
    zao_label = '乾造' if gender == '男' else '坤造'
    day_master_role = '元男' if gender == '男' else '元女'

    # 构建四柱完整信息
    pillar_specs = [
        (
            '年柱', 'year',
            ec.getYearGan(), ec.getYearZhi(), ec.getYear(),
            ec.getYearShiShenGan(), ec.getYearHideGan(), ec.getYearShiShenZhi(),
            ec.getYearDiShi(), ec.getYearNaYin(), ec.getYearXun(), ec.getYearXunKong(),
        ),
        (
            '月柱', 'month',
            ec.getMonthGan(), ec.getMonthZhi(), ec.getMonth(),
            ec.getMonthShiShenGan(), ec.getMonthHideGan(), ec.getMonthShiShenZhi(),
            ec.getMonthDiShi(), ec.getMonthNaYin(), ec.getMonthXun(), ec.getMonthXunKong(),
        ),
        (
            '日柱', 'day',
            ec.getDayGan(), ec.getDayZhi(), ec.getDay(),
            day_master_role, ec.getDayHideGan(), ec.getDayShiShenZhi(),
            ec.getDayDiShi(), ec.getDayNaYin(), ec.getDayXun(), ec.getDayXunKong(),
        ),
        (
            '时柱', 'time',
            ec.getTimeGan(), ec.getTimeZhi(), ec.getTime(),
            ec.getTimeShiShenGan(), ec.getTimeHideGan(), ec.getTimeShiShenZhi(),
            ec.getTimeDiShi(), ec.getTimeNaYin(), ec.getTimeXun(), ec.getTimeXunKong(),
        ),
    ]

    pillars_dict: Dict[str, Dict[str, Any]] = {}
    pillars_list: List[Dict[str, Any]] = []
    shi_shen_legacy: Dict[str, str] = {}

    for cn_name, key, gan, zhi, gz, ss_gan, hide_gans, ss_zhis, di_shi, nayin, xun, xun_kong in pillar_specs:
        if key == 'time' and not eff_hour_known:
            p_obj = {
                'key': key,
                'name': cn_name,
                'gan': '未知',
                'zhi': '未知',
                'pillar': '未知',
                'gan_wx': '',
                'zhi_wx': '',
                'gan_yy': '',
                'zhi_yy': '',
                'shi_shen_gan': '不确定',
                'cang_gan': '不确定（时辰未提供）',
                'cang_gan_list': [],
                'di_shi': '未知',
                'zi_zuo': '未知',
                'nayin': '不确定',
                'xun': '',
                'xun_kong': '未知',
                'is_day_master': False,
                'unknown': True,
            }
            pillars_dict[cn_name] = p_obj
            pillars_list.append(p_obj)
            shi_shen_legacy[f'{cn_name}天干'] = '不确定（时辰未提供）'
            shi_shen_legacy[f'{cn_name}地支'] = '不确定（时辰未提供）'
            continue

        cang_list = []
        for i, hg in enumerate(hide_gans):
            role = HIDE_GAN_ROLES[i] if i < len(HIDE_GAN_ROLES) else '余气'
            ss_z = ss_zhis[i] if i < len(ss_zhis) else get_shi_shen(day_gan, hg)
            cang_list.append({
                'gan': hg,
                'wx': get_wu_xing(hg),
                'role': role,
                'shi_shen': ss_z,
            })

        cang_str = ', '.join(f"{c['gan']}({c['role']})" for c in cang_list)
        p_obj = {
            'key': key,
            'name': cn_name,
            'gan': gan,
            'zhi': zhi,
            'pillar': gz,
            'gan_wx': get_wu_xing(gan),
            'zhi_wx': get_wu_xing(zhi),
            'gan_yy': GAN_YIN_YANG.get(gan, ''),
            'zhi_yy': ZHI_YIN_YANG.get(zhi, ''),
            'shi_shen_gan': ss_gan,
            'cang_gan': cang_str,
            'cang_gan_list': cang_list,
            'di_shi': di_shi,
            'zi_zuo': get_chang_sheng(gan, zhi),
            'nayin': nayin,
            'xun': xun,
            'xun_kong': xun_kong,
            'is_day_master': key == 'day',
        }
        pillars_dict[cn_name] = p_obj
        pillars_list.append(p_obj)
        shi_shen_legacy[f'{cn_name}天干'] = '日主' if key == 'day' else ss_gan
        shi_shen_legacy[f'{cn_name}地支'] = ', '.join(f"{c['gan']}({c['shi_shen']})" for c in cang_list)

    # 节气（按精确时刻）
    prev_jie = lunar.getPrevJie(False)
    next_jie = lunar.getNextJie(False)
    jie_qi_info = {
        'prev_name': prev_jie.getName(),
        'prev_time': prev_jie.getSolar().toYmdHms(),
        'next_name': next_jie.getName(),
        'next_time': next_jie.getSolar().toYmdHms(),
    }

    # 四辅助宫（胎元、胎息、命宫、身宫；时辰未提供时命宫/身宫标记为不确定）
    if eff_hour_known:
        extra_palaces = [
            {'label': '胎元', 'gan_zhi': ec.getTaiYuan(), 'nayin': ec.getTaiYuanNaYin()},
            {'label': '胎息', 'gan_zhi': ec.getTaiXi(), 'nayin': ec.getTaiXiNaYin()},
            {'label': '命宫', 'gan_zhi': ec.getMingGong(), 'nayin': ec.getMingGongNaYin()},
            {'label': '身宫', 'gan_zhi': ec.getShenGong(), 'nayin': ec.getShenGongNaYin()},
        ]
    else:
        extra_palaces = [
            {'label': '胎元', 'gan_zhi': ec.getTaiYuan(), 'nayin': ec.getTaiYuanNaYin()},
            {'label': '胎息', 'gan_zhi': ec.getTaiXi(), 'nayin': ec.getTaiXiNaYin()},
            {'label': '命宫', 'gan_zhi': '不确定（时辰未提供）', 'nayin': '不确定', 'unknown': True},
            {'label': '身宫', 'gan_zhi': '不确定（时辰未提供）', 'nayin': '不确定', 'unknown': True},
        ]
    for ep in extra_palaces:
        if ep.get('unknown'):
            ep['gan'] = ''
            ep['zhi'] = ''
            ep['gan_wx'] = ''
            ep['zhi_wx'] = ''
            continue
        gz = ep['gan_zhi']
        ep['gan'] = gz[0] if len(gz) >= 2 else ''
        ep['zhi'] = gz[1] if len(gz) >= 2 else ''
        ep['gan_wx'] = get_wu_xing(ep['gan'])
        ep['zhi_wx'] = get_wu_xing(ep['zhi'])

    # 大运、小运、流年、流月（使用 lunar-python 原生 Yun / DaYun / LiuNian；缓存立春干支基准避免重复推算）
    yun = ec.getYun(gender_code, 2 if yun_sect == 2 else 1)
    start_solar = yun.getStartSolar()
    da_yun_raw = yun.getDaYun(11)  # index 0 = 童限(起运前)，index 1..10 = 10步大运
    base_lichun_idx = LunarUtil.getJiaZiIndex(
        lunar.getJieQiTable()['立春'].getLunar().getYearInGanZhiExact()
    )
    jiazi_len = len(LunarUtil.JIA_ZI)

    da_yun_steps = []
    legacy_da_yun_pillars = []

    for dy in da_yun_raw:
        idx = dy.getIndex()
        gz = dy.getGanZhi()
        is_childhood = (idx == 0 and not gz)

        # 流年列表
        liu_nian_raw = dy.getLiuNian()
        xiao_yun_raw = dy.getXiaoYun() if is_childhood else []

        if is_childhood and len(liu_nian_raw) == 0:
            # 1岁即起运时童限无年份，跳过空童限卡片
            continue

        start_age_offset = (dy.getStartAge() - 1) if idx > 0 else 0
        liu_nian_list = []
        for ln_i, ln in enumerate(liu_nian_raw):
            ln_gz = LunarUtil.JIA_ZI[(base_lichun_idx + ln.getIndex() + start_age_offset) % jiazi_len]
            ln_detail = _split_gan_zhi_detail(ln_gz, day_gan)
            xy_gz = xiao_yun_raw[ln_i].getGanZhi() if ln_i < len(xiao_yun_raw) else ''
            liu_yue_list = (
                compute_liuyue_for_year(ln.getYear(), day_gan, ln_gz)
                if include_liuyue
                else []
            )

            liu_nian_list.append({
                'year': ln.getYear(),
                'age': ln.getAge(),
                'xun_kong': LunarUtil.getXunKong(ln_gz),
                'xiao_yun': xy_gz,
                'liu_yue': liu_yue_list,
                **ln_detail,
            })

        dy_detail = _split_gan_zhi_detail(gz, day_gan)
        step_obj = {
            'index': idx,
            'is_childhood': is_childhood,
            'label': '童限' if is_childhood else f'第{idx}步',
            'start_age': dy.getStartAge(),
            'end_age': dy.getEndAge(),
            'start_year': dy.getStartYear(),
            'end_year': dy.getEndYear(),
            'xun_kong': dy.getXunKong(),
            'liu_nian': liu_nian_list,
            **dy_detail,
        }
        da_yun_steps.append(step_obj)

        if not is_childhood and gz:
            legacy_da_yun_pillars.append({
                'age': dy.getStartAge(),
                'end_age': dy.getEndAge(),
                'start_year': dy.getStartYear(),
                'end_year': dy.getEndYear(),
                'gan': gz[0],
                'zhi': gz[1],
            })

    start_desc_parts = []
    if yun.getStartYear():
        start_desc_parts.append(f'{yun.getStartYear()}年')
    if yun.getStartMonth():
        start_desc_parts.append(f'{yun.getStartMonth()}个月')
    if yun.getStartDay():
        start_desc_parts.append(f'{yun.getStartDay()}天')
    if yun.getStartHour():
        start_desc_parts.append(f'{yun.getStartHour()}小时')
    start_desc = ''.join(start_desc_parts) if start_desc_parts else '即时'

    # 农历可读字符串（时辰未提供时严禁输出 12:00 / 午时占位）
    lunar_month_str = lunar.getMonthInChinese()
    lunar_day_str = lunar.getDayInChinese()
    lunar_time_zhi = lunar.getTimeZhi()
    if eff_hour_known:
        lunar_readable = f'{lunar.getYear()}年 {lunar_month_str}月{lunar_day_str} {lunar_time_zhi}时'
        lunar_full_str = f'{lunar.getYearInGanZhiExact()}年 {lunar_month_str}月{lunar_day_str} {lunar_time_zhi}时'
        solar_readable = f'{solar.getYear()}年{solar.getMonth():02d}月{solar.getDay():02d}日 {solar.getHour():02d}:{solar.getMinute():02d}'
        solar_iso_str = solar.toYmdHms()
    else:
        lunar_readable = f'{lunar.getYear()}年 {lunar_month_str}月{lunar_day_str}（时辰未提供）'
        lunar_full_str = f'{lunar.getYearInGanZhiExact()}年 {lunar_month_str}月{lunar_day_str}（时辰未提供）'
        solar_readable = f'{solar.getYear()}年{solar.getMonth():02d}月{solar.getDay():02d}日（时辰未提供）'
        solar_iso_str = solar.toYmd()

    wuxing_analysis = _analyze_wuxing(pillars_list)
    relations = _analyze_relations(pillars_list)
    bazi_analysis = compute_bazi_analysis(
        gender=gender,
        pillars_list=pillars_list,
        wuxing=wuxing_analysis,
        relations=relations,
        da_yun_steps=da_yun_steps,
        hour_known=eff_hour_known,
    )

    da_yun_data = {
        'direction': '顺排' if yun.isForward() else '逆排',
        'is_forward': yun.isForward(),
        'start_year_offset': yun.getStartYear(),
        'start_month_offset': yun.getStartMonth(),
        'start_day_offset': yun.getStartDay(),
        'start_hour_offset': yun.getStartHour(),
        'start_desc': f'出生后 {start_desc}起运',
        'start_solar': start_solar.toYmdHms(),
        'start_solar_date': start_solar.toYmd(),
        'start_age': legacy_da_yun_pillars[0]['age'] if legacy_da_yun_pillars else 1,
        'pillars': legacy_da_yun_pillars,
        'steps': da_yun_steps,
    }

    result = {
        # 兼容字段
        '性别': gender,
        'hour_known': eff_hour_known,
        '时辰不确定': not eff_hour_known,
        '公历': solar_readable,
        '农历': lunar_readable,
        '农历年': f'{lunar.getYearInGanZhiExact()}年 ({lunar.getYear()}年)',
        '生肖': lunar.getYearShengXiaoExact(),
        '四柱': pillars_dict,
        '日主': {
            '天干': day_gan,
            '五行': get_wu_xing(day_gan),
            '阴阳': GAN_YIN_YANG.get(day_gan, ''),
            '地支': day_zhi,
            '角色': day_master_role,
        },
        '十神': shi_shen_legacy,
        '大运': da_yun_data,
        # 结构化扩展字段（供印象派前端版面渲染）
        'meta': {
            'name': name.strip() or '无名氏',
            'gender': gender,
            'zao': zao_label,
            'hour_known': eff_hour_known,
            'solar_str': solar_readable,
            'solar_iso': solar_iso_str,
            'lunar_str': lunar_readable,
            'lunar_full': lunar_full_str,
            'week': f'星期{WEEK_MAP[solar.getWeek()]}',
            'zodiac': lunar.getYearShengXiaoExact(),
            'constellation': f'{solar.getXingZuo()}座',
            'sect': sect,
            'yun_sect': yun_sect,
            'engine': '6tail/lunar-python',
            'version': 'V5.1',
        },
        'pillars_list': pillars_list,
        'jie_qi': jie_qi_info,
        'extra_palaces': extra_palaces,
        'wuxing': wuxing_analysis,
        'relations': relations,
        'bazi_analysis': bazi_analysis,
    }
    return result


# ===================================================================
# 纯文本格式化输出（兼容命令行与一键复制）
# ===================================================================

def format_result(r: Dict[str, Any]) -> str:
    meta = r['meta']
    dy = r['大运']
    jq = r['jie_qi']
    hour_known = r.get('hour_known', meta.get('hour_known', True)) is not False
    lines = []
    lines.append('=' * 66)
    lines.append(f"  八字命盘（{meta['zao']} · {meta['name']}）  [引擎: 6tail/lunar-python]")
    lines.append('=' * 66)
    lines.append(f"  公历: {meta['solar_str']}  {meta['week']}  {meta['constellation']}")
    lines.append(f"  农历: {meta['lunar_full']}  生肖: {meta['zodiac']}")
    if not hour_known:
        lines.append('  提示: 出生时辰未提供，时柱/命宫/身宫标记为不确定；若实为23点后晚子时，日柱可能顺延一日。')
    lines.append(f"  节气: {jq['prev_name']}({jq['prev_time']})  →  {jq['next_name']}({jq['next_time']})")
    lines.append(f"  日主: {r['日主']['天干']}({r['日主']['阴阳']}{r['日主']['五行']})")
    lines.append('-' * 66)
    lines.append(f"  {'柱位':<6}{'主星':<6}{'天干':<4}{'地支':<4}{'纳音':<8}{'星运':<6}{'空亡':<6}{'藏干(十神)'}")
    lines.append('-' * 66)
    for p in r['pillars_list']:
        if p.get('unknown') or (p.get('key') == 'time' and not hour_known):
            lines.append(f"  {p['name']:<6}不确定（时辰未提供）")
            continue
        cg = ' '.join(f"{c['gan']}({c['shi_shen']})" for c in p['cang_gan_list'])
        lines.append(
            f"  {p['name']:<6}{p['shi_shen_gan']:<6}{p['gan']}({p['gan_wx']}) "
            f"{p['zhi']}({p['zhi_wx']}) {p['nayin']:<8}{p['di_shi']:<6}{p['xun_kong']:<6}{cg}"
        )
    lines.append('-' * 66)
    ep_parts = []
    for ep in r['extra_palaces']:
        if ep.get('unknown'):
            ep_parts.append(f"{ep['label']}:不确定（时辰未提供）")
        else:
            ep_parts.append(f"{ep['label']}:{ep['gan_zhi']}({ep['nayin']})")
    ep_str = '   '.join(ep_parts)
    lines.append(f"  {ep_str}")
    wx_str = '   '.join(f"{x['element']}:{x['count']}({x['percent']}%)" for x in r['wuxing']['items'])
    wx_note = '（仅前三柱统计，不含未知时柱）' if not hour_known else ''
    lines.append(f"  五行分布: {wx_str}{wx_note}")
    lines.append('=' * 66)
    lines.append(f"  大运: {dy['direction']} | {dy['start_desc']} | 交运日期: {dy['start_solar_date']}")
    lines.append('-' * 66)
    for step in dy['steps']:
        if step['is_childhood']:
            continue
        lines.append(
            f"  {step['start_age']:>2d}~{step['end_age']:<2d}岁 "
            f"({step['start_year']}~{step['end_year']})  "
            f"{step['gan_zhi']}  [{step['gan_shi_shen']}/{step['zhi_shi_shen']}]  "
            f"长生:{step['chang_sheng']:<3}  纳音:{step['nayin']}"
        )
    lines.append('=' * 66)
    return '\n'.join(lines)


# ===================================================================
# 命令行入口
# ===================================================================

if __name__ == '__main__':
    print('=' * 52)
    print('        八 字 排 盘 系 统 (6tail/lunar-python)')
    print('=' * 52)
    gender = ''
    while gender not in ('男', '女'):
        gender = input('请输入性别（男/女）: ').strip()

    cal = input('请选择历法（1=公历，2=农历，默认1）: ').strip() or '1'
    y = int(input('年份（如 1996）: '))
    m = int(input('月份（1-12）: '))
    d = int(input('日期（1-31）: '))
    h = int(input('小时（0-23，默认12）: ') or '12')
    mi = int(input('分钟（0-59，默认0）: ') or '0')

    if cal == '2':
        leap = input('是否闰月（y/n，默认n）: ').strip().lower() == 'y'
        res = pa_pan(gender, y, m, d, h, mi, is_lunar=True, lunar_month=m, lunar_day=d, is_leap_month=leap)
    else:
        res = pa_pan(gender, y, m, d, h, mi)

    print()
    print(format_result(res))
