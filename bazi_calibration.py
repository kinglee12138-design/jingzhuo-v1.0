# -*- coding: utf-8 -*-
"""
V5.2 校准八字规则与概率标定模块（纯 Python，零外部 ML 依赖）
================================================================
实现经时间切分验证（TKL_TRAIN N=500 -> TKL_TEST N=183 -> PDF990 N=884，总计 N=1,567）的
6 条八字实证规则、现代婚姻伪口诀护栏、多信号极值放行闸门，以及面向外部 ECE 标定脚本的
Platt / Isotonic 概率校准接口（无外部参数文件时优雅回退至 Laplace 平滑经验基础率）。
"""

from __future__ import annotations

from datetime import datetime
from functools import lru_cache
import json
import math
import os
import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple, Union

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CALIBRATION_PARAMS_PATH = os.path.join(BASE_DIR, 'calibration_params.json')

CALIBRATION_VERSION = 'v5.2-calibrated'
DEFAULT_STUDY_N = 1567
DEFAULT_TKL_N = 683

# ===================================================================
# 纯 Python 干支与十神基础表（与 bazi_pan.py 100% 一致，零第三方依赖）
# ===================================================================

GAN_LIST = ('甲', '乙', '丙', '丁', '戊', '己', '庚', '辛', '壬', '癸')
ZHI_LIST = ('子', '丑', '寅', '卯', '辰', '巳', '午', '未', '申', '酉', '戌', '亥')

GAN_WX: Dict[str, str] = {
    '甲': '木', '乙': '木',
    '丙': '火', '丁': '火',
    '戊': '土', '己': '土',
    '庚': '金', '辛': '金',
    '壬': '水', '癸': '水',
}
GAN_YY: Dict[str, int] = {g: (0 if i % 2 == 0 else 1) for i, g in enumerate(GAN_LIST)}

ZHI_HIDE_GANS: Dict[str, Tuple[str, ...]] = {
    '子': ('癸',),
    '丑': ('己', '癸', '辛'),
    '寅': ('甲', '丙', '戊'),
    '卯': ('乙',),
    '辰': ('戊', '乙', '癸'),
    '巳': ('丙', '庚', '戊'),
    '午': ('丁', '己'),
    '未': ('己', '丁', '乙'),
    '申': ('庚', '壬', '戊'),
    '酉': ('辛',),
    '戌': ('戊', '辛', '丁'),
    '亥': ('壬', '甲'),
}
ZHI_MAIN_GAN: Dict[str, str] = {z: gans[0] for z, gans in ZHI_HIDE_GANS.items()}

WX_GEN: Dict[str, str] = {'木': '火', '火': '土', '土': '金', '金': '水', '水': '木'}
WX_CTRL: Dict[str, str] = {'木': '土', '土': '水', '水': '火', '火': '金', '金': '木'}

BI_JIE_SS = frozenset(('比肩', '劫财'))
YIN_XIAO_SS = frozenset(('正印', '偏印'))
SHI_SHANG_SS = frozenset(('食神', '伤官'))
CAI_SS = frozenset(('正财', '偏财'))
GUAN_SHA_SS = frozenset(('正官', '七杀'))

SIKU_BRANCHES = frozenset(('辰', '戌', '丑', '未'))
SANXING_TRIPLETS: Tuple[Tuple[str, frozenset], ...] = (
    ('寅巳申', frozenset(('寅', '巳', '申'))),
    ('丑戌未', frozenset(('丑', '戌', '未'))),
)

# V5.4 B1 严格两字相刑集合（与 R2/R3 跨库验证 r2_features.py XING 定义 100% 一致；
# 显式排除辰/午/酉/亥自刑，避免本命年/同支年龄混杂，且流年支自刑日支已在 R3 留出集证伪）
DAY_BRANCH_XING_PAIRS: Dict[frozenset, str] = {
    frozenset(('子', '卯')): '子卯相刑',
    frozenset(('寅', '巳')): '寅巳相刑',
    frozenset(('巳', '申')): '巳申相刑',
    frozenset(('寅', '申')): '寅申相刑',
    frozenset(('丑', '戌')): '丑戌相刑',
    frozenset(('戌', '未')): '戌未相刑',
    frozenset(('丑', '未')): '丑未相刑',
}

DAY_BRANCH_XING_GUARDRAIL = (
    '流年支刑日支提示当年灾病、外伤、尤其交通出行/车祸风险有所抬升；'
    '须结合紫微流福总阀与大运体用核验，不可单条铁断重灾。'
    '若同年已被三刑凑齐覆盖，按共振合并提示、不重复叠算恐吓。'
)
DAY_BRANCH_XING_STATS_NOTE = (
    '跨3套独立真实命例集(N=4,126)同向复核通过BH校正(q=0.043)：'
    '发现1.61x/留出1.83x、独立子集A 1.93x、外部独立盲测总灾病1.25x(车祸1.68x/OR=1.85,p=0.003)；'
    '±1年安慰剂0.99/1.00，刑年/时支、害日支与自刑日支均无效应。'
)

MALE_ROB_WEALTH_GUARDRAIL = (
    '男命流年干见劫财提示当年合作分财、意外支出或破财风险有所抬升；'
    '须结合原局财星强弱与大运吉凶联判，不可单条铁断破产。'
)
MALE_ROB_WEALTH_STATS_NOTE = (
    '跨3套独立真实命例集同向复核通过BH校正(q=0.043 / q=0.015)：'
    '发现1.49x/留出1.27x、外部集B破财1.50x(OR=1.51,p=0.017)、'
    '外部集C破财3.08x(24件,p=0.001,q=0.015)；仅限男命适用，女命不触发。'
)

# V5.5-S1：流年支对日支冲(6对)/刑(7组异支，显式排除辰午酉亥自刑)/害(6对)
# 说明：s56max/scripts/bazi_feats.py 原 xing() 含辰午酉亥自刑，工程合入结合 R3 留出集
# 自刑证伪结果(O/E=1.12, p=0.40)严格排除自刑，仅保留 7 组异支相刑 + 6 冲 + 6 害。
DAY_BRANCH_CHONG_PAIRS: Dict[frozenset, str] = {
    frozenset(('子', '午')): '子午相冲',
    frozenset(('丑', '未')): '丑未相冲',
    frozenset(('寅', '申')): '寅申相冲',
    frozenset(('卯', '酉')): '卯酉相冲',
    frozenset(('辰', '戌')): '辰戌相冲',
    frozenset(('巳', '亥')): '巳亥相冲',
}
DAY_BRANCH_HAI_PAIRS: Dict[frozenset, str] = {
    frozenset(('子', '未')): '子未相害',
    frozenset(('丑', '午')): '丑午相害',
    frozenset(('寅', '巳')): '寅巳相害',
    frozenset(('卯', '辰')): '卯辰相害',
    frozenset(('申', '亥')): '申亥相害',
    frozenset(('酉', '戌')): '酉戌相害',
}
DAY_BRANCH_CXH_GUARDRAIL = (
    '流年支对日支相冲/相刑/相害提示当年灾病、手术或意外风险有所抬升；'
    '须结合紫微流福总阀与大运体用核验，不可单条铁断重灾。'
    '若同年与 B1 刑日支、三刑凑齐或 K9 巳申相破重叠，按共振合并提示，不重复叠算恐吓。'
)
DAY_BRANCH_CXH_STATS_NOTE = (
    '多源合并独立留出集(N=1,292人/472事件)通过BH校正(q=0.033)：'
    'O/E=1.27 [1.10,1.43](单侧p=0.0011)，3组独立来源全同向(1.40x/1.15x/1.03x)，'
    '前/后1年安慰剂1.04/1.04；工程合入显式排除辰午酉亥自刑。'
)

# V5.5-S2：严格对齐 s56max/scripts/candidates.py & frozen_candidates.json B13 实证定义：
# 原局 bazi_feats.strength(pillars) > 0 AND 流年天干或流年地支本气为比肩/劫财（流年类_比劫）。
# 注意：s56max 扶抑权重（天干[1,1,0,1]不计日主、地支[1,3,1.5,1]、3藏干0.6/0.3/0.1、
# 巳藏干顺序丙戊庚）独立于 bazi_pan.py 既有旺衰定性，不改动原旺衰逻辑。
S56MAX_HIDE_GANS: Dict[str, Tuple[str, ...]] = {
    '子': ('癸',),
    '丑': ('己', '癸', '辛'),
    '寅': ('甲', '丙', '戊'),
    '卯': ('乙',),
    '辰': ('戊', '乙', '癸'),
    '巳': ('丙', '戊', '庚'),
    '午': ('丁', '己'),
    '未': ('己', '丁', '乙'),
    '申': ('庚', '壬', '戊'),
    '酉': ('辛',),
    '戌': ('戊', '辛', '丁'),
    '亥': ('壬', '甲'),
}
S56MAX_HIDE_WEIGHTS: Dict[int, Tuple[float, ...]] = {
    1: (1.0,),
    2: (0.7, 0.3),
    3: (0.6, 0.3, 0.1),
}
S56MAX_STEM_WEIGHTS: Tuple[float, float, float, float] = (1.0, 1.0, 0.0, 1.0)
S56MAX_BRANCH_WEIGHTS: Tuple[float, float, float, float] = (1.0, 3.0, 1.5, 1.0)
STRONG_BIJIE_LOSS_GUARDRAIL = (
    '身强（对齐扶抑实证口径>0）逢流年天干或地支本气比肩/劫财提示当年破财或意外支出风险有所抬升；'
    '须结合原局财星与大运吉凶联判，不可单条铁断破产。'
    '若同年与 B9 男命流年干劫财重叠，按共振合并提示，不重复叠算。'
)
STRONG_BIJIE_LOSS_STATS_NOTE = (
    '多源合并独立留出集(N=1,292人/308事件)通过BH校正(q=0.033)：'
    'O/E=1.34 [1.14,1.56](单侧p=0.0014)，4个独立子库全同向(1.52x/1.16x/1.22x/1.67x)，'
    '前/后1年安慰剂0.65/0.92；严格对齐扶抑身强>0且流年干或支本气比劫定义。'
)

# V5.5-K9：男命流年支破日支（与 r2_features.py PO 定义 100% 一致：6 对相破）
DAY_BRANCH_PO_PAIRS: Dict[frozenset, str] = {
    frozenset(('子', '酉')): '子酉相破',
    frozenset(('卯', '午')): '卯午相破',
    frozenset(('辰', '丑')): '辰丑相破',
    frozenset(('未', '戌')): '未戌相破',
    frozenset(('寅', '亥')): '寅亥相破',
    frozenset(('巳', '申')): '巳申相破',
}
MALE_DAY_BRANCH_PO_GUARDRAIL = (
    '男命流年支破日支提示当年事业波动、离岗/降职或破财风险有所抬升；'
    '须结合大运体用与原局事业格局联判，不可单条铁断失业或破产。'
    '仅限男命适用，女命不触发；遇巳申相破与 B1 巳申相刑同年重叠时按共振合并提示，不重复叠算。'
)
MALE_DAY_BRANCH_PO_STATS_NOTE = (
    '跨3库独立留出集(187事件)通过BH校正(q<0.001)：'
    'O/E=2.08 [1.38,3.01](发现1.63x)，3组独立来源同向；'
    '仅限男命适用，女命不触发。'
)

POS_NAMES = ('年', '月', '日', '时')
PILLAR_CN_KEYS = ('年柱', '月柱', '日柱', '时柱')
HIDE_GAN_WEIGHTS = {
    1: (1.0,),
    2: (0.7, 0.3),
    3: (0.6, 0.25, 0.15),
}

_PARAMS_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}

_SOLAR_RE = re.compile(
    r'公历[:：]\s*(\d{4})年(\d{1,2})月(\d{1,2})日\s+(\d{1,2}):(\d{1,2})'
)
_PILLAR_LINE_RE = re.compile(
    r'(年柱|月柱|日柱|时柱)\s+(\S+)\s+([甲乙丙丁戊己庚辛壬癸])(?:\([^)]*\))?\s+([子丑寅卯辰巳午未申酉戌亥])'
)
_DAYUN_LINE_RE = re.compile(
    r'(\d{1,2})~(\d{1,2})岁\s*\((\d{4})~(\d{4})\)\s+([甲乙丙丁戊己庚辛壬癸][子丑寅卯辰巳午未申酉戌亥])'
)


def get_shi_shen(day_gan: str, target_gan: str) -> str:
    """根据日干与目标天干计算十神。"""
    if day_gan not in GAN_WX or target_gan not in GAN_WX:
        return ''
    d_wx, t_wx = GAN_WX[day_gan], GAN_WX[target_gan]
    same_yy = GAN_YY[day_gan] == GAN_YY[target_gan]
    if t_wx == d_wx:
        return '比肩' if same_yy else '劫财'
    if WX_GEN[d_wx] == t_wx:
        return '食神' if same_yy else '伤官'
    if WX_CTRL[d_wx] == t_wx:
        return '偏财' if same_yy else '正财'
    if WX_CTRL[t_wx] == d_wx:
        return '七杀' if same_yy else '正官'
    if WX_GEN[t_wx] == d_wx:
        return '偏印' if same_yy else '正印'
    return ''


def year_to_gan_zhi(year: int) -> str:
    """公历立春后干支年（1984=甲子）。"""
    g = GAN_LIST[(year - 4) % 10]
    z = ZHI_LIST[(year - 4) % 12]
    return g + z


def get_zhi_main_shi_shen(day_gan: str, zhi: str) -> str:
    """计算地支本气对应日主的十神。"""
    main_gan = ZHI_MAIN_GAN.get(zhi, '')
    return get_shi_shen(day_gan, main_gan) if main_gan else ''


# ===================================================================
# 概率校准数学函数（Platt / Isotonic / Laplace 经验平滑）
# ===================================================================

def _clamp(val: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, float(val)))


def platt_scale(raw_score: float, a: float, b: float) -> float:
    """数值稳定的 Platt Scaling：1 / (1 + exp(-(a * x + b)))，严格落在 [0, 1]。"""
    z = float(a) * float(raw_score) + float(b)
    if z >= 0.0:
        if z > 500.0:
            return 1.0
        p = 1.0 / (1.0 + math.exp(-z))
    else:
        if z < -500.0:
            return 0.0
        ez = math.exp(z)
        p = ez / (1.0 + ez)
    return _clamp(p, 0.0, 1.0)


def isotonic_lookup(
    raw_score: float,
    points: Sequence[Union[Sequence[float], Dict[str, float]]],
) -> float:
    """
    分段线性等渗回归查表（Isotonic piecewise-linear lookup）。
    支持 [(x_i, y_i), ...] 或 [{'x': x_i, 'y': y_i}, ...]；
    当 y_i 单调不减时保证输出单调不减且严格落在 [0, 1]。
    """
    parsed: List[Tuple[float, float]] = []
    for item in points or ():
        if isinstance(item, dict) and 'x' in item and 'y' in item:
            parsed.append((float(item['x']), float(item['y'])))
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            parsed.append((float(item[0]), float(item[1])))
    if not parsed:
        return _clamp(platt_scale(raw_score, 1.0, 0.0), 0.0, 1.0)

    parsed.sort(key=lambda pair: pair[0])
    x = float(raw_score)
    if x <= parsed[0][0]:
        return _clamp(parsed[0][1], 0.0, 1.0)
    if x >= parsed[-1][0]:
        return _clamp(parsed[-1][1], 0.0, 1.0)

    for i in range(len(parsed) - 1):
        x0, y0 = parsed[i]
        x1, y1 = parsed[i + 1]
        if x0 <= x <= x1:
            if x1 == x0:
                return _clamp(0.5 * (y0 + y1), 0.0, 1.0)
            ratio = (x - x0) / (x1 - x0)
            return _clamp(y0 + ratio * (y1 - y0), 0.0, 1.0)
    return _clamp(parsed[-1][1], 0.0, 1.0)


def load_calibration_params(path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """若 calibration_params.json 存在则按 mtime 缓存加载；不存在或损坏时静默返回 None。"""
    target = os.path.abspath(path or DEFAULT_CALIBRATION_PARAMS_PATH)
    if not os.path.isfile(target):
        return None
    try:
        mtime = os.path.getmtime(target)
        cached = _PARAMS_CACHE.get(target)
        if cached and cached[0] == mtime:
            return cached[1]
        with open(target, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return None
        _PARAMS_CACHE[target] = (mtime, data)
        return data
    except Exception:
        return None


def _extract_domain_calibrator(
    domain: str,
    calibrator_params: Optional[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    params = calibrator_params if isinstance(calibrator_params, dict) else load_calibration_params()
    if not isinstance(params, dict):
        return None
    if domain in params and isinstance(params[domain], dict):
        return params[domain]
    domains_map = params.get('domains')
    if isinstance(domains_map, dict) and isinstance(domains_map.get(domain), dict):
        return domains_map[domain]
    return None


def calibrate_domain_probability(
    domain: str,
    raw_score: float,
    base_rate: float,
    default_sample_n: int,
    calibrator_params: Optional[Dict[str, Any]] = None,
) -> Tuple[float, str, int]:
    """
    将域内 raw_score 标定为校准概率：
    1) 优先使用传入 calibrator_params 或 calibration_params.json 中的 Platt / Isotonic 标定器；
    2) 否则回退至 Laplace 平滑经验基础率 log-odds 映射（严格落在 [0.02, 0.98]）。
    """
    cfg = _extract_domain_calibrator(domain, calibrator_params)
    if cfg is not None:
        method = str(cfg.get('method', '') or '').strip().lower()
        sample_n = int(cfg.get('sample_n', default_sample_n) or default_sample_n)
        if method == 'platt' or (not method and 'a' in cfg and 'b' in cfg):
            a = float(cfg.get('a', 1.0))
            b = float(cfg.get('b', 0.0))
            return round(_clamp(platt_scale(raw_score, a, b), 0.02, 0.98), 4), 'platt', sample_n
        pts = cfg.get('points') or cfg.get('knots') or cfg.get('xy')
        if method == 'isotonic' or (not method and isinstance(pts, list) and pts):
            return round(_clamp(isotonic_lookup(raw_score, pts), 0.02, 0.98), 4), 'isotonic', sample_n

    # 回退：1,567 例实证 Laplace 平滑经验基准
    n = max(1, int(default_sample_n))
    p0 = _clamp((float(base_rate) * n + 1.0) / (n + 2.0), 0.02, 0.98)
    z0 = math.log(p0 / (1.0 - p0))
    prob = _clamp(platt_scale(raw_score, 1.0, z0), 0.02, 0.98)
    return round(prob, 4), 'laplace_empirical', n


# ===================================================================
# 命盘标准化提取与文本/信号兼容重建
# ===================================================================

def _normalize_pillars(chart: Dict[str, Any]) -> List[Dict[str, Any]]:
    """从 pa_pan() 字典或轻量字典中提取标准 4 柱列表 [年, 月, 日, 时]。"""
    pl = chart.get('pillars_list')
    if isinstance(pl, list) and len(pl) == 4:
        return pl
    sz = chart.get('四柱')
    if isinstance(sz, dict) and all(k in sz for k in PILLAR_CN_KEYS):
        return [sz[k] for k in PILLAR_CN_KEYS]
    return []


def _extract_context(bazi_chart: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    chart = bazi_chart if isinstance(bazi_chart, dict) else {}
    gender = str(
        chart.get('性别')
        or (chart.get('meta') or {}).get('gender')
        or chart.get('gender')
        or ''
    ).strip()

    pillars = _normalize_pillars(chart)
    day_gan = ''
    day_zhi = ''
    if len(pillars) == 4:
        day_gan = str(pillars[2].get('gan') or '')
        day_zhi = str(pillars[2].get('zhi') or '')
    if not day_gan and isinstance(chart.get('日主'), dict):
        day_gan = str(chart['日主'].get('天干') or '')
        day_zhi = str(chart['日主'].get('地支') or '')

    natal_stems_other: List[Tuple[int, str, str]] = []
    natal_branches: List[Tuple[int, str]] = []
    ss_ming = set()
    ss_all = set()

    if len(pillars) == 4 and day_gan:
        for idx, p in enumerate(pillars):
            g = str(p.get('gan') or '')
            z = str(p.get('zhi') or '')
            if z:
                natal_branches.append((idx, z))
            if idx != 2 and g:
                ss_g = str(p.get('shi_shen_gan') or '') or get_shi_shen(day_gan, g)
                natal_stems_other.append((idx, g, ss_g))
                if ss_g:
                    ss_ming.add(ss_g)
                    ss_all.add(ss_g)
            cang_list = p.get('cang_gan_list')
            if isinstance(cang_list, list) and cang_list:
                for c_idx, cg in enumerate(cang_list):
                    cg_ss = str(cg.get('shi_shen') or '') or get_shi_shen(day_gan, str(cg.get('gan') or ''))
                    if cg_ss:
                        ss_all.add(cg_ss)
                        if c_idx == 0:
                            ss_ming.add(cg_ss)
            elif z in ZHI_HIDE_GANS:
                for c_idx, hg in enumerate(ZHI_HIDE_GANS[z]):
                    cg_ss = get_shi_shen(day_gan, hg)
                    if cg_ss:
                        ss_all.add(cg_ss)
                        if c_idx == 0:
                            ss_ming.add(cg_ss)

    raw_steps = (chart.get('大运') or {}).get('steps') if isinstance(chart.get('大运'), dict) else []
    dayun_steps = raw_steps if isinstance(raw_steps, list) else []

    ba = chart.get('bazi_analysis')
    if not isinstance(ba, dict):
        # 兼容仅传入 bazi_signals 字典的场景
        signal_keys = (
            'cai_duo_shen_ruo', 'shishang_shengcai_3', 'yin_tou_gan', 'guanyin_both_tou',
            'dy24_40_fuyin', 'day_zhi_guanyin', 'hour_shishang_cai', 'guanyin_cadre_signal',
            'female_sw_sg_nocai', 'cong_gate', 'de_ling', 'help_pct',
        )
        ba = chart if any(k in chart for k in signal_keys) else {}

    meta_dict = chart.get('meta') if isinstance(chart.get('meta'), dict) else {}
    hour_pillar_unknown = bool(len(pillars) >= 4 and isinstance(pillars[3], dict) and (
        pillars[3].get('unknown')
        or str(pillars[3].get('gan') or '') not in GAN_WX
        or str(pillars[3].get('zhi') or '') not in ZHI_HIDE_GANS
    ))
    hour_known = (
        chart.get('hour_known', True) is not False
        and ba.get('hour_known', True) is not False
        and meta_dict.get('hour_known', True) is not False
        and not hour_pillar_unknown
    )
    if not hour_known:
        natal_stems_other = [item for item in natal_stems_other if item[0] != 3]
        natal_branches = [item for item in natal_branches if item[0] != 3]

    return {
        'chart': chart,
        'gender': gender,
        'hour_known': hour_known,
        'pillars': pillars,
        'has_pillars': len(pillars) == 4 and bool(day_gan),
        'day_gan': day_gan,
        'day_zhi': day_zhi,
        'natal_stems_other': natal_stems_other,
        'natal_branches': natal_branches,
        'ss_ming': ss_ming,
        'ss_all': ss_all,
        'dayun_steps': dayun_steps,
        'ba': ba,
    }


def _find_dayun_for_year(dayun_steps: List[Dict[str, Any]], year: int) -> Optional[Dict[str, Any]]:
    for step in dayun_steps:
        if not isinstance(step, dict):
            continue
        sy = step.get('start_year')
        ey = step.get('end_year')
        if sy is not None and ey is not None and int(sy) <= year <= int(ey):
            if step.get('is_childhood') or not step.get('gan_zhi'):
                return None
            return step
    return None


def _get_step_gz(step: Dict[str, Any]) -> Tuple[str, str, str]:
    gz = str(step.get('gan_zhi') or '').strip()
    if len(gz) >= 2:
        return gz[:2], gz[0], gz[1]
    g = str(step.get('gan') or '').strip()
    z = str(step.get('zhi') or '').strip()
    if g and z:
        return g + z, g, z
    return '', '', ''


def _resolve_target_years(
    ctx: Dict[str, Any],
    query_years: Optional[Union[int, Sequence[int]]] = None,
    current_year: Optional[int] = None,
) -> Tuple[List[int], str]:
    """决定动态流年/大运规则（三刑、流年财）的评估年份范围。"""
    if query_years is not None:
        if isinstance(query_years, int):
            years = [int(query_years)]
        else:
            seen = set()
            years = []
            for y in query_years:
                try:
                    yi = int(y)
                except (TypeError, ValueError):
                    continue
                if yi not in seen:
                    seen.add(yi)
                    years.append(yi)
        return years, 'query_years'

    cur_yr = int(current_year if current_year is not None else datetime.now().year)
    dayun_steps = ctx['dayun_steps']
    if not dayun_steps:
        return [cur_yr], 'current_year'

    active_step = _find_dayun_for_year(dayun_steps, cur_yr)
    if active_step is not None:
        sy = int(active_step['start_year'])
        ey = int(active_step['end_year'])
        return list(range(sy, ey + 1)), 'active_dayun'

    # 历史盘或当前年份不在大运区间内：扫描 18-75 岁成年大运年份
    adult_years: List[int] = []
    seen = set()
    for step in dayun_steps:
        if step.get('is_childhood') or not _get_step_gz(step)[0]:
            continue
        sa = int(step.get('start_age', 0) or 0)
        ea = int(step.get('end_age', 0) or 0)
        sy = step.get('start_year')
        ey = step.get('end_year')
        if sy is None or ey is None or ea < 18 or sa > 75:
            continue
        for y in range(int(sy), int(ey) + 1):
            if y not in seen:
                seen.add(y)
                adult_years.append(y)
    if adult_years:
        return adult_years, 'adult_dayun_scan'
    return [cur_yr], 'current_year'


def _lookup_liunian_gz_and_age(
    dayun_steps: List[Dict[str, Any]],
    year: int,
) -> Tuple[str, Optional[int]]:
    for step in dayun_steps:
        for ln in step.get('liu_nian', []) or ():
            if ln.get('year') == year:
                gz = str(ln.get('gan_zhi') or '')
                if len(gz) >= 2:
                    return gz[:2], ln.get('age')
        sy = step.get('start_year')
        ey = step.get('end_year')
        sa = step.get('start_age')
        if sy is not None and ey is not None and sa is not None and int(sy) <= year <= int(ey):
            return year_to_gan_zhi(year), int(sa) + (year - int(sy))
    return year_to_gan_zhi(year), None


# ===================================================================
# 6 条经时间切分复验的八字实证规则
# ===================================================================

def compute_sanxing_trigger(
    bazi_chart: Optional[Dict[str, Any]],
    query_years: Optional[Union[int, Sequence[int]]] = None,
    current_year: Optional[int] = None,
) -> Dict[str, Any]:
    """
    规则 1：三刑动态引动（寅巳申 / 丑戌未）。
    仅在「原局 + 大运 + 流年」动态凑齐三支、且原局本身未凑齐全部三支时触发；
    提示灾病/手术/破财风险抬升（发现 1.64x / 留出 1.48x / PDF990 1.13x；TKL 合并 1.58x, p=0.0002）。
    """
    ctx = _extract_context(bazi_chart)
    if not ctx['has_pillars']:
        return {
            'rule_id': 'sanxing_trigger',
            'triggered': False,
            'hits': [],
            'excluded_natal_complete': [],
            'evaluated_years': [],
            'evaluated_scope': 'none',
            'risk_domain': 'disaster/surgery/financial_loss',
            'evidence': {
                'discovery_or': 1.64,
                'holdout_or': 1.48,
                'pdf990_or': 1.13,
                'combined_tkl_or': 1.58,
                'p_value': 0.0002,
            },
            'guardrail': '三刑动态引动仅在原局未全、由大运流年补齐时有效，且须结合紫微流福总阀与体用核验。',
        }

    natal_set = frozenset(z for _, z in ctx['natal_branches'])
    excluded_natal_complete = [
        name for name, req in SANXING_TRIPLETS if req.issubset(natal_set)
    ]
    active_triplets = [
        (name, req) for name, req in SANXING_TRIPLETS if not req.issubset(natal_set)
    ]

    target_years, scope = _resolve_target_years(ctx, query_years=query_years, current_year=current_year)
    hits: List[Dict[str, Any]] = []

    for yr in target_years:
        dy_step = _find_dayun_for_year(ctx['dayun_steps'], yr)
        dy_gz, _, dy_zhi = _get_step_gz(dy_step) if dy_step else ('', '', '')
        ln_gz, age = _lookup_liunian_gz_and_age(ctx['dayun_steps'], yr)
        ln_zhi = ln_gz[1] if len(ln_gz) >= 2 else ''
        combined = set(natal_set)
        if dy_zhi:
            combined.add(dy_zhi)
        if ln_zhi:
            combined.add(ln_zhi)

        for name, req in active_triplets:
            if req.issubset(combined):
                missing_in_natal = sorted(req - natal_set)
                hits.append({
                    'year': yr,
                    'age': age,
                    'liunian_gz': ln_gz,
                    'dayun_gz': dy_gz,
                    'triplet': name,
                    'natal_has': sorted(req & natal_set),
                    'missing_in_natal': missing_in_natal,
                    'dayun_contributed': bool(dy_zhi and dy_zhi in missing_in_natal),
                    'liunian_contributed': bool(ln_zhi and ln_zhi in missing_in_natal),
                    'risk_note': f'{yr}{ln_gz}凑齐{name}三刑（灾病/手术/破财风险抬升）',
                })

    return {
        'rule_id': 'sanxing_trigger',
        'triggered': bool(hits),
        'hits': hits,
        'excluded_natal_complete': excluded_natal_complete,
        'evaluated_years': target_years,
        'evaluated_scope': scope,
        'risk_domain': 'disaster/surgery/financial_loss',
        'evidence': {
            'discovery_or': 1.64,
            'holdout_or': 1.48,
            'pdf990_or': 1.13,
            'combined_tkl_or': 1.58,
            'p_value': 0.0002,
        },
        'guardrail': '三刑动态引动（排除原局已全）提示灾病/手术/破财风险抬升；OR<2.0属中弱乘数，须结合流福总阀与大运体用联判，不可单条铁断重灾。',
    }


def compute_day_branch_xing(
    bazi_chart: Optional[Dict[str, Any]],
    query_years: Optional[Union[int, Sequence[int]]] = None,
    current_year: Optional[int] = None,
    sanxing_years: Optional[Iterable[int]] = None,
) -> Dict[str, Any]:
    """
    V5.4 辅助规则 B1：流年地支相刑日支（灾病/外伤/车祸中度风险抬升辅助信号）。
    严格采用与 R2/R3 跨库验证（r2_features.py XING）100% 一致的 7 组异支相刑：
    子↔卯、寅↔巳、巳↔申、寅↔申、丑↔戌、戌↔未、丑↔未；显式排除辰/午/酉/亥自刑。
    """
    ctx = _extract_context(bazi_chart)
    day_zhi = ctx['day_zhi']
    evidence = {
        'discovery_oe': 1.61,
        'holdout_oe': 1.83,
        'pdf990_oe': 1.93,
        'lv_external_oe': 1.25,
        'lv_traffic_oe': 1.68,
        'lv_traffic_or': 1.85,
        'lv_traffic_p': 0.003,
        'bh_q': 0.043,
        'excludes_self_xing': True,
    }
    if not day_zhi:
        return {
            'rule_id': 'day_branch_xing',
            'active': False,
            'triggered': False,
            'years': [],
            'hits': [],
            'evaluated_years': [],
            'evaluated_scope': 'none',
            'risk_domain': 'disaster/injury/traffic_accident',
            'evidence_tier': 'validated_aux',
            'stats_note': DAY_BRANCH_XING_STATS_NOTE,
            'evidence': evidence,
            'guardrail': DAY_BRANCH_XING_GUARDRAIL,
        }

    target_years, scope = _resolve_target_years(ctx, query_years=query_years, current_year=current_year)
    if sanxing_years is None:
        if ctx['has_pillars']:
            sx = compute_sanxing_trigger(bazi_chart, query_years=query_years, current_year=current_year)
            sanxing_year_set = {int(h['year']) for h in sx.get('hits', [])}
        else:
            sanxing_year_set = set()
    else:
        sanxing_year_set = {int(y) for y in sanxing_years}

    hits: List[Dict[str, Any]] = []
    for yr in target_years:
        ln_gz, age = _lookup_liunian_gz_and_age(ctx['dayun_steps'], yr)
        if len(ln_gz) < 2:
            continue
        ln_zhi = ln_gz[1]
        pair = frozenset((day_zhi, ln_zhi))
        if ln_zhi != day_zhi and pair in DAY_BRANCH_XING_PAIRS:
            pair_name = DAY_BRANCH_XING_PAIRS[pair]
            sx_overlap = yr in sanxing_year_set
            if sx_overlap:
                risk_note = (
                    f'{yr}{ln_gz}流年支{ln_zhi}刑日支{day_zhi}({pair_name}；'
                    '与同年三刑凑齐共振，合并提示灾病/外伤/交通出行风险，不重复叠算恐吓)'
                )
            else:
                risk_note = (
                    f'{yr}{ln_gz}流年支{ln_zhi}刑日支{day_zhi}({pair_name}：'
                    '灾病/外伤/交通出行风险有所抬升)'
                )
            hits.append({
                'year': yr,
                'age': age,
                'gz': ln_gz,
                'day_zhi': day_zhi,
                'ln_zhi': ln_zhi,
                'pair_name': pair_name,
                'sanxing_overlap': sx_overlap,
                'risk_note': risk_note,
            })

    return {
        'rule_id': 'day_branch_xing',
        'active': bool(hits),
        'triggered': bool(hits),
        'years': [h['year'] for h in hits],
        'hits': hits,
        'evaluated_years': target_years,
        'evaluated_scope': scope,
        'risk_domain': 'disaster/injury/traffic_accident',
        'evidence_tier': 'validated_aux',
        'stats_note': DAY_BRANCH_XING_STATS_NOTE,
        'evidence': evidence,
        'guardrail': DAY_BRANCH_XING_GUARDRAIL,
    }


def compute_male_rob_wealth_year(
    bazi_chart: Optional[Dict[str, Any]],
    query_years: Optional[Union[int, Sequence[int]]] = None,
    current_year: Optional[int] = None,
) -> Dict[str, Any]:
    """
    V5.4 辅助规则 B9：男命流年天干见劫财（合作分财/意外支出/破财轻提示信号）。
    仅限男命（性别为「男」或「乾造」）适用，女命不触发。
    """
    ctx = _extract_context(bazi_chart)
    gender = ctx['gender']
    day_gan = ctx['day_gan']
    applicable = gender in ('男', '乾造')
    evidence = {
        'discovery_oe': 1.49,
        'holdout_oe': 1.27,
        'lv_external_oe': 1.50,
        'lv_external_or': 1.51,
        'lv_external_p': 0.017,
        'bh_q': 0.043,
        'male_only': True,
    }
    if not applicable or not day_gan:
        return {
            'rule_id': 'male_rob_wealth_year',
            'active': False,
            'triggered': False,
            'applicable': applicable,
            'years': [],
            'hits': [],
            'evaluated_years': [],
            'evaluated_scope': 'none',
            'risk_domain': 'financial_loss/shared_wealth',
            'evidence_tier': 'aux_hint',
            'stats_note': MALE_ROB_WEALTH_STATS_NOTE,
            'evidence': evidence,
            'guardrail': MALE_ROB_WEALTH_GUARDRAIL,
        }

    target_years, scope = _resolve_target_years(ctx, query_years=query_years, current_year=current_year)
    hits: List[Dict[str, Any]] = []
    for yr in target_years:
        ln_gz, age = _lookup_liunian_gz_and_age(ctx['dayun_steps'], yr)
        if len(ln_gz) < 2:
            continue
        ln_gan = ln_gz[0]
        gan_ss = get_shi_shen(day_gan, ln_gan)
        if gan_ss == '劫财':
            hits.append({
                'year': yr,
                'age': age,
                'gz': ln_gz,
                'day_gan': day_gan,
                'ln_gan': ln_gan,
                'shi_shen': gan_ss,
                'risk_note': f'{yr}{ln_gz}男命流年干{ln_gan}见劫财（合作分财/意外支出/破财风险有所抬升）',
            })

    return {
        'rule_id': 'male_rob_wealth_year',
        'active': bool(hits),
        'triggered': bool(hits),
        'applicable': True,
        'years': [h['year'] for h in hits],
        'hits': hits,
        'evaluated_years': target_years,
        'evaluated_scope': scope,
        'risk_domain': 'financial_loss/shared_wealth',
        'evidence_tier': 'aux_hint',
        'stats_note': MALE_ROB_WEALTH_STATS_NOTE,
        'evidence': evidence,
        'guardrail': MALE_ROB_WEALTH_GUARDRAIL,
    }


def compute_s56max_strength(pillars: Sequence[Any]) -> Optional[float]:
    """
    严格复现 /tmp/jz_v2_s56max/scripts/bazi_feats.py:strength(pillars) 的扶抑法身强弱分值。
    权重：天干 [年1.0, 月1.0, 日0.0(不计日主), 时1.0]，地支 [年1.0, 月3.0, 日1.5, 时1.0]；
    藏干按 1:(1.0)、2:(0.7,0.3)、3:(0.6,0.3,0.1) 分摊（巳藏干为丙戊庚）。
    返回 score / total - 0.5；> 0 判定为 s56max 实证身强，<= 0 为偏弱/中和不触发。
    """
    if not pillars or len(pillars) != 4:
        return None
    gz_list: List[Tuple[str, str]] = []
    for p in pillars:
        if isinstance(p, dict):
            g = str(p.get('gan') or '')
            z = str(p.get('zhi') or '')
        elif isinstance(p, str) and len(p) >= 2:
            g, z = p[0], p[1]
        else:
            return None
        if g not in GAN_WX or z not in S56MAX_HIDE_GANS:
            return None
        gz_list.append((g, z))

    day_wx = GAN_WX[gz_list[2][0]]
    yin_wx = next(k for k, v in WX_GEN.items() if v == day_wx)
    help_wx = {day_wx, yin_wx}

    score = 0.0
    total = 0.0
    for idx, (g, z) in enumerate(gz_list):
        if idx != 2:
            w = S56MAX_STEM_WEIGHTS[idx]
            total += w
            if GAN_WX[g] in help_wx:
                score += w
        hgs = S56MAX_HIDE_GANS[z]
        frs = S56MAX_HIDE_WEIGHTS[len(hgs)]
        bw = S56MAX_BRANCH_WEIGHTS[idx]
        for hg, fr in zip(hgs, frs):
            w = bw * fr
            total += w
            if GAN_WX[hg] in help_wx:
                score += w
    if total <= 0.0:
        return None
    return score / total - 0.5


def compute_day_branch_chong_xing_hai(
    bazi_chart: Optional[Dict[str, Any]],
    query_years: Optional[Union[int, Sequence[int]]] = None,
    current_year: Optional[int] = None,
    sanxing_years: Optional[Iterable[int]] = None,
    b1_xing_years: Optional[Iterable[int]] = None,
    k9_po_years: Optional[Iterable[int]] = None,
) -> Dict[str, Any]:
    """
    V5.5 辅助规则 S1：流年支对日支相冲(6对)/相刑(7组异支，排除辰午酉亥自刑)/相害(6对)。
    对应 s56max B01（472件，O/E=1.27，q=0.033，前/后1年 1.04/1.04），
    提示当年灾病/手术/意外风险抬升；显式标注与 B1 刑日支、三刑凑齐及 K9 巳申相破的共振不叠算。
    """
    ctx = _extract_context(bazi_chart)
    day_zhi = ctx['day_zhi']
    evidence = {
        'discovery_oe': 1.22,
        'holdout_oe': 1.27,
        'ci95': [1.10, 1.43],
        'n_events': 472,
        'p_one_sided': 0.0011,
        'bh_q': 0.033,
        'placebo_minus1': 1.04,
        'placebo_plus1': 1.04,
        'excludes_self_xing': True,
    }
    if not day_zhi:
        return {
            'rule_id': 'day_branch_chong_xing_hai',
            'active': False,
            'triggered': False,
            'years': [],
            'hits': [],
            'evaluated_years': [],
            'evaluated_scope': 'none',
            'risk_domain': 'disaster/surgery/accident',
            'evidence_tier': 'validated_aux',
            'stats_note': DAY_BRANCH_CXH_STATS_NOTE,
            'evidence': evidence,
            'guardrail': DAY_BRANCH_CXH_GUARDRAIL,
        }

    target_years, scope = _resolve_target_years(ctx, query_years=query_years, current_year=current_year)
    if sanxing_years is None:
        if ctx['has_pillars']:
            sx = compute_sanxing_trigger(bazi_chart, query_years=query_years, current_year=current_year)
            sanxing_year_set = {int(h['year']) for h in sx.get('hits', [])}
        else:
            sanxing_year_set = set()
    else:
        sanxing_year_set = {int(y) for y in sanxing_years}

    if b1_xing_years is None:
        b1 = compute_day_branch_xing(
            bazi_chart,
            query_years=query_years,
            current_year=current_year,
            sanxing_years=sanxing_year_set,
        )
        b1_year_set = {int(y) for y in b1.get('years', [])}
    else:
        b1_year_set = {int(y) for y in b1_xing_years}

    if k9_po_years is None:
        k9 = compute_male_day_branch_po(
            bazi_chart,
            query_years=query_years,
            current_year=current_year,
            b1_xing_years=b1_year_set,
        )
        k9_year_set = {int(y) for y in k9.get('years', [])}
    else:
        k9_year_set = {int(y) for y in k9_po_years}

    hits: List[Dict[str, Any]] = []
    for yr in target_years:
        ln_gz, age = _lookup_liunian_gz_and_age(ctx['dayun_steps'], yr)
        if len(ln_gz) < 2:
            continue
        ln_zhi = ln_gz[1]
        if ln_zhi == day_zhi:
            # 显式排除同支及辰/午/酉/亥自刑
            continue
        pair = frozenset((day_zhi, ln_zhi))
        relations: List[str] = []
        pair_names: List[str] = []
        if pair in DAY_BRANCH_CHONG_PAIRS:
            relations.append('冲')
            pair_names.append(DAY_BRANCH_CHONG_PAIRS[pair])
        if pair in DAY_BRANCH_XING_PAIRS:
            relations.append('刑')
            pair_names.append(DAY_BRANCH_XING_PAIRS[pair])
        if pair in DAY_BRANCH_HAI_PAIRS:
            relations.append('害')
            pair_names.append(DAY_BRANCH_HAI_PAIRS[pair])
        if not relations:
            continue

        b1_overlap = (yr in b1_year_set) or ('刑' in relations)
        sx_overlap = yr in sanxing_year_set
        k9_overlap = (pair == frozenset(('巳', '申'))) and (yr in k9_year_set)
        overlap_sources: List[str] = []
        if b1_overlap:
            overlap_sources.append('B1刑日支')
        if sx_overlap:
            overlap_sources.append('三刑凑齐')
        if k9_overlap:
            overlap_sources.append('K9男命巳申相破')

        rel_str = '/'.join(pair_names)
        if overlap_sources:
            risk_note = (
                f"{yr}{ln_gz}流年支{ln_zhi}与日支{day_zhi}{rel_str}（"
                f"与{'/'.join(overlap_sources)}共振，合并提示灾病/手术/意外风险，不重复叠算恐吓）"
            )
        else:
            risk_note = (
                f"{yr}{ln_gz}流年支{ln_zhi}与日支{day_zhi}{rel_str}："
                '灾病/手术/意外风险有所抬升（辅助提示，不可单条铁断重灾）'
            )

        hits.append({
            'year': yr,
            'age': age,
            'gz': ln_gz,
            'day_zhi': day_zhi,
            'ln_zhi': ln_zhi,
            'relations': relations,
            'pair_names': pair_names,
            'pair_name': rel_str,
            'b1_xing_overlap': b1_overlap,
            'sanxing_overlap': sx_overlap,
            'k9_po_overlap': k9_overlap,
            'overlap_sources': overlap_sources,
            'has_overlap': bool(overlap_sources),
            'risk_note': risk_note,
        })

    return {
        'rule_id': 'day_branch_chong_xing_hai',
        'active': bool(hits),
        'triggered': bool(hits),
        'years': [h['year'] for h in hits],
        'hits': hits,
        'evaluated_years': target_years,
        'evaluated_scope': scope,
        'risk_domain': 'disaster/surgery/accident',
        'evidence_tier': 'validated_aux',
        'stats_note': DAY_BRANCH_CXH_STATS_NOTE,
        'evidence': evidence,
        'guardrail': DAY_BRANCH_CXH_GUARDRAIL,
    }


def compute_strong_bijie_loss_year(
    bazi_chart: Optional[Dict[str, Any]],
    query_years: Optional[Union[int, Sequence[int]]] = None,
    current_year: Optional[int] = None,
    b9_years: Optional[Iterable[int]] = None,
) -> Dict[str, Any]:
    """
    V5.5 辅助规则 S2：身强（s56max 扶抑口径 strength(pillars) > 0）且流年比劫破财提示。
    严格对齐 /tmp/jz_v2_s56max/scripts/candidates.py & frozen_candidates.json B13 定义：
    原局 bazi_feats.strength(pillars) > 0 AND 流年天干或流年地支本气十神为比肩/劫财（流年类_比劫）。
    与 B9（仅男命流年天干劫财）同年重叠时标 b9_overlap=True，按共振合并提示、不重复叠算。
    """
    ctx = _extract_context(bazi_chart)
    day_gan = ctx['day_gan']
    s56_strength = (
        compute_s56max_strength(ctx['pillars'])
        if (ctx['has_pillars'] and ctx.get('hour_known', True))
        else None
    )
    is_strong = bool(ctx.get('hour_known', True) and s56_strength is not None and s56_strength > 0.0)
    evidence = {
        'discovery_oe': 1.26,
        'holdout_oe': 1.34,
        'ci95': [1.14, 1.56],
        'n_events': 308,
        'p_one_sided': 0.0014,
        'bh_q': 0.033,
        'sub_corpus_oe': {'k693': 1.52, 'tkl': 1.16, 'pdf': 1.22, 'lvshi': 1.67},
        'placebo_minus1': 0.65,
        'placebo_plus1': 0.92,
        'matches_stem_or_branch_main_qi': True,
    }
    if not is_strong or not day_gan:
        return {
            'rule_id': 'strong_bijie_loss_year',
            'active': False,
            'triggered': False,
            'applicable': is_strong,
            'is_strong_s56max': is_strong,
            's56max_strength': round(s56_strength, 4) if s56_strength is not None else None,
            'strength_definition': 's56max_fuyi_gt0',
            'years': [],
            'hits': [],
            'evaluated_years': [],
            'evaluated_scope': 'none',
            'risk_domain': 'financial_loss',
            'evidence_tier': 'validated_aux',
            'stats_note': STRONG_BIJIE_LOSS_STATS_NOTE,
            'evidence': evidence,
            'guardrail': STRONG_BIJIE_LOSS_GUARDRAIL,
        }

    target_years, scope = _resolve_target_years(ctx, query_years=query_years, current_year=current_year)
    if b9_years is None:
        b9 = compute_male_rob_wealth_year(bazi_chart, query_years=query_years, current_year=current_year)
        b9_year_set = {int(y) for y in b9.get('years', [])}
    else:
        b9_year_set = {int(y) for y in b9_years}

    hits: List[Dict[str, Any]] = []
    for yr in target_years:
        ln_gz, age = _lookup_liunian_gz_and_age(ctx['dayun_steps'], yr)
        if len(ln_gz) < 2:
            continue
        ln_gan, ln_zhi = ln_gz[0], ln_gz[1]
        gan_ss = get_shi_shen(day_gan, ln_gan)
        zhi_main_ss = get_zhi_main_shi_shen(day_gan, ln_zhi)
        gan_hit = gan_ss in BI_JIE_SS
        zhi_hit = zhi_main_ss in BI_JIE_SS
        if not (gan_hit or zhi_hit):
            continue

        if gan_hit and zhi_hit:
            match_pos = '干支'
            match_desc = f'流年干{ln_gan}({gan_ss})与支{ln_zhi}本气({zhi_main_ss})'
        elif gan_hit:
            match_pos = '干'
            match_desc = f'流年干{ln_gan}({gan_ss})'
        else:
            match_pos = '支'
            match_desc = f'流年支{ln_zhi}本气({zhi_main_ss})'

        b9_overlap = yr in b9_year_set
        if b9_overlap:
            risk_note = (
                f'{yr}{ln_gz}身强逢{match_desc}（与B9男命劫财年共振，'
                '合并提示破财/合作分财风险，不重复叠算）'
            )
        else:
            risk_note = (
                f'{yr}{ln_gz}身强逢{match_desc}：'
                '破财/意外支出风险有所抬升（辅助提示，不可单条铁断破产）'
            )

        hits.append({
            'year': yr,
            'age': age,
            'gz': ln_gz,
            'day_gan': day_gan,
            'ln_gan': ln_gan,
            'ln_zhi': ln_zhi,
            'ln_gan_ss': gan_ss,
            'ln_zhi_main_ss': zhi_main_ss,
            'match_pos': match_pos,
            's56max_strength': round(s56_strength, 4),
            'b9_overlap': b9_overlap,
            'risk_note': risk_note,
        })

    return {
        'rule_id': 'strong_bijie_loss_year',
        'active': bool(hits),
        'triggered': bool(hits),
        'applicable': True,
        'is_strong_s56max': True,
        's56max_strength': round(s56_strength, 4),
        'strength_definition': 's56max_fuyi_gt0',
        'years': [h['year'] for h in hits],
        'hits': hits,
        'evaluated_years': target_years,
        'evaluated_scope': scope,
        'risk_domain': 'financial_loss',
        'evidence_tier': 'validated_aux',
        'stats_note': STRONG_BIJIE_LOSS_STATS_NOTE,
        'evidence': evidence,
        'guardrail': STRONG_BIJIE_LOSS_GUARDRAIL,
    }


def compute_male_day_branch_po(
    bazi_chart: Optional[Dict[str, Any]],
    query_years: Optional[Union[int, Sequence[int]]] = None,
    current_year: Optional[int] = None,
    b1_xing_years: Optional[Iterable[int]] = None,
) -> Dict[str, Any]:
    """
    V5.5 辅助规则 K9：男命流年支破日支（事业波动/破财辅助提示）。
    仅限男命（gender in ('男', '乾造')）适用，女命不触发；
    严格采用与 r2_features.py PO 定义 100% 一致的 6 对相破：
    子↔酉、卯↔午、辰↔丑、未↔戌、寅↔亥、巳↔申；
    遇巳↔申与 B1 巳申相刑同年重叠时标 b1_xing_overlap=True，共振不重复叠算。
    """
    ctx = _extract_context(bazi_chart)
    gender = ctx['gender']
    day_zhi = ctx['day_zhi']
    applicable = gender in ('男', '乾造')
    evidence = {
        'discovery_oe': 1.63,
        'holdout_oe': 2.08,
        'ci95': [1.38, 3.01],
        'n_events': 187,
        'p_one_sided_lt': 0.001,
        'bh_q_lt': 0.001,
        'sub_corpus_oe': {
            'old_discovery': 1.79,
            'old_holdout': 1.72,
            'lvshi_discovery': 1.67,
            'lvshi_holdout': 2.94,
            'lnyc_holdout': 3.88,
        },
        'male_only': True,
    }
    if not applicable or not day_zhi:
        return {
            'rule_id': 'male_day_branch_po',
            'active': False,
            'triggered': False,
            'applicable': applicable,
            'years': [],
            'hits': [],
            'evaluated_years': [],
            'evaluated_scope': 'none',
            'risk_domain': 'career_volatility/financial_loss',
            'evidence_tier': 'validated_aux',
            'stats_note': MALE_DAY_BRANCH_PO_STATS_NOTE,
            'evidence': evidence,
            'guardrail': MALE_DAY_BRANCH_PO_GUARDRAIL,
        }

    target_years, scope = _resolve_target_years(ctx, query_years=query_years, current_year=current_year)
    b1_year_set = {int(y) for y in b1_xing_years} if b1_xing_years is not None else set()

    hits: List[Dict[str, Any]] = []
    for yr in target_years:
        ln_gz, age = _lookup_liunian_gz_and_age(ctx['dayun_steps'], yr)
        if len(ln_gz) < 2:
            continue
        ln_zhi = ln_gz[1]
        pair = frozenset((day_zhi, ln_zhi))
        if ln_zhi != day_zhi and pair in DAY_BRANCH_PO_PAIRS:
            pair_name = DAY_BRANCH_PO_PAIRS[pair]
            b1_overlap = (pair == frozenset(('巳', '申'))) or (yr in b1_year_set)
            if b1_overlap:
                risk_note = (
                    f'{yr}{ln_gz}男命流年支{ln_zhi}破日支{day_zhi}({pair_name}；'
                    '与B1巳申相刑共振，合并提示事业波动/破财与灾病风险，不重复叠算恐吓)'
                )
            else:
                risk_note = (
                    f'{yr}{ln_gz}男命流年支{ln_zhi}破日支{day_zhi}({pair_name}：'
                    '事业波动/离岗降职或破财风险有所抬升，不可单条铁断失业或破产)'
                )
            hits.append({
                'year': yr,
                'age': age,
                'gz': ln_gz,
                'day_zhi': day_zhi,
                'ln_zhi': ln_zhi,
                'pair_name': pair_name,
                'b1_xing_overlap': b1_overlap,
                'risk_note': risk_note,
            })

    return {
        'rule_id': 'male_day_branch_po',
        'active': bool(hits),
        'triggered': bool(hits),
        'applicable': True,
        'years': [h['year'] for h in hits],
        'hits': hits,
        'evaluated_years': target_years,
        'evaluated_scope': scope,
        'risk_domain': 'career_volatility/financial_loss',
        'evidence_tier': 'validated_aux',
        'stats_note': MALE_DAY_BRANCH_PO_STATS_NOTE,
        'evidence': evidence,
        'guardrail': MALE_DAY_BRANCH_PO_GUARDRAIL,
    }


def compute_liunian_cai(
    bazi_chart: Optional[Dict[str, Any]],
    query_years: Optional[Union[int, Sequence[int]]] = None,
    current_year: Optional[int] = None,
) -> Dict[str, Any]:
    """
    规则 2：流年财星双向规律。
    - 流年地支本气为财星（正财/偏财）-> 结婚窗口期增益（1.19x / 1.32x / 1.24x 三库一致）；
    - 流年天干为财星（正财/偏财）-> 离婚风险下降（0.68x / 0.69x）。
    """
    ctx = _extract_context(bazi_chart)
    day_gan = ctx['day_gan']
    if not day_gan:
        return {
            'rule_id': 'liunian_cai',
            'triggered': False,
            'marriage_window_boost': False,
            'lower_divorce_risk': False,
            'marriage_boost_years': [],
            'lower_divorce_years': [],
            'evaluated_years': [],
            'evaluated_scope': 'none',
            'evidence': {
                'marriage_window_or': [1.19, 1.32, 1.24],
                'divorce_risk_or': [0.68, 0.69],
            },
        }

    target_years, scope = _resolve_target_years(ctx, query_years=query_years, current_year=current_year)
    marriage_boost_years: List[Dict[str, Any]] = []
    lower_divorce_years: List[Dict[str, Any]] = []

    for yr in target_years:
        ln_gz, age = _lookup_liunian_gz_and_age(ctx['dayun_steps'], yr)
        if len(ln_gz) < 2:
            continue
        ln_gan, ln_zhi = ln_gz[0], ln_gz[1]
        gan_ss = get_shi_shen(day_gan, ln_gan)
        zhi_main_gan = ZHI_MAIN_GAN.get(ln_zhi, '')
        zhi_main_ss = get_shi_shen(day_gan, zhi_main_gan)

        if zhi_main_ss in CAI_SS:
            marriage_boost_years.append({
                'year': yr,
                'age': age,
                'gan_zhi': ln_gz,
                'zhi': ln_zhi,
                'zhi_main_gan': zhi_main_gan,
                'zhi_main_ss': zhi_main_ss,
            })
        if gan_ss in CAI_SS:
            lower_divorce_years.append({
                'year': yr,
                'age': age,
                'gan_zhi': ln_gz,
                'gan': ln_gan,
                'gan_ss': gan_ss,
            })

    return {
        'rule_id': 'liunian_cai',
        'triggered': bool(marriage_boost_years or lower_divorce_years),
        'marriage_window_boost': bool(marriage_boost_years),
        'lower_divorce_risk': bool(lower_divorce_years),
        'marriage_boost_years': marriage_boost_years,
        'lower_divorce_years': lower_divorce_years,
        'evaluated_years': target_years,
        'evaluated_scope': scope,
        'evidence': {
            'marriage_window_or': [1.19, 1.32, 1.24],
            'divorce_risk_or': [0.68, 0.69],
        },
        'guardrail': '流年支本气见财星为婚期窗口温和增益、流年干透财星为离异风险温和缓释，均属参考乘数，须叠紫微婚期共振与大运体用。',
    }


def compute_female_24_40_marriage_risk(
    bazi_chart: Optional[Dict[str, Any]],
    current_year: Optional[int] = None,
) -> Dict[str, Any]:
    """
    规则 3A：女命 24–40 岁大运婚变风险双标尺。
    检查覆盖 24–40 岁区间的大运：
    - 大运天干透伤官（+13.1pp 发现 / +6.4pp 留出）；
    - 大运地支伏吟日支（+22.4pp 发现 / +7.2pp 留出）。
    """
    ctx = _extract_context(bazi_chart)
    gender = ctx['gender']
    cur_yr = int(current_year if current_year is not None else datetime.now().year)

    if gender != '女':
        return {
            'rule_id': 'female_24_40_marriage_risk',
            'applicable': False,
            'triggered': False,
            'has_dayun_shangguan': False,
            'has_dayun_fuyin': False,
            'dayun_shangguan_steps': [],
            'dayun_fuyin_steps': [],
            'evidence': {
                'dayun_shangguan_pp': [13.1, 6.4],
                'dayun_fuyin_pp': [22.4, 7.2],
            },
            'guardrail': '仅限女命适用；男命 24–40 岁伏吟日支在现代样本中反向偏稳，不得套用。',
        }

    day_gan = ctx['day_gan']
    day_zhi = ctx['day_zhi']
    sg_steps: List[Dict[str, Any]] = []
    fy_steps: List[Dict[str, Any]] = []

    if ctx['dayun_steps']:
        for step in ctx['dayun_steps']:
            if not isinstance(step, dict) or step.get('is_childhood'):
                continue
            gz, dy_gan, dy_zhi = _get_step_gz(step)
            if not gz:
                continue
            sa = step.get('start_age')
            ea = step.get('end_age')
            if sa is None or ea is None:
                continue
            if not (int(ea) >= 24 and int(sa) <= 40):
                continue
            sy = step.get('start_year')
            ey = step.get('end_year')
            unentered = bool(sy is not None and int(sy) > cur_yr)
            dy_gan_ss = str(step.get('gan_shi_shen') or '') or (get_shi_shen(day_gan, dy_gan) if day_gan else '')
            entry = {
                'gan_zhi': gz,
                'start_age': int(sa),
                'end_age': int(ea),
                'start_year': int(sy) if sy is not None else None,
                'end_year': int(ey) if ey is not None else None,
                'unentered': unentered,
                'label': f"{int(sa)}-{int(ea)}岁{gz}",
            }
            if dy_gan_ss == '伤官':
                sg_steps.append(entry)
            if day_zhi and dy_zhi == day_zhi:
                fy_steps.append(entry)
    else:
        # 轻量信号模式回退：读取 bazi_signals['dy24_40_fuyin']
        raw_fy = ctx['ba'].get('dy24_40_fuyin') or []
        unentered_all = bool(ctx['ba'].get('dy24_40_fuyin_unentered'))
        for lbl in raw_fy:
            fy_steps.append({
                'gan_zhi': str(lbl)[-2:] if len(str(lbl)) >= 2 else '',
                'start_age': None,
                'end_age': None,
                'start_year': None,
                'end_year': None,
                'unentered': unentered_all,
                'label': str(lbl),
            })

    return {
        'rule_id': 'female_24_40_marriage_risk',
        'applicable': True,
        'triggered': bool(sg_steps or fy_steps),
        'has_dayun_shangguan': bool(sg_steps),
        'has_dayun_fuyin': bool(fy_steps),
        'dayun_shangguan_steps': sg_steps,
        'dayun_fuyin_steps': fy_steps,
        'evidence': {
            'dayun_shangguan_pp': [13.1, 6.4],
            'dayun_fuyin_pp': [22.4, 7.2],
        },
        'guardrail': '女命 24–40 岁大运透伤官或伏吟日支提升婚变风险；若标注尚未入运，只提示未来该运高危，不得据此断当下已离。',
    }


def compute_marriage_myth_guardrails(bazi_chart: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """
    规则 3B：现代已证伪婚姻旧口诀护栏。
    检出以下在现代数据中反而显示更高婚姻稳定度的格局：
    - 男·原局无财星
    - 伤官见官双透
    - 透正官
    - 伤官佩印
    - 男·24-40伏吟日支
    """
    ctx = _extract_context(bazi_chart)
    gender = ctx['gender']
    day_zhi = ctx['day_zhi']
    stem_ss_set = {ss for _, _, ss in ctx['natal_stems_other'] if ss}
    ss_ming = ctx['ss_ming']

    patterns: List[str] = []
    details: List[Dict[str, str]] = []

    if ctx['has_pillars']:
        # 1. 男·原局无财星（明字+本气无正偏财）
        if gender == '男' and not (ss_ming & CAI_SS):
            patterns.append('男·原局无财星')
            details.append({
                'pattern': '男·原局无财星',
                'note': '现代样本中男命原局无财星婚姻稳定度高于基准，不得误判克妻/难婚/必离。',
            })

        # 2. 伤官见官双透（年/月/时天干同时明透伤官与正官）
        if '伤官' in stem_ss_set and '正官' in stem_ss_set:
            patterns.append('伤官见官双透')
            details.append({
                'pattern': '伤官见官双透',
                'note': '现代样本中伤官见官双透婚姻稳定度反而高于基准，不得按古诀误扣婚分。',
            })

        # 3. 透正官（年/月/时天干明透正官）
        if '正官' in stem_ss_set:
            patterns.append('透正官')
            details.append({
                'pattern': '透正官',
                'note': '天干透正官在现代数据中偏向婚姻稳定，不得误判婚灾。',
            })

        # 4. 伤官佩印（明透伤官见印 或 明透印见本气伤官）
        has_sg_peiyin = (
            ('伤官' in stem_ss_set and bool(ss_ming & YIN_XIAO_SS))
            or ('伤官' in ss_ming and bool(stem_ss_set & YIN_XIAO_SS))
        )
        if has_sg_peiyin:
            patterns.append('伤官佩印')
            details.append({
                'pattern': '伤官佩印',
                'note': '伤官佩印在现代数据中婚姻稳定度偏高，不得因见伤官误判婚变。',
            })

        # 5. 男·24-40伏吟日支
        if gender == '男' and day_zhi:
            male_fy = []
            for step in ctx['dayun_steps']:
                if not isinstance(step, dict) or step.get('is_childhood'):
                    continue
                gz, _, dy_zhi = _get_step_gz(step)
                sa, ea = step.get('start_age'), step.get('end_age')
                if gz and sa is not None and ea is not None and int(ea) >= 24 and int(sa) <= 40:
                    if dy_zhi == day_zhi:
                        male_fy.append(f"{int(sa)}-{int(ea)}岁{gz}")
            if not male_fy and ctx['ba'].get('dy24_40_fuyin'):
                male_fy = list(ctx['ba']['dy24_40_fuyin'])
            if male_fy:
                patterns.append('男·24-40伏吟日支')
                details.append({
                    'pattern': '男·24-40伏吟日支',
                    'note': f"男命 24–40 岁伏吟日支({'/'.join(male_fy)})在现代样本中反向偏稳，不得套用女命伏吟扣分。",
                })
    elif gender == '男' and ctx['ba'].get('dy24_40_fuyin'):
        patterns.append('男·24-40伏吟日支')
        details.append({
            'pattern': '男·24-40伏吟日支',
            'note': '男命 24–40 岁伏吟日支在现代样本中反向偏稳，不得套用女命伏吟扣分。',
        })

    guardrail_note = (
        f"现代实证护栏：原局见「{'、'.join(patterns)}」，上述格局在现代数据中婚姻稳定度高于基准，不得按旧口诀误扣婚分或硬断婚灾。"
        if patterns
        else ''
    )

    return {
        'rule_id': 'marriage_myth_guardrails',
        'triggered': bool(patterns),
        'patterns_detected': patterns,
        'details': details,
        'guardrail_note': guardrail_note,
    }


def compute_siku_floor(bazi_chart: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """
    规则 4：四库托底律（辰戌丑未 >= 2）。
    仅托底线（普通→小康，+12.3pp 发现 / +8.8pp 留出），必须携带 floor_only=True 与 cannot_override_yintou_cap=True。
    """
    ctx = _extract_context(bazi_chart)
    positions: List[str] = []
    for idx, z in ctx['natal_branches']:
        if z in SIKU_BRANCHES:
            positions.append(f'{POS_NAMES[idx]}支{z}')
    count = len(positions)

    stem_ss_set = {ss for _, _, ss in ctx['natal_stems_other']}
    yin_tou_present = bool(ctx['ba'].get('yin_tou_gan')) or bool(stem_ss_set & YIN_XIAO_SS)

    return {
        'rule_id': 'siku_floor',
        'triggered': count >= 2,
        'count': count,
        'positions': positions,
        'floor_only': True,
        'cannot_override_yintou_cap': True,
        'yin_tou_present': yin_tou_present,
        'evidence': {
            'lift_discovery_pp': 12.3,
            'lift_holdout_pp': 8.8,
        },
        'guardrail': '四库≥2仅托底线（普通→小康），不得据此突破「印透压上限」或忽略破财流运去猜高管/大赚/无卡债。',
    }


def _compute_cai_duo_fallback(ctx: Dict[str, Any]) -> bool:
    """当输入为未附带 bazi_analysis 的轻量命盘时，使用与 bazi_pan.py 相同口径判定真·财多身弱。"""
    if not ctx['has_pillars']:
        return False
    pillars = ctx['pillars']
    day_gan = ctx['day_gan']
    day_wx = GAN_WX[day_gan]
    yin_wx = next(k for k, v in WX_GEN.items() if v == day_wx)

    # 五行能量权重估算（同 bazi_pan._analyze_wuxing）
    wx_score = {w: 0.0 for w in ('木', '火', '土', '金', '水')}
    for p in pillars:
        g = str(p.get('gan') or '')
        z = str(p.get('zhi') or '')
        if g in GAN_WX:
            wx_score[GAN_WX[g]] += 1.0
        hgs = ZHI_HIDE_GANS.get(z, ())
        weights = HIDE_GAN_WEIGHTS.get(len(hgs), (1.0,))
        for hg, w in zip(hgs, weights):
            wx_score[GAN_WX[hg]] += w
    total_wx = sum(wx_score.values()) or 1.0
    help_pct = 100.0 * (wx_score[day_wx] + wx_score[yin_wx]) / total_wx

    month_z = str(pillars[1].get('zhi') or '')
    month_main_ss = get_zhi_main_shi_shen(day_gan, month_z)
    de_ling = month_main_ss in (BI_JIE_SS | YIN_XIAO_SS)

    has_benqi_root = False
    has_any_root = False
    has_yin_root = False
    tou_bi_yin = any(ss in (BI_JIE_SS | YIN_XIAO_SS) for _, _, ss in ctx['natal_stems_other'])
    for p in pillars:
        z = str(p.get('zhi') or '')
        for c_idx, hg in enumerate(ZHI_HIDE_GANS.get(z, ())):
            ss = get_shi_shen(day_gan, hg)
            if ss in BI_JIE_SS:
                has_any_root = True
                if c_idx == 0:
                    has_benqi_root = True
            elif ss in YIN_XIAO_SS and c_idx == 0:
                has_yin_root = True

    cong_gate = (
        (not has_any_root and not has_yin_root and not de_ling and help_pct < 20.0)
        or (not has_benqi_root and not de_ling and help_pct < 26.0 and not tou_bi_yin)
    )
    yin_ming_cnt = sum(1 for _, _, ss in ctx['natal_stems_other'] if ss in YIN_XIAO_SS) + sum(
        1 for _, z in ctx['natal_branches'] if get_zhi_main_shi_shen(day_gan, z) in YIN_XIAO_SS
    )
    cai_in_chart = bool(ctx['ss_all'] & CAI_SS)
    return bool(
        not cong_gate
        and not has_benqi_root
        and not de_ling
        and yin_ming_cnt < 2
        and cai_in_chart
        and help_pct < 42.0
    )


def compute_zhen_caiduo_shenruo(bazi_chart: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """
    规则 5：真·财多身弱。
    - 偏向稳雇/上班族倾向（+14.0pp 发现 / +18.8pp 留出）；
    - 硬封顶高富宣称（0/46 上小富+）；
    - 显式不豁免破财流运与现金流/卡债风险。
    """
    ctx = _extract_context(bazi_chart)
    ba = ctx['ba']
    if 'cai_duo_shen_ruo' in ba:
        triggered = bool(ba['cai_duo_shen_ruo'])
    else:
        triggered = _compute_cai_duo_fallback(ctx)

    return {
        'rule_id': 'zhen_caiduo_shenruo',
        'triggered': triggered,
        'favors_employed_career': triggered,
        'caps_high_wealth': triggered,
        'exempts_cashflow_debt_risk': False,
        'evidence': {
            'employed_lift_discovery_pp': 14.0,
            'employed_lift_holdout_pp': 18.8,
            'high_wealth_rate': '0/46',
        },
        'guardrail': '真·财多身弱偏向稳雇/上班族并硬排除小富及以上，但绝不豁免破财流运与现金流/卡债风险，亦不得断必负债。',
    }


def compute_piancai_revealed(bazi_chart: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """
    规则 6：天干明透偏财。
    本科及以上学历概率基准下调（-9.0pp 发现 / -16.1pp 留出）。
    """
    ctx = _extract_context(bazi_chart)
    positions = [
        f'{POS_NAMES[idx]}干{g}'
        for idx, g, ss in ctx['natal_stems_other']
        if ss == '偏财'
    ]
    return {
        'rule_id': 'piancai_revealed',
        'triggered': bool(positions),
        'positions': positions,
        'evidence': {
            'edu_delta_discovery_pp': -9.0,
            'edu_delta_holdout_pp': -16.1,
        },
        'guardrail': '天干透偏财使本科及以上学历统计基准下调，但须结合出生年代与现实教育起点，不可铁断无学历。',
    }


# ===================================================================
# 极值多信号软放行闸门（>=2 独立强信号共振 + 软折减压顶评估，非 0% 硬排）
# ===================================================================

_YEAR_4DIGIT_RE = re.compile(r'(?<!\d)(19\d{2}|20\d{2})(?!\d)')
_QIANYI_EXPLICIT_LUCUN_RE = re.compile(
    r'迁移(?:宫)?(?:[·\s:：,，\[\]()（）]{0,6}(?:见|坐|有|含))?禄存'
)
_QIANYI_LINE_HEAD_RE = re.compile(
    r'^(?:[-*•]\s*)?(?:[甲乙丙丁戊己庚辛壬癸][子丑寅卯辰巳午未申酉戌亥]\s+)?迁移(?:宫)?(?:\[[^\]]*\])?(?:\s*\([^)]*\))?[\s:：|]'
)


def _detect_qianyi_lucun_in_text(digest: str) -> bool:
    """从紫微文本摘要中识别「天盘·迁移宫见禄存」，排除「→迁移」等跨宫飞化误判。"""
    if not digest or '禄存' not in digest or '迁移' not in digest:
        return False
    for raw_line in digest.splitlines():
        line = raw_line.strip()
        if '迁移' not in line or '禄存' not in line:
            continue
        if _QIANYI_EXPLICIT_LUCUN_RE.search(line):
            return True
        if _QIANYI_LINE_HEAD_RE.match(line):
            if re.search(r'辅禄[^\n|]*禄存', line):
                return True
            head_before_fly = re.split(r'\|\s*(?:生年|离|向|收向|自化)', line, maxsplit=1)[0]
            if '禄存' in head_before_fly:
                return True
    return False


def _detect_qianyi_lucun_in_palaces(palaces: Any) -> bool:
    """兼容 dict 或 list 形态的结构化宫位列表检测迁移见禄存。"""
    if isinstance(palaces, dict):
        qy = palaces.get('迁移') or palaces.get('迁移宫')
        if qy is not None:
            return '禄存' in json.dumps(qy, ensure_ascii=False)
    elif isinstance(palaces, list):
        for item in palaces:
            if isinstance(item, dict) and str(item.get('name') or '').strip() in ('迁移', '迁移宫'):
                return '禄存' in json.dumps(item, ensure_ascii=False)
    return False


def _extract_birth_year(ctx: Dict[str, Any]) -> Optional[int]:
    """从 bazi_chart（meta.year / 公历 / 农历年 / 大运推算结合年柱）稳健提取出生年份。"""
    chart = ctx.get('chart') or {}
    meta = chart.get('meta') if isinstance(chart.get('meta'), dict) else {}

    for raw_val in (chart.get('birth_year'), chart.get('year'), meta.get('year')):
        if raw_val is None or isinstance(raw_val, bool):
            continue
        try:
            y = int(raw_val)
            if 1900 <= y <= 2100:
                return y
        except (TypeError, ValueError):
            pass

    for raw_str in (
        chart.get('公历'),
        meta.get('solar_iso'),
        meta.get('solar_str'),
        chart.get('农历年'),
        chart.get('农历'),
        chart.get('年柱') if isinstance(chart.get('年柱'), str) else None,
    ):
        if not raw_str:
            continue
        m = _YEAR_4DIGIT_RE.search(str(raw_str))
        if m:
            y = int(m.group(1))
            if 1900 <= y <= 2100:
                return y

    # 若有大运起运年份与起运虚岁，可定位世纪并用年柱干支精确对齐
    year_gz = ''
    pillars = ctx.get('pillars') or []
    if len(pillars) == 4:
        g0 = str(pillars[0].get('gan') or '')
        z0 = str(pillars[0].get('zhi') or '')
        if g0 and z0:
            year_gz = g0 + z0
    for step in ctx.get('dayun_steps') or ():
        if not isinstance(step, dict):
            continue
        sy = step.get('start_year')
        sa = step.get('start_age')
        if sy is None or sa is None:
            continue
        try:
            est = int(sy) - int(sa) + 1
        except (TypeError, ValueError):
            continue
        if 1900 <= est <= 2100:
            if year_gz:
                for cand in (est, est - 1, est + 1):
                    if year_to_gan_zhi(cand) == year_gz:
                        return cand
            return est

    return None


def _parse_ziwei_summary(ziwei_summary: Any) -> Dict[str, Any]:
    """兼容 dict 或 digest 字符串两种 ziwei_summary 入参。"""
    if isinstance(ziwei_summary, dict):
        parsed = dict(ziwei_summary)
        digest = str(parsed.get('digest') or parsed.get('text') or parsed.get('ziwei_context') or '')
    elif isinstance(ziwei_summary, str):
        parsed = {}
        digest = ziwei_summary
    else:
        parsed = {}
        digest = ''

    if digest:
        if 'long_chain_ji_nei' not in parsed and 'end_in_nei' not in parsed:
            parsed['long_chain_ji_nei'] = bool(
                re.search(r'长连环忌终[^\n]*六内', digest)
            )
        if 'fumu_fly_d_nei' not in parsed:
            parsed['fumu_fly_d_nei'] = bool(
                re.search(r'父母(?:宫)?飞D入六内', digest)
            )
        if 'zw_score' not in parsed:
            m = re.search(r'V(?:4|5(?:\.\d+)?)分\s*=\s*([+-]?\d+(?:\.\d+)?)', digest)
            if m:
                parsed['zw_score'] = float(m.group(1))
    if (
        'qianyi_lucun' not in parsed
        and 'migration_lucun' not in parsed
        and 'qianyi_has_lucun' not in parsed
    ):
        found_qy_lc = _detect_qianyi_lucun_in_palaces(parsed.get('palaces'))
        if not found_qy_lc and digest:
            found_qy_lc = _detect_qianyi_lucun_in_text(digest)
        parsed['qianyi_lucun'] = found_qy_lc
    return parsed


def evaluate_extreme_gate(
    ctx: Dict[str, Any],
    siku: Dict[str, Any],
    caiduo: Dict[str, Any],
    ziwei_parsed: Dict[str, Any],
) -> Dict[str, Any]:
    """
    极值放行多信号软闸（V5.3 软降权版，非 0% 硬排）：
    - 直接放行高阶/极值档位，需同时满足：
      1) 至少 2 条来自独立维度的强支撑信号（>=2 independent strong signals，含食伤旺>=3、天盘迁移见禄存等）；
      2) 无未化解的软折减压顶项（ceiling_vetoes，如印透压上限、真·财多身弱、官杀偏多缺印化0.45x软折减）。
    - 未通过时执行「极值软降权」（绝非 0% 硬排）：默认主看常规档 + 标出高阶/低阶同源分支，若现实起点锚点或多宫强指向高阶仍可保留。
    - 四库>=2 显式归类为仅托底线（floor-only），严禁计入极值强信号。
    """
    ba = ctx['ba']
    stem_ss_set = {ss for _, _, ss in ctx['natal_stems_other']}

    strong_signals: List[str] = []
    strong_groups = set()
    weak_or_floor_excluded: List[str] = []

    def _add_strong(group: str, label: str) -> None:
        if group not in strong_groups:
            strong_groups.add(group)
            strong_signals.append(label)

    # 1) 八字独立强信号
    if ba.get('shishang_shengcai_3'):
        _add_strong('bazi_shishang_shengcai_3', '八字·食伤生财三条件齐备')
    if ba.get('cong_gate'):
        _add_strong('bazi_cong_gate', '八字·真/假从特殊格局闸门')

    shishang_cnt = ba.get('shishang_ming_cnt')
    if shishang_cnt is None and ctx['has_pillars']:
        shishang_cnt = sum(1 for _, _, ss in ctx['natal_stems_other'] if ss in SHI_SHANG_SS) + sum(
            1 for _, z in ctx['natal_branches'] if get_zhi_main_shi_shen(ctx['day_gan'], z) in SHI_SHANG_SS
        )
    if shishang_cnt is not None and int(shishang_cnt) >= 3:
        _add_strong('bazi_shishang_wang_3', f'八字·食伤旺≥3(7字本气={int(shishang_cnt)},高富2.24x)')

    guan_cnt = ba.get('guan_ming_cnt')
    yin_cnt = ba.get('yin_ming_cnt')
    if guan_cnt is None and ctx['has_pillars']:
        guan_cnt = sum(1 for _, _, ss in ctx['natal_stems_other'] if ss in GUAN_SHA_SS) + sum(
            1 for _, z in ctx['natal_branches'] if get_zhi_main_shi_shen(ctx['day_gan'], z) in GUAN_SHA_SS
        )
    if yin_cnt is None and ctx['has_pillars']:
        yin_cnt = sum(1 for _, _, ss in ctx['natal_stems_other'] if ss in YIN_XIAO_SS) + sum(
            1 for _, z in ctx['natal_branches'] if get_zhi_main_shi_shen(ctx['day_gan'], z) in YIN_XIAO_SS
        )

    cadre_strong = (
        (guan_cnt is not None and yin_cnt is not None and guan_cnt >= 2 and yin_cnt >= 2)
        or ('官印同现' in str(ba.get('guanyin_cadre_signal') or ''))
    )
    if cadre_strong:
        _add_strong('bazi_guanyin_cadre', '八字·7字本气官印同现(管理/干部2.00x)')

    # 2) 紫微独立强信号（来自 ziwei_summary）
    if ziwei_parsed.get('long_chain_ji_nei') or ziwei_parsed.get('end_in_nei'):
        _add_strong('ziwei_long_chain_ji_nei', '紫微·天盘长连环化忌终落六内')
    if ziwei_parsed.get('fumu_fly_d_nei'):
        _add_strong('ziwei_fumu_fly_d_nei', '紫微·天盘父母宫飞D入六内')
    if (
        ziwei_parsed.get('qianyi_lucun')
        or ziwei_parsed.get('migration_lucun')
        or ziwei_parsed.get('qianyi_has_lucun')
    ):
        _add_strong('ziwei_qianyi_lucun', '紫微·天盘迁移见禄存(高富3.3x)')

    zw_score = ziwei_parsed.get('zw_score')
    if isinstance(zw_score, (int, float)) and not isinstance(zw_score, bool) and zw_score >= 2.0:
        _add_strong('ziwei_hard_cd_event', f'紫微·高危真CD/双强破象(分={zw_score:g})')

    for idx_s, ext_sig in enumerate(ziwei_parsed.get('strong_signals') or ()):
        if isinstance(ext_sig, str) and ext_sig.strip():
            _add_strong(f'ext_strong_{idx_s}_{ext_sig.strip()}', ext_sig.strip())

    # 显式排除仅托底/弱信号（919例验证四库>=2对高富仅+1.7pp p=0.395，仅托小康底线）
    if siku.get('triggered'):
        weak_or_floor_excluded.append(f"四库={siku['count']}(仅托小康底线，不计入极值强信号)")

    # 3) 软折减压顶项（保持键名 ceiling_vetoes 向后兼容，但语义为软折减而非 0% 硬排）
    ceiling_vetoes: List[str] = []
    countered_vetoes: List[str] = []

    yin_tou_gan = bool(ba.get('yin_tou_gan')) or bool(stem_ss_set & YIN_XIAO_SS)
    guanyin_both_tou = bool(ba.get('guanyin_both_tou')) or (
        bool(stem_ss_set & YIN_XIAO_SS) and bool(stem_ss_set & GUAN_SHA_SS)
    )

    # 核查 C-04 实证例外：七杀 + 偏印（杀印相生）+ 偏财 + 长连环忌入福德/父母偏财
    has_c04_counter = bool(
        ('七杀' in ctx['ss_ming'])
        and ('偏印' in ctx['ss_ming'])
        and ('偏财' in ctx['ss_ming'])
        and bool(ziwei_parsed.get('kill_yin_piancai_counter') or ziwei_parsed.get('long_chain_ji_fude_fumu'))
    )

    if caiduo.get('triggered'):
        ceiling_vetoes.append('真·财多身弱(高富概率大幅软折减，0/46上小富+)')

    if guanyin_both_tou or yin_tou_gan:
        veto_label = '官印双透/印透压上限(高阶概率软折减)' if guanyin_both_tou else '印透压上限(高阶概率软折减)'
        if has_c04_counter:
            countered_vetoes.append(f'{veto_label}（已由杀印相生+旺偏财+紫微长连环忌化解）')
        else:
            ceiling_vetoes.append(veto_label)

    if guan_cnt is not None and yin_cnt is not None and guan_cnt >= 2 and yin_cnt < 2:
        ceiling_vetoes.append('官杀偏多缺印化(高官概率软折减0.45x，非0%硬排)')

    for ext_veto in ziwei_parsed.get('ceiling_vetoes') or ():
        if isinstance(ext_veto, str) and ext_veto.strip() and ext_veto.strip() not in ceiling_vetoes:
            ceiling_vetoes.append(ext_veto.strip())

    passed = (len(strong_signals) >= 2) and (len(ceiling_vetoes) == 0)

    if passed:
        verdict = (
            f"极值放行通过（{len(strong_signals)}条独立强信号共振且无未化解软折减压顶项）："
            "可评估高阶/极值档位，同时明确给出「主概率走向 + 同源风险分支」。"
        )
    elif ceiling_vetoes and len(strong_signals) >= 2:
        verdict = (
            f"极值软降权（非0%硬排；虽有{len(strong_signals)}条独立强信号但存在软折减项：{'、'.join(ceiling_vetoes)}，"
            "默认主看常规档+标出高阶/低阶同源分支，若现实起点锚点或多宫强指向高阶仍可保留）。"
        )
    elif ceiling_vetoes:
        verdict = (
            "极值软降权（非0%硬排；未达≥2独立强信号共振，默认主看常规档+标出高阶/低阶同源分支，"
            f"若现实起点锚点或多宫强指向高阶仍可保留；当前强信号{len(strong_signals)}条，"
            f"软折减项：{'、'.join(ceiling_vetoes)}）。"
        )
    else:
        verdict = (
            "极值软降权（非0%硬排；未达≥2独立强信号共振，默认主看常规档+标出高阶/低阶同源分支，"
            f"若现实起点锚点或多宫强指向高阶仍可保留；当前强信号{len(strong_signals)}条）。"
        )

    return {
        'passed': passed,
        'required_strong_signals': 2,
        'independent_strong_signals': strong_signals,
        'ceiling_vetoes': ceiling_vetoes,
        'countered_vetoes': countered_vetoes,
        'weak_or_floor_excluded': weak_or_floor_excluded,
        'verdict': verdict,
    }


# ===================================================================
# 紧凑 Prompt 摘要块生成（严格 <= 520 字、零禁用词）
# ===================================================================

def _format_prompt_block_compact(
    probabilities: Dict[str, Dict[str, Any]],
    extreme_gate: Dict[str, Any],
    rules: Dict[str, Dict[str, Any]],
) -> str:
    p_xk = probabilities['xiaokang_floor']['calibrated_prob']
    p_emp = probabilities['career_employed']['calibrated_prob']
    p_edu = probabilities['edu_bachelor_plus']['calibrated_prob']
    p_mar = probabilities['marriage_instability']['calibrated_prob']
    mar_age_note = '(≤30岁仅看长期基线勿硬断已离)' if probabilities['marriage_instability'].get('age_guardrail') else ''

    if extreme_gate['passed']:
        gate_status = '通过（可评高阶档位，须给主概率走向+同源风险分支）'
    elif len(extreme_gate['independent_strong_signals']) >= 2 and extreme_gate['ceiling_vetoes']:
        gate_status = (
            '极值软降权（非0%硬排；存在软折减项，默认主看常规档+标出高阶/低阶同源分支，'
            '若现实起点锚点或多宫强指向高阶仍可保留）'
        )
    else:
        gate_status = (
            '极值软降权（非0%硬排；未达≥2独立强信号共振，默认主看常规档+标出高阶/低阶同源分支，'
            '若现实起点锚点或多宫强指向高阶仍可保留）'
        )
    veto_str = (
        f"，软折减:[{'/'.join(extreme_gate['ceiling_vetoes'][:2])}]"
        if extreme_gate['ceiling_vetoes']
        else ''
    )

    rule_bits: List[str] = []
    sx = rules['sanxing_trigger']
    if sx['triggered']:
        yrs = '/'.join(f"{h['year']}{h['triplet']}" for h in sx['hits'][:2])
        rule_bits.append(f"三刑引动({yrs}:防灾病手术破财)")
    elif sx['excluded_natal_complete']:
        rule_bits.append(f"原局自全{'/'.join(sx['excluded_natal_complete'])}(不按动态三刑计)")

    dbx = rules.get('day_branch_xing')
    if dbx and dbx.get('active'):
        yrs = '/'.join(str(y) for y in dbx['years'][:3])
        overlap_tag = '(与三刑共振不叠算)' if any(h.get('sanxing_overlap') for h in dbx.get('hits', [])) else ''
        rule_bits.append(f"刑日支引动({yrs}:仅限灾病外伤/交通出行,不外推婚恋){overlap_tag}")

    mrw = rules.get('male_rob_wealth_year')
    if mrw and mrw.get('active'):
        yrs = '/'.join(str(y) for y in mrw['years'][:3])
        rule_bits.append(f"男命劫财年({yrs}:仅限破财/合作分财,不外推婚恋)")

    cxh = rules.get('day_branch_chong_xing_hai')
    if cxh and cxh.get('active'):
        cxh_hits = cxh.get('hits', [])
        non_b1_hits = [h for h in cxh_hits if not h.get('b1_xing_overlap')]
        ov_parts: List[str] = []
        if any(h.get('b1_xing_overlap') for h in cxh_hits):
            ov_parts.append('B1刑')
        if any(h.get('sanxing_overlap') for h in cxh_hits):
            ov_parts.append('三刑')
        if any(h.get('k9_po_overlap') for h in cxh_hits):
            ov_parts.append('K9破')
        if non_b1_hits:
            yrs = '/'.join(str(y) for y in cxh['years'][:3])
            ov_tag = f"(与{'/'.join(ov_parts)}共振不叠算)" if ov_parts else ''
            rule_bits.append(f"日支冲刑害({yrs}:仅限灾病外伤/意外,不外推婚恋){ov_tag}")
        else:
            yrs = '/'.join(str(y) for y in cxh['years'][:2])
            rule_bits.append(f"日支冲刑害({yrs}:仅限灾病外伤/意外,不外推婚恋;与{'/'.join(ov_parts)}共振不叠算)")

    sbj = rules.get('strong_bijie_loss_year')
    if sbj and sbj.get('active'):
        yrs = '/'.join(str(y) for y in sbj['years'][:3])
        ov_tag = '(与B9共振不叠算)' if any(h.get('b9_overlap') for h in sbj.get('hits', [])) else ''
        rule_bits.append(f"身强比劫年({yrs}:仅限破财,不外推婚恋){ov_tag}")

    mpo = rules.get('male_day_branch_po')
    if mpo and mpo.get('active'):
        yrs = '/'.join(str(y) for y in mpo['years'][:3])
        ov_tag = '(与B1共振不叠算)' if any(h.get('b1_xing_overlap') for h in mpo.get('hits', [])) else ''
        rule_bits.append(f"男命破日支({yrs}:仅限事业波动/破财,不推婚恋){ov_tag}")

    lnc = rules['liunian_cai']
    if lnc['marriage_window_boost']:
        ys = '/'.join(str(x['year']) for x in lnc['marriage_boost_years'][:2])
        rule_bits.append(f"流年支财({ys}:婚窗增益)")
    if lnc['lower_divorce_risk']:
        ys = '/'.join(str(x['year']) for x in lnc['lower_divorce_years'][:2])
        rule_bits.append(f"流年干财({ys}:离险缓释)")

    f24 = rules['female_24_40_marriage_risk']
    if f24['triggered']:
        parts = []
        if f24['dayun_shangguan_steps']:
            parts.append('透伤官:' + '/'.join(s['label'] for s in f24['dayun_shangguan_steps'][:2]))
        if f24['dayun_fuyin_steps']:
            parts.append('伏吟日支:' + '/'.join(s['label'] for s in f24['dayun_fuyin_steps'][:2]))
        rule_bits.append(f"女24-40运({';'.join(parts)})")

    sk = rules['siku_floor']
    if sk['triggered']:
        cap_note = '不得破印透上限' if sk['yin_tou_present'] else '仅托底不计极值强信号'
        rule_bits.append(f"四库={sk['count']}(小康底线,{cap_note})")

    cd = rules['zhen_caiduo_shenruo']
    if cd['triggered']:
        rule_bits.append('真财多身弱(偏稳雇/压高富/不豁免现金流债险)')

    pc = rules['piancai_revealed']
    if pc['triggered']:
        rule_bits.append(f"透偏财({'/'.join(pc['positions'][:2])}:本科+下调)")

    myths = rules['marriage_myth_guardrails']
    lines = [
        '【V5.2 校准八字实证信号】',
        f"- 校准基准: 小康底线={p_xk:.0%} | 稳雇={p_emp:.0%} | 本科+={p_edu:.0%} | 婚变风险={p_mar:.0%}(与必婚解耦){mar_age_note}",
        f"- 极值放行: {gate_status}（强信号{len(extreme_gate['independent_strong_signals'])}条{veto_str}）",
        '- 实证命中: ' + ('；'.join(rule_bits) if rule_bits else '无特殊新增偏离，按常规基础率评估'),
    ]
    if myths['triggered']:
        lines.append(
            f"- 现代护栏: 见[{'、'.join(myths['patterns_detected'])}]在现代样本中婚稳偏高，不得误扣婚分。"
        )

    block = '\n'.join(lines)
    # 严守 compact 禁用词清零与 <=520 字上限
    block = (
        block.replace('严禁', '不得')
        .replace('铁律', '规则')
        .replace('真金', '硬信号')
    )
    if len(block) > 520:
        block = block[:517].rstrip('；，、| ') + '…'
    return block


# ===================================================================
# 主入口：evaluate_calibrated_signals
# ===================================================================

def evaluate_calibrated_signals(
    bazi_chart: Optional[Dict[str, Any]],
    ziwei_summary: Any = None,
    query_years: Optional[Union[int, Sequence[int]]] = None,
    calibrator_params: Optional[Dict[str, Any]] = None,
    current_year: Optional[int] = None,
) -> Dict[str, Any]:
    """
    综合计算 6 条复验八字规则、现代婚姻伪口诀护栏、各领域校准概率与极值放行闸门。
    返回可直接 JSON 序列化的结构化字典。
    """
    ctx = _extract_context(bazi_chart)
    ba = ctx['ba']
    ziwei_parsed = _parse_ziwei_summary(ziwei_summary)

    sanxing = compute_sanxing_trigger(bazi_chart, query_years=query_years, current_year=current_year)
    sanxing_years = [h['year'] for h in sanxing['hits']]
    day_branch_xing = compute_day_branch_xing(
        bazi_chart,
        query_years=query_years,
        current_year=current_year,
        sanxing_years=sanxing_years,
    )
    male_rob_wealth_year = compute_male_rob_wealth_year(
        bazi_chart,
        query_years=query_years,
        current_year=current_year,
    )
    male_day_branch_po = compute_male_day_branch_po(
        bazi_chart,
        query_years=query_years,
        current_year=current_year,
        b1_xing_years=day_branch_xing['years'],
    )
    day_branch_chong_xing_hai = compute_day_branch_chong_xing_hai(
        bazi_chart,
        query_years=query_years,
        current_year=current_year,
        sanxing_years=sanxing_years,
        b1_xing_years=day_branch_xing['years'],
        k9_po_years=male_day_branch_po['years'],
    )
    strong_bijie_loss_year = compute_strong_bijie_loss_year(
        bazi_chart,
        query_years=query_years,
        current_year=current_year,
        b9_years=male_rob_wealth_year['years'],
    )
    liunian_cai = compute_liunian_cai(bazi_chart, query_years=query_years, current_year=current_year)
    female_24_40 = compute_female_24_40_marriage_risk(bazi_chart, current_year=current_year)
    myths = compute_marriage_myth_guardrails(bazi_chart)
    siku = compute_siku_floor(bazi_chart)
    caiduo = compute_zhen_caiduo_shenruo(bazi_chart)
    piancai = compute_piancai_revealed(bazi_chart)

    rules = {
        'sanxing_trigger': sanxing,
        'day_branch_xing': day_branch_xing,
        'male_rob_wealth_year': male_rob_wealth_year,
        'day_branch_chong_xing_hai': day_branch_chong_xing_hai,
        'strong_bijie_loss_year': strong_bijie_loss_year,
        'male_day_branch_po': male_day_branch_po,
        'liunian_cai': liunian_cai,
        'female_24_40_marriage_risk': female_24_40,
        'marriage_myth_guardrails': myths,
        'siku_floor': siku,
        'zhen_caiduo_shenruo': caiduo,
        'piancai_revealed': piancai,
    }

    stem_ss_set = {ss for _, _, ss in ctx['natal_stems_other']}
    yin_tou_gan = bool(ba.get('yin_tou_gan')) or bool(stem_ss_set & YIN_XIAO_SS)
    shishang_3 = bool(ba.get('shishang_shengcai_3'))
    shishang_tou = bool(ba.get('shishang_tou_or_ling')) or bool(stem_ss_set & SHI_SHANG_SS)
    hour_known = ba.get('hour_known', True) is not False
    hour_ssc = bool(ba.get('hour_shishang_cai')) and hour_known

    # 1) xiaokang_floor（仅普通→小康底线，绝非富豪/高管上限）
    xk_raw = 0.0
    if siku['triggered']:
        xk_raw += 0.45
    if shishang_3:
        xk_raw += 0.30
    if caiduo['triggered']:
        xk_raw -= 0.35
    xk_prob, xk_method, xk_n = calibrate_domain_probability(
        'xiaokang_floor', xk_raw, base_rate=0.55, default_sample_n=DEFAULT_STUDY_N,
        calibrator_params=calibrator_params,
    )

    # 2) career_employed（稳雇/上班族倾向；官印同现/C=+2 不等同于稳雇）
    emp_raw = 0.0
    if caiduo['triggered']:
        emp_raw += 0.68
    if hour_ssc:
        emp_raw -= 0.55
    if shishang_tou:
        emp_raw -= 0.25
    if yin_tou_gan:
        emp_raw += 0.20
    emp_prob, emp_method, emp_n = calibrate_domain_probability(
        'career_employed', emp_raw, base_rate=0.48, default_sample_n=DEFAULT_TKL_N,
        calibrator_params=calibrator_params,
    )

    # 3) edu_bachelor_plus（本科及以上学历基准）
    edu_raw = 0.0
    if piancai['triggered']:
        edu_raw -= 0.55
    if yin_tou_gan:
        edu_raw += 0.18
    edu_prob, edu_method, edu_n = calibrate_domain_probability(
        'edu_bachelor_plus', edu_raw, base_rate=0.42, default_sample_n=DEFAULT_TKL_N,
        calibrator_params=calibrator_params,
    )

    # 4) marriage_instability（婚变风险信号，与「必然已婚」严格解耦；绝不因现代伪口诀扣分）
    gender = ctx['gender']
    mar_base = 0.538 if gender == '女' else (0.287 if gender == '男' else 0.410)
    mar_raw = 0.0
    if female_24_40['has_dayun_fuyin']:
        mar_raw += 0.60
    if female_24_40['has_dayun_shangguan']:
        mar_raw += 0.40
    if bool(ba.get('female_sw_sg_nocai')) and gender == '女':
        mar_raw += 0.90
    if liunian_cai['lower_divorce_risk'] and query_years is not None:
        mar_raw -= 0.35
    zw_score = ziwei_parsed.get('zw_score')
    if isinstance(zw_score, (int, float)) and not isinstance(zw_score, bool):
        mar_raw += _clamp(float(zw_score) * 0.35, -1.0, 1.5)
    mar_prob, mar_method, mar_n = calibrate_domain_probability(
        'marriage_instability', mar_raw, base_rate=mar_base, default_sample_n=DEFAULT_TKL_N,
        calibrator_params=calibrator_params,
    )

    probabilities = {
        'xiaokang_floor': {
            'raw_score': round(xk_raw, 4),
            'base_rate': 0.55,
            'calibrated_prob': xk_prob,
            'target_scope': '普通→小康底线（仅托底线，非富豪/高管上限）',
            'sample_n': xk_n,
            'calibration_method': xk_method,
            'guardrail': '仅衡量普通→小康底线；四库≥2不得突破印透压上限，也不得忽略破财流运猜高管/大赚/无卡债。',
        },
        'career_employed': {
            'raw_score': round(emp_raw, 4),
            'base_rate': 0.48,
            'calibrated_prob': emp_prob,
            'target_scope': '稳雇/上班族倾向（区分体系管理/自雇老板）',
            'sample_n': emp_n,
            'calibration_method': emp_method,
            'guardrail': '官印同现/C=+2只表体系管理或带队潜力，不等同于稳定上班族；真·财多身弱显著偏向稳雇。',
        },
        'edu_bachelor_plus': {
            'raw_score': round(edu_raw, 4),
            'base_rate': 0.42,
            'calibrated_prob': edu_prob,
            'target_scope': '本科及以上学历基准（须叠年代与现实起点）',
            'sample_n': edu_n,
            'calibration_method': edu_method,
            'guardrail': '透偏财使本科+概率下调，但须结合出生年代与家庭教育起点，不可铁断无学历。',
        },
        'marriage_instability': {
            'raw_score': round(mar_raw, 4),
            'base_rate': mar_base,
            'calibrated_prob': mar_prob,
            'target_scope': '婚变风险信号（与「必然已婚」严格解耦）',
            'sample_n': mar_n,
            'calibration_method': mar_method,
            'guardrail': '婚险S=0仅表示未检出高危离异硬象，绝不等于「必然已婚或不离」；现代稳定格局不得误扣婚分。',
        },
    }

    birth_year = _extract_birth_year(ctx)
    cur_yr = int(current_year if current_year is not None else datetime.now().year)
    if birth_year is not None:
        age = cur_yr - birth_year
        if 0 < age <= 30:
            probabilities['marriage_instability']['age_guardrail'] = (
                '命主偏年轻(≤30岁)：婚变概率为长期基线，严禁机械外推为当前已离婚（优先考虑恋爱磨合/争吵/未婚分支）'
            )

    extreme_gate = evaluate_extreme_gate(ctx, siku, caiduo, ziwei_parsed)

    rules_triggered: List[Dict[str, Any]] = []
    if sanxing['triggered']:
        rules_triggered.append({
            'rule_id': 'sanxing_trigger',
            'category': 'dynamic_risk',
            'summary': '；'.join(h['risk_note'] for h in sanxing['hits'][:3]),
            'guardrail': sanxing['guardrail'],
            'details': sanxing,
        })
    if day_branch_xing['active']:
        rules_triggered.append({
            'rule_id': 'day_branch_xing',
            'category': 'dynamic_risk_aux',
            'evidence_tier': day_branch_xing['evidence_tier'],
            'summary': '；'.join(h['risk_note'] for h in day_branch_xing['hits'][:3]),
            'guardrail': day_branch_xing['guardrail'],
            'details': day_branch_xing,
        })
    if male_rob_wealth_year['active']:
        rules_triggered.append({
            'rule_id': 'male_rob_wealth_year',
            'category': 'dynamic_wealth_hint',
            'evidence_tier': male_rob_wealth_year['evidence_tier'],
            'summary': '；'.join(h['risk_note'] for h in male_rob_wealth_year['hits'][:3]),
            'guardrail': male_rob_wealth_year['guardrail'],
            'details': male_rob_wealth_year,
        })
    if day_branch_chong_xing_hai['active']:
        rules_triggered.append({
            'rule_id': 'day_branch_chong_xing_hai',
            'category': 'dynamic_risk_aux',
            'evidence_tier': day_branch_chong_xing_hai['evidence_tier'],
            'summary': '；'.join(h['risk_note'] for h in day_branch_chong_xing_hai['hits'][:3]),
            'guardrail': day_branch_chong_xing_hai['guardrail'],
            'details': day_branch_chong_xing_hai,
        })
    if strong_bijie_loss_year['active']:
        rules_triggered.append({
            'rule_id': 'strong_bijie_loss_year',
            'category': 'dynamic_wealth_aux',
            'evidence_tier': strong_bijie_loss_year['evidence_tier'],
            'summary': '；'.join(h['risk_note'] for h in strong_bijie_loss_year['hits'][:3]),
            'guardrail': strong_bijie_loss_year['guardrail'],
            'details': strong_bijie_loss_year,
        })
    if male_day_branch_po['active']:
        rules_triggered.append({
            'rule_id': 'male_day_branch_po',
            'category': 'dynamic_career_wealth_aux',
            'evidence_tier': male_day_branch_po['evidence_tier'],
            'summary': '；'.join(h['risk_note'] for h in male_day_branch_po['hits'][:3]),
            'guardrail': male_day_branch_po['guardrail'],
            'details': male_day_branch_po,
        })
    if liunian_cai['triggered']:
        parts = []
        if liunian_cai['marriage_window_boost']:
            parts.append(f"流年支本气财星婚窗增益({len(liunian_cai['marriage_boost_years'])}年)")
        if liunian_cai['lower_divorce_risk']:
            parts.append(f"流年干透财星离异风险缓释({len(liunian_cai['lower_divorce_years'])}年)")
        rules_triggered.append({
            'rule_id': 'liunian_cai',
            'category': 'dynamic_marriage',
            'summary': '；'.join(parts),
            'guardrail': liunian_cai['guardrail'],
            'details': liunian_cai,
        })
    if female_24_40['triggered']:
        fparts = []
        if female_24_40['dayun_shangguan_steps']:
            fparts.append('大运天干透伤官:' + '/'.join(s['label'] for s in female_24_40['dayun_shangguan_steps']))
        if female_24_40['dayun_fuyin_steps']:
            fparts.append('大运地支伏吟日支:' + '/'.join(s['label'] for s in female_24_40['dayun_fuyin_steps']))
        rules_triggered.append({
            'rule_id': 'female_24_40_marriage_risk',
            'category': 'marriage_risk',
            'summary': '女命24–40岁大运：' + '；'.join(fparts),
            'guardrail': female_24_40['guardrail'],
            'details': female_24_40,
        })
    if myths['triggered']:
        rules_triggered.append({
            'rule_id': 'marriage_myth_guardrails',
            'category': 'myth_guardrail',
            'summary': f"现代婚稳护栏：{'、'.join(myths['patterns_detected'])}",
            'guardrail': myths['guardrail_note'],
            'details': myths,
        })
    if siku['triggered']:
        rules_triggered.append({
            'rule_id': 'siku_floor',
            'category': 'wealth_floor',
            'summary': f"四库={siku['count']}({'、'.join(siku['positions'])})：仅托小康底线，不得突破印透上限",
            'guardrail': siku['guardrail'],
            'details': siku,
        })
    if caiduo['triggered']:
        rules_triggered.append({
            'rule_id': 'zhen_caiduo_shenruo',
            'category': 'career_wealth_cap',
            'summary': '真·财多身弱：偏稳雇/上班族、封顶高富宣称、不豁免现金流与负债风险',
            'guardrail': caiduo['guardrail'],
            'details': caiduo,
        })
    if piancai['triggered']:
        rules_triggered.append({
            'rule_id': 'piancai_revealed',
            'category': 'education_baseline',
            'summary': f"天干透偏财({'、'.join(piancai['positions'])})：本科及以上学历概率下调",
            'guardrail': piancai['guardrail'],
            'details': piancai,
        })

    prompt_block_compact = _format_prompt_block_compact(probabilities, extreme_gate, rules)

    return {
        'version': CALIBRATION_VERSION,
        'probabilities': probabilities,
        'extreme_gate': extreme_gate,
        'rules': rules,
        'day_branch_xing': day_branch_xing,
        'male_rob_wealth_year': male_rob_wealth_year,
        'day_branch_chong_xing_hai': day_branch_chong_xing_hai,
        'strong_bijie_loss_year': strong_bijie_loss_year,
        'male_day_branch_po': male_day_branch_po,
        'rules_triggered': rules_triggered,
        'prompt_block_compact': prompt_block_compact,
    }


# ===================================================================
# app.py 兼容辅助：从 bazi_chart / bazi_text / bazi_signals 恢复标准命盘
# ===================================================================

@lru_cache(maxsize=64)
def _cached_pa_pan_from_solar(
    gender: str,
    year: int,
    month: int,
    day: int,
    hour: int,
    minute: int,
) -> Optional[Dict[str, Any]]:
    try:
        from bazi_pan import pa_pan
        return pa_pan(
            gender=gender,
            year=year,
            month=month,
            day=day,
            hour=hour,
            minute=minute,
            include_liuyue=False,
        )
    except Exception:
        return None


def resolve_bazi_chart(
    bazi_chart: Optional[Dict[str, Any]] = None,
    bazi_text: str = '',
    bazi_signals: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """
    为 app.py 提供无痛向后兼容的命盘解析：
    1) 若调用方已传入完整/精简 bazi_chart，直接使用；
    2) 否则若 bazi_text 包含 format_result 公历时间戳与性别，经 LRU 缓存调用 pa_pan 还原精确命盘；
    3) 否则尝试直接从 bazi_text 解析四柱与大运干支表，并合并 bazi_signals；
    4) 否则若仅传入 bazi_signals，构建信号级降级字典；若全空则返回 None。
    """
    if isinstance(bazi_chart, dict) and bazi_chart:
        return bazi_chart

    text = str(bazi_text or '')
    bs = bazi_signals if isinstance(bazi_signals, dict) else {}
    gender = str(bs.get('gender') or '').strip()
    if not gender:
        if '坤造' in text or '元女' in text:
            gender = '女'
        elif '乾造' in text or '元男' in text:
            gender = '男'

    m_solar = _SOLAR_RE.search(text)
    if m_solar and gender in ('男', '女'):
        y, mo, d, h, mi = (int(m_solar.group(i)) for i in range(1, 6))
        chart = _cached_pa_pan_from_solar(gender, y, mo, d, h, mi)
        if chart is not None:
            if bs:
                merged_ba = dict(chart.get('bazi_analysis') or {})
                merged_ba.update({k: v for k, v in bs.items() if k != 'gender'})
                chart = dict(chart)
                chart['bazi_analysis'] = merged_ba
            return chart

    # 从纯文本四柱表与大运表解析
    pillar_matches = {m.group(1): (m.group(3), m.group(4)) for m in _PILLAR_LINE_RE.finditer(text)}
    if all(k in pillar_matches for k in PILLAR_CN_KEYS):
        day_gan, day_zhi = pillar_matches['日柱']
        pillars_list = []
        for idx, cn_key in enumerate(PILLAR_CN_KEYS):
            g, z = pillar_matches[cn_key]
            pillars_list.append({
                'name': cn_key,
                'gan': g,
                'zhi': z,
                'pillar': g + z,
                'shi_shen_gan': '日主' if idx == 2 else get_shi_shen(day_gan, g),
                'cang_gan_list': [
                    {'gan': hg, 'shi_shen': get_shi_shen(day_gan, hg)}
                    for hg in ZHI_HIDE_GANS.get(z, ())
                ],
            })
        steps = []
        for idx_s, dm in enumerate(_DAYUN_LINE_RE.finditer(text), start=1):
            sa, ea, sy, ey, gz = int(dm.group(1)), int(dm.group(2)), int(dm.group(3)), int(dm.group(4)), dm.group(5)
            steps.append({
                'index': idx_s,
                'is_childhood': False,
                'gan_zhi': gz,
                'gan': gz[0],
                'zhi': gz[1],
                'gan_shi_shen': get_shi_shen(day_gan, gz[0]),
                'start_age': sa,
                'end_age': ea,
                'start_year': sy,
                'end_year': ey,
            })
        fallback_chart: Dict[str, Any] = {
            '性别': gender,
            '日主': {'天干': day_gan, '地支': day_zhi},
            'pillars_list': pillars_list,
            '大运': {'steps': steps},
            'bazi_analysis': dict(bs),
        }
        if m_solar:
            fallback_chart['公历'] = m_solar.group(0)
        return fallback_chart

    if bs or text.strip():
        return {
            '性别': gender,
            'bazi_analysis': dict(bs),
        }
    return None


# ===================================================================
# V5.6 纯本地年度风险参考时间轴（Phase 2D 两档 6 规则 + 年龄过滤 + hour_known 适配）
# ===================================================================

HOUR_UNKNOWN_GUARDRAIL_NOTE = '没填出生时辰：要是晚上23点后出生的，出生日那一柱可能会往后推一天'

RISK_TIMELINE_WHITELIST_SPECS: Dict[str, Dict[str, Any]] = {
    'S1': {
        'id': 'S1',
        'tier': 'primary',
        'domain': 'body',
        'plain': '以前老数据里，碰上这种年份，生病或磕碰受伤的记录多一点。',
        'ratio': 1.27,
        'ratio_label': '老数据里比平时多出的参考值（不是算你个人会不会遇到）',
        'ci': [1.10, 1.43],
        'sample_n': '1,292人 / 472件事件',
        'scope': '老数据看的是这一年容易碰上生病或外伤，没细分成具体哪一种',
        'basis': '老数据观察/期望比 1.27（0.95置信区间 1.10–1.43，1,292人 / 472件事件；冲/刑/害日支，不含自刑）；非个人概率；原汇总未详述控龄方法',
        'guardrail': '只看生病或外伤这一大类，不能拿来猜具体什么病，也和感情家事无关；没亮提示的年份不代表就平安无事',
        'cross_corpus_note': '两千多份老数据里偏高，换到吕氏新库方向也偏高但没那么稳，平时多留个心就行。',
    },
    'S2': {
        'id': 'S2',
        'tier': 'primary',
        'domain': 'money',
        'plain': '以前老数据里，碰上这种年份，花大钱或破财的记录多一点（只针对一部分命盘格局）。',
        'ratio': 1.34,
        'ratio_label': '老数据里比平时多出的参考值（不是算你个人会不会遇到）',
        'ci': [1.14, 1.56],
        'sample_n': '1,292人 / 308件事件',
        'scope': '老数据只看破财和意外开销，只在 18 岁以后显示',
        'basis': '老数据观察/期望比 1.34（0.95置信区间 1.14–1.56，1,292人 / 308件事件；身强且流年干或支本气比劫）；非个人概率；原汇总未详述控龄方法',
        'guardrail': '只看钱财开销，不能拿来猜身体或感情；只在 18 岁以后显示，没亮提示也不代表不会破财',
        'cross_corpus_note': '两千多份老数据和吕氏库里都偏高，但之前看过吕氏资料，不算全新考试；把存疑的人去掉后就没那么稳了，当个参考就行。',
    },
    'K9': {
        'id': 'K9',
        'tier': 'primary',
        'domain': 'work',
        'plain': '以前老数据里，对男性来说，碰上这种年份，换岗丢工作、降职或破财的记录多一点。',
        'ratio': 2.08,
        'ratio_label': '老数据里比平时多出的参考值（不是算你个人会不会遇到）',
        'ci': [1.38, 3.01],
        'sample_n': '187件事件（三库135/42/10）',
        'scope': '老数据把换岗、降职和破财合在一起算，只针对男性，只在 18 岁以后显示',
        'basis': '老数据观察/期望比 2.08（0.95置信区间 1.38–3.01，187件事件；男命破日支）；非个人概率；原汇总未详述控龄方法',
        'guardrail': '只针对男性，且换岗、降职、破财是合在一起看的，不能拆开单猜某一件，也不适用于女性；只在 18 岁以后显示，没亮提示也不代表绝对稳当',
        'cross_corpus_note': '两千多份老数据和吕氏库里都偏高，但之前看过吕氏资料，不算全新考试；把存疑的人去掉后剩的样本偏少，当个参考就行。',
    },
    'liunian_cai_branch': {
        'id': 'liunian_cai_branch',
        'tier': 'aux',
        'domain': 'love',
        'plain': '以前老数据里，这种年份结婚的人多一点；但只数了有没有结婚，分不出过得好不好，换一批新数据也没再测出来。',
        'ratio': None,
        'ratio_label': '老数据汇总参考值（不是算你个人会不会遇到）',
        'ci': None,
        'sample_n': 'TKL发现500 / 留出183 / PDF990 884',
        'scope': '老数据只数了有没有结婚，不区分男女，只在 18–42 岁显示',
        'basis': '三库汇总 OR 1.19 / 1.32 / 1.24（仅查流年地支本气正偏财，无逐年分母，非个人概率）',
        'guardrail': '只当温和参考，不能单靠这一条就说这年会结婚，也不分感情好坏；只在 18–42 岁显示',
        'cross_corpus_note': '两千多份老数据里偏高，换到吕氏新库没再测出来，当个温和参考就行。',
    },
    'M-02': {
        'id': 'M-02',
        'tier': 'aux',
        'domain': 'love',
        'plain': '以前老数据里，18–42 岁碰上这种年份，头一回结婚的人多一点；但只数了有没有结婚，分不出过得好不好，换一批新数据也没再测出来。',
        'ratio': 1.34,
        'ratio_label': '老数据里比平时多出的参考值（不是算你个人会不会遇到）',
        'ci': None,
        'sample_n': '475例首婚（控年龄）',
        'scope': '老数据只数 18–42 岁头一回结婚的年份，分不出感情好坏',
        'basis': '475例首婚控年龄统计：发现 1.33 / 留出 1.34（18–42岁八字年龄，流年干或支本气透男财/女官，非个人概率）',
        'guardrail': '只当 18–42 岁的温和参考，不能拿这一条锁死哪一年结婚，也不分感情好坏',
        'cross_corpus_note': '两千多份老数据里偏高，换到吕氏新库没再测出来，当个温和参考就行。',
    },
    'B9': {
        'id': 'B9',
        'tier': 'aux',
        'domain': 'money',
        'plain': '以前老数据里，对男性来说，碰上这种年份，合伙分钱或意外花钱的记录多一点；不过这条证据比较弱，也有可能只是巧合。',
        'ratio': 1.27,
        'ratio_label': '老数据参考值（波动较大，不是算你个人会不会遇到）',
        'ci': [0.73, 2.07],
        'sample_n': 'R2留出143人年 / R3外部157件事件',
        'scope': '老数据看的是合伙分钱或意外花销，只针对男性，证据偏弱',
        'basis': 'R2留出 1.27（区间 0.73–2.07 跨 1），R3外部 157 件事件 1.50（区间 0.95–2.26；男命流年干劫财）；证据偏弱，非个人概率',
        'guardrail': '只针对男性，而且这条参考很弱，不能用于女性，更不能单凭这一条就说会破产；只在 18 岁以后显示',
        'cross_corpus_note': '两千多份老数据里略偏高，换到吕氏新库波动比较大、不算稳，随便参考一下就行。',
    },
}


def _normalize_timeline_gender(raw_gender: Optional[str]) -> Optional[str]:
    if raw_gender is None:
        return None
    val = str(raw_gender).strip()
    if not val:
        return None
    low = val.lower()
    if val in ('男', '乾造') or low in ('male', 'm'):
        return '男'
    if val in ('女', '坤造') or low in ('female', 'f'):
        return '女'
    return val


def _normalize_hour_known_flag(raw: Any, default: bool = True) -> bool:
    if raw is None:
        return default
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)):
        return bool(raw)
    s = str(raw).strip().lower()
    if s in ('false', '0', 'no', 'off', 'f', 'n'):
        return False
    if s in ('true', '1', 'yes', 'on', 't', 'y', ''):
        return True
    return default


def _make_timeline_signal(
    rule_id: str,
    *,
    trigger_detail: str,
    overlap_ids: List[str],
    sub_notes: Optional[List[Dict[str, Any]]] = None,
    hour_known: bool = True,
) -> Dict[str, Any]:
    spec = RISK_TIMELINE_WHITELIST_SPECS[rule_id]
    guardrail = spec['guardrail']
    if rule_id == 'B9' and overlap_ids:
        guardrail = f"{guardrail}；同一年里还碰上了 {'/'.join(overlap_ids)}，合并算一条提醒，不翻着算"
    elif rule_id == 'M-02' and 'liunian_cai_branch' in overlap_ids:
        guardrail = f'{guardrail}；同一年里和另一条结婚参考重叠了，合并看就行，不算双份'
    if not hour_known:
        guardrail = f'{guardrail}；{HOUR_UNKNOWN_GUARDRAIL_NOTE}'
    return {
        'id': spec['id'],
        'tier': spec['tier'],
        'domain': spec['domain'],
        'plain': spec['plain'],
        'ratio': spec['ratio'],
        'ratio_label': spec['ratio_label'],
        'ci': list(spec['ci']) if spec['ci'] is not None else None,
        'sample_n': spec['sample_n'],
        'scope': spec['scope'],
        'basis': spec['basis'],
        'guardrail': guardrail,
        'cross_corpus_note': spec['cross_corpus_note'],
        'trigger_detail': trigger_detail,
        'overlap_ids': list(overlap_ids),
        'sub_notes': list(sub_notes) if sub_notes else [],
    }


def build_risk_timeline(
    chart: Optional[Dict[str, Any]],
    gender: Optional[str] = None,
    hour_known: Optional[bool] = None,
) -> List[Dict[str, Any]]:
    """
    纯本地确定性年度风险与婚恋参考时间轴（零网络、零 LLM、零 API Key）。
    - 覆盖 chart['大运'] 中全部 liu_nian 年份，按公历整数 year 升序去重；
    - age 严格取八字 liu_nian['age']（绝不用紫微农历虚岁）；
    - 当 hour_known=False 时：严禁输出 S2（身强依赖时柱），其余 5 项在 guardrail 附注晚子时日柱顺延提醒；
    - 年龄显示过滤（基于八字 liu_nian['age']）：
      * liunian_cai_branch / M-02 (love): 仅 18 <= age <= 42；
      * S2 / B9 (money) 与 K9 (work): 仅 age >= 18；
      * S1 (body): 全年龄保留。
    """
    if not isinstance(chart, dict) or not chart:
        return []

    eff_chart: Dict[str, Any] = dict(chart)
    norm_gender = _normalize_timeline_gender(gender)
    if norm_gender is not None:
        eff_chart['性别'] = norm_gender

    ctx = _extract_context(eff_chart)
    eff_gender = ctx['gender']
    day_gan = ctx['day_gan']
    if hour_known is not None:
        eff_hour_known = _normalize_hour_known_flag(hour_known, default=True)
        eff_chart['hour_known'] = eff_hour_known
    else:
        eff_hour_known = bool(ctx.get('hour_known', True))

    raw_dy = eff_chart.get('大运')
    if isinstance(raw_dy, dict):
        steps = raw_dy.get('steps') or []
    elif isinstance(raw_dy, list):
        steps = raw_dy
    else:
        steps = []

    by_year: Dict[int, Tuple[str, int]] = {}
    for step in steps:
        if not isinstance(step, dict):
            continue
        for ln in step.get('liu_nian') or ():
            if not isinstance(ln, dict):
                continue
            yr_raw = ln.get('year')
            age_raw = ln.get('age')
            if yr_raw is None or age_raw is None:
                continue
            yr = int(yr_raw)
            if yr in by_year:
                continue
            gz = str(ln.get('gan_zhi') or '').strip()
            if len(gz) < 2:
                g = str(ln.get('gan') or '').strip()
                z = str(ln.get('zhi') or '').strip()
                gz = (g + z) if (g and z) else year_to_gan_zhi(yr)
            by_year[yr] = (gz[:2], int(age_raw))

    if not by_year:
        return []

    sorted_years = sorted(by_year.keys())

    # 1) Primary (3): K9 / S1 / S2（先计算再严格按年龄与 hour_known 过滤，确保 overlap_ids 对称准确）
    k9_res = compute_male_day_branch_po(
        eff_chart,
        query_years=sorted_years,
        b1_xing_years=(),
    )
    s1_res = compute_day_branch_chong_xing_hai(
        eff_chart,
        query_years=sorted_years,
        sanxing_years=(),
        b1_xing_years=(),
        k9_po_years=k9_res.get('years', ()),
    )
    b9_res = compute_male_rob_wealth_year(
        eff_chart,
        query_years=sorted_years,
    )
    if eff_hour_known:
        s2_res = compute_strong_bijie_loss_year(
            eff_chart,
            query_years=sorted_years,
            b9_years=b9_res.get('years', ()),
        )
    else:
        s2_res = {'hits': []}

    # 2) Aux: liunian_cai_branch（严格复用 compute_liunian_cai 的 marriage_boost_years，界面限定 18–42 岁）
    lnc_res = compute_liunian_cai(
        eff_chart,
        query_years=sorted_years,
    )

    # 3) Aux: M-02（18–42 岁八字年龄，流年干或支本气透男财/女官，与 bazi_pan.marriage_spouse_tou_years 一致）
    m02_by_yr: Dict[int, Dict[str, Any]] = {}
    if day_gan and eff_gender in ('男', '女'):
        spouse_ss = CAI_SS if eff_gender == '男' else GUAN_SHA_SS
        for yr in sorted_years:
            gz, age = by_year[yr]
            if not (18 <= age <= 42) or len(gz) < 2:
                continue
            ln_gan, ln_zhi = gz[0], gz[1]
            gan_ss = get_shi_shen(day_gan, ln_gan)
            zhi_main_ss = get_zhi_main_shi_shen(day_gan, ln_zhi)
            gan_hit = gan_ss in spouse_ss
            zhi_hit = zhi_main_ss in spouse_ss
            if gan_hit or zhi_hit:
                parts: List[str] = []
                if gan_hit:
                    parts.append(f'流年干{ln_gan}({gan_ss})')
                if zhi_hit:
                    parts.append(f'流年支{ln_zhi}本气({zhi_main_ss})')
                m02_by_yr[yr] = {
                    'year': yr,
                    'age': age,
                    'gz': gz,
                    'gan_hit': gan_hit,
                    'zhi_hit': zhi_hit,
                    'desc': '与'.join(parts),
                }

    # 按界面适龄窗口过滤（S1 全年龄；S2/B9/K9 仅 age >= 18；liunian_cai_branch 仅 18 <= age <= 42）
    s1_by_yr = {int(h['year']): h for h in s1_res.get('hits', ())}
    s2_by_yr = (
        {int(h['year']): h for h in s2_res.get('hits', ()) if by_year[int(h['year'])][1] >= 18}
        if eff_hour_known
        else {}
    )
    k9_by_yr = {int(h['year']): h for h in k9_res.get('hits', ()) if by_year[int(h['year'])][1] >= 18}
    lnc_branch_by_yr = {
        int(h['year']): h
        for h in lnc_res.get('marriage_boost_years', ())
        if 18 <= by_year[int(h['year'])][1] <= 42
    }
    b9_by_yr = {int(h['year']): h for h in b9_res.get('hits', ()) if by_year[int(h['year'])][1] >= 18}

    timeline: List[Dict[str, Any]] = []
    for yr in sorted_years:
        gz, age = by_year[yr]
        signals: List[Dict[str, Any]] = []

        # --- Primary signals ---
        if yr in s1_by_yr:
            h = s1_by_yr[yr]
            s1_ov: List[str] = ['K9'] if (yr in k9_by_yr) else []
            rel_txt = '/'.join(h.get('relations') or ())
            detail = f"流年支{h['ln_zhi']}{rel_txt}日支{h['day_zhi']}"
            if s1_ov:
                detail += f"（与K9{h['ln_zhi']}{h['day_zhi']}重叠，不叠乘倍数）"
            sub_notes: List[Dict[str, Any]] = []
            if '刑' in (h.get('relations') or ()):
                sub_notes.append({
                    'id': 'B1',
                    'title': '异支相刑子项说明（已并入S1，不叠算）',
                    'detail': (
                        f"流年支{h['ln_zhi']}刑日支{h['day_zhi']}：原研究车祸/交通出行子项 "
                        'R3 140件事件 1.68，广义外部灾病 1.25（区间 0.99–1.57），'
                        '另一传记来源病灾 0.96；仅作S1内部折叠参考，绝不单独叠算'
                    ),
                })
            signals.append(_make_timeline_signal(
                'S1',
                trigger_detail=detail,
                overlap_ids=s1_ov,
                sub_notes=sub_notes,
                hour_known=eff_hour_known,
            ))

        if yr in s2_by_yr:
            h = s2_by_yr[yr]
            s2_ov: List[str] = ['B9'] if (yr in b9_by_yr) else []
            pos = h.get('match_pos')
            if pos == '干支':
                detail = f"身强逢流年干{h['ln_gan']}({h['ln_gan_ss']})与支{h['ln_zhi']}本气({h['ln_zhi_main_ss']})"
            elif pos == '干':
                detail = f"身强逢流年干{h['ln_gan']}({h['ln_gan_ss']})"
            else:
                detail = f"身强逢流年支{h['ln_zhi']}本气({h['ln_zhi_main_ss']})"
            if s2_ov:
                detail += '（与B9同年劫财重叠，合并提示不叠算）'
            signals.append(_make_timeline_signal(
                'S2',
                trigger_detail=detail,
                overlap_ids=s2_ov,
                hour_known=eff_hour_known,
            ))

        if yr in k9_by_yr:
            h = k9_by_yr[yr]
            k9_ov: List[str] = []
            ov_notes: List[str] = []
            if yr in s1_by_yr:
                k9_ov.append('S1')
                ov_notes.append(f"与S1{h['ln_zhi']}{h['day_zhi']}重叠，不叠乘倍数")
            if yr in b9_by_yr:
                k9_ov.append('B9')
                ov_notes.append('与B9同年重叠，合并提示不叠算')
            detail = f"男命流年支{h['ln_zhi']}破日支{h['day_zhi']}"
            if ov_notes:
                detail += f"（{'；'.join(ov_notes)}）"
            signals.append(_make_timeline_signal(
                'K9',
                trigger_detail=detail,
                overlap_ids=k9_ov,
                hour_known=eff_hour_known,
            ))

        # --- Aux signals ---
        if yr in lnc_branch_by_yr:
            h = lnc_branch_by_yr[yr]
            lnc_ov: List[str] = ['M-02'] if (yr in m02_by_yr) else []
            detail = f"流年支{h['zhi']}本气见{h['zhi_main_ss']}({h['zhi_main_gan']})"
            if lnc_ov:
                detail += '（同年婚恋候选合并，非独立双倍证据）'
            signals.append(_make_timeline_signal(
                'liunian_cai_branch',
                trigger_detail=detail,
                overlap_ids=lnc_ov,
                hour_known=eff_hour_known,
            ))

        if yr in m02_by_yr:
            h = m02_by_yr[yr]
            m02_ov: List[str] = ['liunian_cai_branch'] if (yr in lnc_branch_by_yr) else []
            detail = f"{age}岁逢{h['desc']}"
            if m02_ov:
                detail += '（同年婚恋候选合并，非独立双倍证据）'
            signals.append(_make_timeline_signal(
                'M-02',
                trigger_detail=detail,
                overlap_ids=m02_ov,
                hour_known=eff_hour_known,
            ))

        if yr in b9_by_yr:
            h = b9_by_yr[yr]
            b9_ov: List[str] = []
            if yr in s2_by_yr:
                b9_ov.append('S2')
            if yr in k9_by_yr:
                b9_ov.append('K9')
            detail = f"男命流年干{h['ln_gan']}见劫财"
            if b9_ov:
                detail += f"（与{'/'.join(b9_ov)}同年重叠，合并提示不叠算）"
            signals.append(_make_timeline_signal(
                'B9',
                trigger_detail=detail,
                overlap_ids=b9_ov,
                hour_known=eff_hour_known,
            ))

        timeline.append({
            'year': yr,
            'ganzhi': gz,
            'age': age,
            'signals': signals,
        })

    return timeline


# ===================================================================
# V1.2.1 双层明牌下层：纯本地离线传统看盘年度线索（未经统计验证）
# ===================================================================

TRADITIONAL_EVIDENCE_TAG = '传统视角 · 未经统计验证'
TRADITIONAL_HOUR_UNKNOWN_NOTE = '没填出生时辰，跳过需要看时辰的那部分解读'

ZHI_LIUHE_PAIRS: Dict[frozenset, str] = {
    frozenset(('子', '丑')): '子丑合',
    frozenset(('寅', '亥')): '寅亥合',
    frozenset(('卯', '戌')): '卯戌合',
    frozenset(('辰', '酉')): '辰酉合',
    frozenset(('巳', '申')): '巳申合',
    frozenset(('午', '未')): '午未合',
}

GAN_LU_ZHI: Dict[str, str] = {
    '甲': '寅', '乙': '卯', '丙': '巳', '丁': '午', '戊': '巳',
    '己': '午', '庚': '申', '辛': '酉', '壬': '亥', '癸': '子',
}

GAN_YANGREN_ZHI: Dict[str, str] = {
    '甲': '卯', '丙': '午', '戊': '午', '庚': '酉', '壬': '子',
}

GAN_DIWANG_YIN_ZHI: Dict[str, str] = {
    '乙': '寅', '丁': '巳', '己': '巳', '辛': '申', '癸': '亥',
}

_TRADITIONAL_SS_THEME: Dict[str, str] = {
    '正官': '扛事守规',
    '七杀': '顶压闯关',
    '正印': '学习照应',
    '偏印': '埋头琢磨',
    '比肩': '单干竞争',
    '劫财': '合伙分钱',
    '食神': '产出放松',
    '伤官': '点子口舌',
    '正财': '挣钱算账',
    '偏财': '门路起伏',
}

# 每个十神：(往好里看, 要留心)，自然大白话、两面分量相当、主卡不塞术语
_TRADITIONAL_SS_TWO_SIDED: Dict[str, Tuple[str, str]] = {
    '正官': ('容易得到认可、接手正经事，或者进到更正规的平台', '规矩和管束会变多，不那么自由，也容易背上不少担子'),
    '七杀': ('顶住压力容易闯出点事、扛下难题', '竞争和摩擦会变多，容易累，也容易碰上不太顺心的人和事'),
    '正印': ('适合学东西、考证，也容易得到长辈或身边人的照应', '容易图安稳、想得多做得少，或者被家里琐事牵绊住'),
    '偏印': ('适合沉下心琢磨一门手艺或专业，自己想问题比较透', '容易钻牛角尖、想太多、不太爱跟人打交道，点子落不了地'),
    '比肩': ('靠自己扛事更有劲，也容易遇到同辈搭把手、一起干', '争抢和分利益的事变多，人也容易拧，合伙和花钱容易闹分歧'),
    '劫财': ('走动和人脉活络，容易跟朋友搭伙办事、互相帮衬', '容易破财、被人分走好处，借钱或合伙要防着吃亏'),
    '食神': ('状态比较松弛，手艺、表达和口福不错，容易做出点实打实的东西', '容易贪图舒服、犯懒拖延，吃喝玩乐的花销也容易变大'),
    '伤官': ('脑子活、点子多，敢说敢表现，容易靠本事出彩', '嘴直容易招口舌是非，和领导、规矩对着干，闹大了容易惹麻烦'),
    '正财': ('适合踏踏实实挣钱存钱，一点点把日子过稳', '操心劳累，该花的钱和担子都不轻，容易为钱发愁'),
    '偏财': ('外面门路和人脉多，容易碰上顺手挣点外快的机会', '手头起伏大、大进大出，爱折腾或乱投资容易赔钱'),
}

# 感情相关按性别写（纯大白话，不露官星/杀星/财星/劫财/伤官等术语）
_TRADITIONAL_SS_TWO_SIDED_BY_GENDER: Dict[Tuple[str, str], Tuple[str, str]] = {
    ('女', '正官'): ('容易得到认可、接手正经事；感情上也有机会谈恋爱或结婚', '规矩和压力会变多；感情上也可能觉得被管着、不自在，或者闹别扭、分手'),
    ('女', '七杀'): ('顶住压力容易闯出点事、扛下难题；感情上也有机会遇到对象或定下来', '竞争和摩擦会变多，容易累；感情上也可能起纠葛、吵架甚至分手'),
    ('男', '正财'): ('适合踏踏实实挣钱存钱；感情上也有机会谈恋爱或结婚', '操心劳累、花销担子不轻；感情上也可能闹别扭、分手，或者因为钱起争执'),
    ('男', '偏财'): ('外面门路和人脉多，容易碰上挣外快的机会；感情上也有机会遇到新缘分', '手头起伏大、花钱大进大出；感情上也可能惹出纠葛、烂桃花是非'),
    ('男', '劫财'): ('走动和人脉活络，容易跟朋友搭伙办事、互相帮衬', '容易破财、被人分走好处；感情上也容易出波折，比如遇到竞争、插足或者分手'),
    ('女', '伤官'): ('脑子活、点子多，敢说敢表现，容易靠本事出彩', '嘴直容易招口舌、顶撞规矩；感情上也容易出波折，比如和伴侣吵架甚至分手'),
}


def _traditional_two_sided(ss: str, gender: Optional[str]) -> Tuple[str, str]:
    """返回某十神“往好里看 / 要留心”两句；性别已知时感情相关十神按性别改写。"""
    hit = _TRADITIONAL_SS_TWO_SIDED_BY_GENDER.get((gender or '', ss))
    if hit:
        return hit
    return _TRADITIONAL_SS_TWO_SIDED.get(ss, ('', ''))


def _traditional_two_sided_text(ss: str, gender: Optional[str]) -> str:
    good, bad = _traditional_two_sided(ss, gender)
    if not good or not bad:
        return '按目前信息，老说法里看不出明显偏向。'
    return f'往好里看：{good}。要留心：{bad}。'


_PILLAR_BRANCH_LABELS: Tuple[str, str, str, str] = ('年支', '月支', '日支', '时支')


def _classify_traditional_strength(raw_strength: Any) -> Tuple[Optional[str], str]:
    """仅在 hour_known=True 时将原局旺衰文案归入 weak / balanced / strong 三档并返回简短标签。"""
    text = str(raw_strength or '').strip()
    if not text:
        return None, ''
    short_label = text.split('（')[0].split('(')[0].strip()
    if '身弱' in short_label or '极弱' in short_label:
        return 'weak', short_label
    if '身旺' in short_label or '身强' in short_label:
        return 'strong', short_label
    if '中和' in short_label:
        return 'balanced', short_label
    return None, short_label


def _pick_traditional_theme(
    ln_gan_ss: str,
    ln_zhi_ss: str,
    strength_bucket: Optional[str],
    hour_known: bool,
) -> str:
    """按流年干支十神（已知时辰时结合强弱）确定性映射 2–4 字中性大白话主题词（不含十神术语）。"""
    if ln_gan_ss == '正印' and ln_zhi_ss in BI_JIE_SS:
        return '学习攒劲'
    if hour_known and strength_bucket == 'strong':
        if ln_gan_ss == '比肩':
            return '竞争守界'
        if ln_gan_ss == '劫财':
            return '分钱守界'
    if hour_known and strength_bucket == 'weak':
        if ln_gan_ss == '劫财':
            return '搭伙互助'
    return _TRADITIONAL_SS_THEME.get(ln_gan_ss) or _TRADITIONAL_SS_THEME.get(ln_zhi_ss) or '倾向不明'


def _describe_branch_root_role(day_gan: str, zhi: str) -> str:
    """客观标注流年地支是否为日主建禄、羊刃或帝旺旺根。"""
    if GAN_LU_ZHI.get(day_gan) == zhi:
        return '建禄/旺根'
    if GAN_YANGREN_ZHI.get(day_gan) == zhi:
        return '羊刃/旺根'
    if GAN_DIWANG_YIN_ZHI.get(day_gan) == zhi:
        return '帝旺/旺根'
    return ''


def build_traditional_annual_notes(
    chart: Optional[Dict[str, Any]],
    gender: Optional[str] = None,
    hour_known: Optional[bool] = None,
) -> List[Dict[str, Any]]:
    """
    纯本地离线传统看盘年度线索（零网络、零 API Key、未经统计验证）。
    - 覆盖 chart['大运'] 中全部 liu_nian 年份，按公历整数 year 升序去重；
    - age 严格取八字 liu_nian['age']；
    - 依据严格限于通用八字客观结构（流年干支本气十神、大运十神、原局干支与六冲/六合）；
    - hour_known=False 时严禁使用依赖时柱的原局 strength 或时支冲合，并在 hour_note 明确标注。
    """
    if not isinstance(chart, dict) or not chart:
        return []

    eff_chart: Dict[str, Any] = dict(chart)
    norm_gender = _normalize_timeline_gender(gender)
    if norm_gender is not None:
        eff_chart['性别'] = norm_gender

    if hour_known is not None:
        explicit_hk = _normalize_hour_known_flag(hour_known, default=True)
        if not explicit_hk:
            eff_chart['hour_known'] = False
    else:
        explicit_hk = None

    ctx = _extract_context(eff_chart)
    eff_hour_known = bool(ctx.get('hour_known', True)) if explicit_hk is None else (explicit_hk and bool(ctx.get('hour_known', True)))
    day_gan = ctx['day_gan']
    pillars = ctx['pillars']
    dayun_steps = ctx['dayun_steps']

    raw_dy = eff_chart.get('大运')
    if isinstance(raw_dy, dict):
        steps = raw_dy.get('steps') or []
    elif isinstance(raw_dy, list):
        steps = raw_dy
    else:
        steps = []

    by_year: Dict[int, Tuple[str, int]] = {}
    for step in steps:
        if not isinstance(step, dict):
            continue
        for ln in step.get('liu_nian') or ():
            if not isinstance(ln, dict):
                continue
            yr_raw = ln.get('year')
            age_raw = ln.get('age')
            if yr_raw is None or age_raw is None:
                continue
            yr = int(yr_raw)
            if yr in by_year:
                continue
            gz = str(ln.get('gan_zhi') or '').strip()
            if len(gz) < 2:
                g = str(ln.get('gan') or '').strip()
                z = str(ln.get('zhi') or '').strip()
                gz = (g + z) if (g and z) else year_to_gan_zhi(yr)
            by_year[yr] = (gz[:2], int(age_raw))

    if not by_year:
        return []

    # 按 eff_hour_known 严格隔离原局干支（hour_known=False 时绝不读取时柱与原局旺衰）
    allowed_indices = (0, 1, 2, 3) if eff_hour_known else (0, 1, 2)
    safe_natal_branches: List[Tuple[int, str]] = []
    safe_natal_stems_other: List[Tuple[int, str, str]] = []
    safe_ss_ming = set()
    if day_gan and len(pillars) >= 3:
        for idx in allowed_indices:
            if idx >= len(pillars) or not isinstance(pillars[idx], dict):
                continue
            p = pillars[idx]
            if p.get('unknown'):
                continue
            g = str(p.get('gan') or '')
            z = str(p.get('zhi') or '')
            if z in ZHI_HIDE_GANS:
                safe_natal_branches.append((idx, z))
                main_ss = get_zhi_main_shi_shen(day_gan, z)
                if main_ss:
                    safe_ss_ming.add(main_ss)
            if idx != 2 and g in GAN_WX:
                ss_g = get_shi_shen(day_gan, g)
                if ss_g:
                    safe_natal_stems_other.append((idx, g, ss_g))
                    safe_ss_ming.add(ss_g)

    has_natal_cai_guan = bool((CAI_SS & safe_ss_ming) and (GUAN_SHA_SS & safe_ss_ming))
    has_cai_or_guan_tou = any(ss in (CAI_SS | GUAN_SHA_SS) for _, _, ss in safe_natal_stems_other)

    if eff_hour_known:
        strength_bucket, strength_label = _classify_traditional_strength((ctx.get('ba') or {}).get('strength'))
    else:
        strength_bucket, strength_label = None, ''

    hour_note = '' if eff_hour_known else TRADITIONAL_HOUR_UNKNOWN_NOTE

    notes: List[Dict[str, Any]] = []
    for yr in sorted(by_year.keys()):
        gz, age = by_year[yr]
        ln_gan = gz[0] if len(gz) >= 1 else ''
        ln_zhi = gz[1] if len(gz) >= 2 else ''
        ln_gan_ss = get_shi_shen(day_gan, ln_gan) if (day_gan and ln_gan) else ''
        ln_zhi_ss = get_zhi_main_shi_shen(day_gan, ln_zhi) if (day_gan and ln_zhi) else ''

        dy_step = _find_dayun_for_year(dayun_steps, yr)
        dy_gz, dy_gan, dy_zhi = _get_step_gz(dy_step) if dy_step else ('', '', '')
        dy_gan_ss = get_shi_shen(day_gan, dy_gan) if (day_gan and dy_gan) else ''
        dy_zhi_ss = get_zhi_main_shi_shen(day_gan, dy_zhi) if (day_gan and dy_zhi) else ''

        theme = _pick_traditional_theme(ln_gan_ss, ln_zhi_ss, strength_bucket, eff_hour_known)
        action_hint = ''

        first_sent = _traditional_two_sided_text(ln_gan_ss, norm_gender)

        dayun_is_yin = (dy_gan_ss in YIN_XIAO_SS) or (dy_zhi_ss in YIN_XIAO_SS)
        ln_helps_self = (ln_gan_ss in (BI_JIE_SS | YIN_XIAO_SS)) or (ln_zhi_ss in (BI_JIE_SS | YIN_XIAO_SS))
        ln_bijie_heavy = (ln_gan_ss in BI_JIE_SS) or (ln_zhi_ss in BI_JIE_SS)
        ln_drain = ln_gan_ss in (CAI_SS | GUAN_SHA_SS | SHI_SHANG_SS)
        tail = '具体好坏还得看自己怎么选。'

        if eff_hour_known and strength_bucket == 'weak':
            if ln_helps_self:
                if dayun_is_yin and has_natal_cai_guan and has_cai_or_guan_tou:
                    second_sent = (
                        '按底子偏弱的老看法，这一年外头帮衬多一点，扛事会轻松些，读书或工作平台也常一起看；'
                        + tail
                    )
                else:
                    second_sent = '按底子偏弱的老看法，这一年外头帮衬多一点，扛事会轻松些；' + tail
            elif ln_drain:
                second_sent = '按底子偏弱的老看法，这一年费心耗力的事偏多，精力容易吃紧；' + tail
            else:
                second_sent = '这一年帮衬和消耗都不算明显，' + tail
        elif eff_hour_known and strength_bucket == 'strong':
            if ln_bijie_heavy:
                second_sent = '按底子偏旺的老看法，这一年同类帮手再叠加，更容易起竞争和分钱的事，分寸和边界要留心；' + tail
            elif ln_drain:
                second_sent = '按底子偏旺的老看法，这一年劲儿有地方使、容易干出动静，但同样费精力；' + tail
            elif ln_gan_ss in YIN_XIAO_SS:
                second_sent = '按底子偏旺的老看法，这一年身边照顾和助力多，但也更容易想得多、动得少；' + tail
            else:
                second_sent = '这一年整体偏向不算明显，' + tail
        else:
            second_sent = ''

        summary = first_sent + second_sent

        # 客观结构依据列表
        details: List[str] = []
        if ln_gan and ln_zhi:
            root_role = _describe_branch_root_role(day_gan, ln_zhi) if day_gan else ''
            if root_role:
                details.append(f'流年天干{ln_gan}为{ln_gan_ss}，地支{ln_zhi}本气为{ln_zhi_ss}（日主{root_role}）')
            else:
                details.append(f'流年天干{ln_gan}为{ln_gan_ss}，地支{ln_zhi}本气为{ln_zhi_ss}')

        if dy_gz:
            dy_line = f'所在大运为{dy_gz}（天干{dy_gan_ss}、地支本气{dy_zhi_ss}）'
            if eff_hour_known and strength_label:
                dy_line += f'；原局旺衰参考为{strength_label}'
            details.append(dy_line)
        elif eff_hour_known and strength_label:
            details.append(f'原局旺衰参考为{strength_label}')

        # 原局地支六冲 / 六合客观线索（hour_known=False 时严格排除时支）
        if ln_zhi:
            chong_hits: List[str] = []
            he_hits: List[str] = []
            for p_idx, n_zhi in safe_natal_branches:
                if p_idx == 3 and not eff_hour_known:
                    continue
                pair = frozenset((ln_zhi, n_zhi))
                p_label = _PILLAR_BRANCH_LABELS[p_idx]
                if pair in DAY_BRANCH_CHONG_PAIRS:
                    chong_hits.append(f'{p_label}{n_zhi}（{DAY_BRANCH_CHONG_PAIRS[pair]}）')
                elif pair in ZHI_LIUHE_PAIRS:
                    he_hits.append(f'{p_label}{n_zhi}（{ZHI_LIUHE_PAIRS[pair]}）')
            rel_clauses: List[str] = []
            if chong_hits:
                rel_clauses.append(f'流年支{ln_zhi}与{"、".join(chong_hits)}')
            if he_hits:
                rel_clauses.append(f'流年支{ln_zhi}与{"、".join(he_hits)}')
            if rel_clauses:
                details.append('原局地支互动：' + '；'.join(rel_clauses))

        notes.append({
            'year': yr,
            'ganzhi': gz,
            'age': age,
            'theme': theme,
            'summary': summary,
            'action_hint': action_hint,
            'details': details,
            'evidence_tag': TRADITIONAL_EVIDENCE_TAG,
            'hour_note': hour_note,
        })

    return notes


# ===================================================================
# V1.2.2 时间轴体验升级：十年大运背景带 + 原局伪口诀数据辟谣卡
# ===================================================================

DAYUN_HOUR_UNKNOWN_NOTE = '时辰没填，换大运的年份只是按节气大概估的，实际可能差几个月。'

_DAYUN_BAND_SS_THEME: Dict[str, str] = {
    '正印': '学习与照应',
    '偏印': '琢磨与独处',
    '比肩': '单干与竞争',
    '劫财': '合伙与分钱',
    '食神': '产出与放松',
    '伤官': '才华与口舌',
    '正财': '挣钱与算账',
    '偏财': '门路与起伏',
    '正官': '扛事与规矩',
    '七杀': '压力与闯关',
}

_DAYUN_SWITCH_SUFFIX = (
    '这一年正好赶上换大运，生活和重心常会跟着翻篇过渡，'
    '好坏都不提前下定论，关键还得看自己的选择和现实情况。'
)


def build_annual_dayun_bands(
    chart: Optional[Dict[str, Any]],
    gender: Optional[str] = None,
    timeline_years: Optional[Sequence[int]] = None,
    hour_known: Optional[bool] = None,
) -> List[Dict[str, Any]]:
    """
    纯本地确定性十年大运背景带（按 timeline_years 逐年对齐，零网络、零 API Key）。
    - 每条返回：{year, age, dayun_ganzhi, dayun_start_year, dayun_end_year, is_dayun_switch, theme, summary, hour_note}
    - theme 为 2–6 字纯大白话十年主旋律（不露十神术语）；
    - is_dayun_switch 在大运切换当年标 True（注明人生阶段翻页，不吹吉凶）；
    - hour_known=False 时 hour_note 固定写「时辰未提供，大运切换年份按节气估算，实际可能差数月。」；否则 ""。
    """
    if not isinstance(chart, dict) or not chart:
        return []

    eff_chart: Dict[str, Any] = dict(chart)
    norm_gender = _normalize_timeline_gender(gender)
    if norm_gender is not None:
        eff_chart['性别'] = norm_gender

    if hour_known is not None:
        explicit_hk = _normalize_hour_known_flag(hour_known, default=True)
        if not explicit_hk:
            eff_chart['hour_known'] = False
    else:
        explicit_hk = None

    ctx = _extract_context(eff_chart)
    eff_hour_known = (
        bool(ctx.get('hour_known', True))
        if explicit_hk is None
        else (explicit_hk and bool(ctx.get('hour_known', True)))
    )
    day_gan = ctx['day_gan']

    raw_dy = eff_chart.get('大运')
    if isinstance(raw_dy, dict):
        steps = raw_dy.get('steps') or []
    elif isinstance(raw_dy, list):
        steps = raw_dy
    else:
        steps = []

    age_by_year: Dict[int, int] = {}
    step_by_ln_year: Dict[int, Dict[str, Any]] = {}
    all_ln_years: List[int] = []
    for step in steps:
        if not isinstance(step, dict):
            continue
        for ln in step.get('liu_nian') or ():
            if not isinstance(ln, dict):
                continue
            yr_raw = ln.get('year')
            age_raw = ln.get('age')
            if yr_raw is None:
                continue
            yr = int(yr_raw)
            if yr not in step_by_ln_year:
                step_by_ln_year[yr] = step
                all_ln_years.append(yr)
            if age_raw is not None and yr not in age_by_year:
                age_by_year[yr] = int(age_raw)

    if timeline_years is None:
        target_years = sorted(set(all_ln_years))
    else:
        seen_yrs = set()
        target_years = []
        for y in timeline_years:
            try:
                yi = int(y)
            except (TypeError, ValueError):
                continue
            if yi not in seen_yrs:
                seen_yrs.add(yi)
                target_years.append(yi)

    if not target_years:
        return []

    ref_year_age: Optional[Tuple[int, int]] = None
    if age_by_year:
        first_yr = min(age_by_year.keys())
        ref_year_age = (first_yr, age_by_year[first_yr])

    def _find_any_step(yr: int) -> Optional[Dict[str, Any]]:
        if yr in step_by_ln_year:
            return step_by_ln_year[yr]
        for st in steps:
            if not isinstance(st, dict):
                continue
            sy = st.get('start_year')
            ey = st.get('end_year')
            if sy is not None and ey is not None and int(sy) <= yr <= int(ey):
                return st
        return None

    # 判断是否存在童限或前序大运步，避免极少数 1 岁即起运的首年误标切换
    first_formal_step_id: Optional[int] = None
    has_childhood_step = False
    for st in steps:
        if not isinstance(st, dict):
            continue
        gz_st, _, _ = _get_step_gz(st)
        if st.get('is_childhood') or not gz_st:
            has_childhood_step = True
        elif first_formal_step_id is None:
            first_formal_step_id = id(st)

    hour_note = '' if eff_hour_known else DAYUN_HOUR_UNKNOWN_NOTE

    bands: List[Dict[str, Any]] = []
    for yr in target_years:
        age_val: Optional[int] = age_by_year.get(yr)
        if age_val is None and ref_year_age is not None:
            age_val = ref_year_age[1] + (yr - ref_year_age[0])

        step = _find_any_step(yr)
        if step is None:
            bands.append({
                'year': yr,
                'age': age_val,
                'dayun_ganzhi': '',
                'dayun_start_year': None,
                'dayun_end_year': None,
                'is_dayun_switch': False,
                'theme': '暂无参考',
                'summary': '这一年不在已排出的十年大运里，大运这块没法给参考。',
                'hour_note': hour_note,
            })
            continue

        sy_raw = step.get('start_year')
        ey_raw = step.get('end_year')
        dy_start = int(sy_raw) if sy_raw is not None else None
        dy_end = int(ey_raw) if ey_raw is not None else None
        dy_gz, dy_gan, dy_zhi = _get_step_gz(step)
        is_child = bool(step.get('is_childhood')) or len(dy_gz) < 2

        if is_child:
            bands.append({
                'year': yr,
                'age': age_val,
                'dayun_ganzhi': '',
                'dayun_start_year': dy_start,
                'dayun_end_year': dy_end,
                'is_dayun_switch': False,
                'theme': '成长打底',
                'summary': '还没进正式的十年大运，主要是家里照顾、长身体和打基础的阶段。',
                'hour_note': hour_note,
            })
            continue

        dy_gan_ss = get_shi_shen(day_gan, dy_gan) if (day_gan and dy_gan) else ''
        dy_zhi_ss = get_zhi_main_shi_shen(day_gan, dy_zhi) if (day_gan and dy_zhi) else ''
        band_ss = dy_gan_ss if dy_gan_ss in _DAYUN_BAND_SS_THEME else dy_zhi_ss
        theme = _DAYUN_BAND_SS_THEME.get(band_ss) or '暂无参考'
        if band_ss in _DAYUN_BAND_SS_THEME:
            base_summary = f'这十年大概围绕“{theme}”转。' + _traditional_two_sided_text(band_ss, norm_gender)
        else:
            base_summary = '这十年的大运信息不全，没法给参考。'

        start_age_raw = step.get('start_age')
        is_birth_first_step = (
            id(step) == first_formal_step_id
            and not has_childhood_step
            and start_age_raw is not None
            and int(start_age_raw) <= 1
        )
        is_switch = bool(dy_start is not None and yr == dy_start and not is_birth_first_step)
        summary = f'{base_summary}{_DAYUN_SWITCH_SUFFIX}' if is_switch else base_summary

        bands.append({
            'year': yr,
            'age': age_val,
            'dayun_ganzhi': dy_gz,
            'dayun_start_year': dy_start,
            'dayun_end_year': dy_end,
            'is_dayun_switch': is_switch,
            'theme': theme,
            'summary': summary,
            'hour_note': hour_note,
        })

    return bands


STATIC_MYTH_BUSTER_SCOPE_NOTE = '这里只查了这一句老话本身准不准，不代替看整个盘，也不是打包票说不会遇事。'

STATIC_SANXING_PAIRS: Dict[frozenset, str] = {
    frozenset(('寅', '巳')): '寅巳',
    frozenset(('巳', '申')): '巳申',
    frozenset(('寅', '申')): '寅申',
    frozenset(('丑', '戌')): '丑戌',
    frozenset(('戌', '未')): '戌未',
    frozenset(('丑', '未')): '丑未',
}

# 原局财库映射：甲乙木财为土（财库归属流派有争议），严格跳过不误报
STATIC_WEALTH_TOMB_MAP: Dict[str, str] = {
    '戊': '辰', '己': '辰',
    '壬': '戌', '癸': '戌',
    '丙': '丑', '丁': '丑',
    '庚': '未', '辛': '未',
}


def build_static_myth_busters(
    chart: Optional[Dict[str, Any]],
    gender: Optional[str] = None,
    hour_known: Optional[bool] = None,
) -> List[Dict[str, Any]]:
    """
    纯本地确定性原局静态伪口诀数据辟谣卡（仅保留精琢自建两千余例干净样本亲测过的 3 条静态特征，未命中返回 []）。
    - static_sanxing: 四支含异支三刑对 {寅巳,巳申,寅申,丑戌,戌未,丑未}（排除自刑；hour_known=False 仅查年月日三柱）；
    - static_jie_chuan_spouse: 年/月/时支（hour_known=False 仅查年/月支）存在本气为比肩/劫财且六害（穿）日支；
    - static_no_wealth_tomb: 仅 hour_known=True 时检查，戊己无辰、壬癸无戌、丙丁无丑、庚辛无未（甲乙跳过不误报）。
    """
    if not isinstance(chart, dict) or not chart:
        return []

    eff_chart: Dict[str, Any] = dict(chart)
    norm_gender = _normalize_timeline_gender(gender)
    if norm_gender is not None:
        eff_chart['性别'] = norm_gender

    if hour_known is not None:
        explicit_hk = _normalize_hour_known_flag(hour_known, default=True)
        if not explicit_hk:
            eff_chart['hour_known'] = False
    else:
        explicit_hk = None

    ctx = _extract_context(eff_chart)
    eff_hour_known = (
        bool(ctx.get('hour_known', True))
        if explicit_hk is None
        else (explicit_hk and bool(ctx.get('hour_known', True)))
    )
    pillars = ctx['pillars']
    day_gan = ctx['day_gan']
    day_zhi = ctx['day_zhi']

    if not pillars or len(pillars) < 3:
        return []

    allowed_indices = (0, 1, 2, 3) if eff_hour_known else (0, 1, 2)
    safe_pillars: List[Tuple[int, str, str]] = []
    for idx in allowed_indices:
        if idx >= len(pillars) or not isinstance(pillars[idx], dict):
            continue
        p = pillars[idx]
        if p.get('unknown'):
            continue
        g = str(p.get('gan') or '')
        z = str(p.get('zhi') or '')
        if g in GAN_WX and z in ZHI_HIDE_GANS:
            safe_pillars.append((idx, g, z))

    if not safe_pillars:
        return []

    busters: List[Dict[str, Any]] = []

    # 1) static_sanxing：四支（未知时辰查年月日三柱）含异支三刑对（严格排除自刑与子卯）
    checked_branches = [z for _, _, z in safe_pillars]
    has_static_sanxing = False
    for i in range(len(checked_branches)):
        for j in range(i + 1, len(checked_branches)):
            b1, b2 = checked_branches[i], checked_branches[j]
            if b1 != b2 and frozenset((b1, b2)) in STATIC_SANXING_PAIRS:
                has_static_sanxing = True
                break
        if has_static_sanxing:
            break

    if has_static_sanxing:
        busters.append({
            'id': 'static_sanxing',
            'label': '命里带三刑',
            'myth': '老话常吓人说：“命里带三刑，容易招灾惹祸、吃官司，或者连累家人。”',
            'truth': (
                '咱们拿自己两千多份样本查过，光看出生盘里带三刑，生病、坎坷的记录和样本里平时的水平差不多，没明显更多。'
                '另外也有外部公开研究（上万人的资料）也表明：光看原局带三刑，没更倒霉。'
            ),
            'scope_note': STATIC_MYTH_BUSTER_SCOPE_NOTE,
            'dynamic_distinction': '这里查的是出生盘里本来就带三刑；如果是走到某一年正好冲到、刑到或害到，看上面的年度统计提示。',
            'source_ref': '依据：精琢自己两千多份样本查验结果（和样本平时水平差不多）；外部公开研究的对方原始数据暂未复核',
        })

    # 2) static_jie_chuan_spouse：年/月/时支（未知时辰仅年/月支）本气为比肩/劫财且六害（穿）日支
    if day_gan in GAN_WX and day_zhi in ZHI_HIDE_GANS:
        has_jie_chuan = False
        for idx, _, z in safe_pillars:
            if idx == 2:
                continue
            if z != day_zhi and frozenset((z, day_zhi)) in DAY_BRANCH_HAI_PAIRS:
                if get_zhi_main_shi_shen(day_gan, z) in BI_JIE_SS:
                    has_jie_chuan = True
                    break
        if has_jie_chuan:
            busters.append({
                'id': 'static_jie_chuan_spouse',
                'label': '比劫穿夫妻宫',
                'myth': '常见老话吓人说：“比劫穿夫妻宫，婚姻不稳、容易闹变故。”',
                'truth': (
                    '咱们拿自己两千多份样本查过，光看这一条，离婚和婚变的记录和样本里平时的水平差不多，甚至略低一点，没明显更多。'
                    '另外也有外部公开研究（五千多人的资料）也表明：离婚比例没更高。'
                ),
                'scope_note': STATIC_MYTH_BUSTER_SCOPE_NOTE,
                'dynamic_distinction': '这里查的是出生盘本身的固定写法；如果是走到某一年正好碰上变动，看上面的年度统计提示。',
                'source_ref': '依据：精琢自己两千多份样本查验结果（和样本平时水平差不多或略低）；外部公开研究的对方原始数据暂未复核',
            })

    # 3) static_no_wealth_tomb：仅 hour_known=True 且四柱齐全时检查（戊己无辰、壬癸无戌、丙丁无丑、庚辛无未；甲乙跳过）
    if eff_hour_known and len(safe_pillars) == 4 and day_gan in STATIC_WEALTH_TOMB_MAP:
        tomb_zhi = STATIC_WEALTH_TOMB_MAP[day_gan]
        four_branches = {z for _, _, z in safe_pillars}
        if tomb_zhi not in four_branches:
            busters.append({
                'id': 'static_no_wealth_tomb',
                'label': '命里没财库',
                'myth': '常见老话常说：“命里没财库，攒不住钱，赚多少漏多少。”',
                'truth': (
                    '咱们拿自己两千多份样本查过，光看出生盘里有没有财库，攒钱和财富记录和样本里平时的水平差不多，没明显高低差。'
                    '另外也有外部公开研究（三千多份有财富记录的资料）也表明：有没有财库，贫富没明显差。'
                ),
                'scope_note': STATIC_MYTH_BUSTER_SCOPE_NOTE,
                'dynamic_distinction': '这里查的是出生盘里“没财库”这一条；具体到哪一年容易破财，看上面的年度统计提示。',
                'source_ref': '依据：精琢自己两千多份样本查验结果（和样本平时水平差不多）；外部公开研究的对方原始数据暂未复核',
            })

    return busters
