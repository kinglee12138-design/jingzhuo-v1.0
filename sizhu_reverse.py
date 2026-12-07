# -*- coding: utf-8 -*-
"""
四柱反推公历 / 双盘引擎（只读独立模块，不修改 bazi_pan.py）
- 解析与校验四柱干支（六十甲子阴阳配对、五虎遁、五鼠遁及 sect=1/2 晚子时口径）
- 结合 6tail/lunar-python 的 Solar.fromBaZi 与完整节气窗口扫描（支持跨年至 2040+、交节气边界时刻、早/晚子时）
- 强制 100% 通过 bazi_pan.pa_pan() 往返核验，绝不返回未校验候选
"""

import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from lunar_python import Lunar, Solar
from lunar_python.util import LunarUtil

import bazi_pan

GAN_LIST: List[str] = list(LunarUtil.GAN[1:])  # ['甲', ..., '癸']
ZHI_LIST: List[str] = list(LunarUtil.ZHI[1:])  # ['子', ..., '亥']
GAN_INDEX: Dict[str, int] = {g: i for i, g in enumerate(GAN_LIST)}
ZHI_INDEX: Dict[str, int] = {z: i for i, z in enumerate(ZHI_LIST)}
JIA_ZI_SET = set(LunarUtil.JIA_ZI)

PILLAR_NAMES = ('年柱', '月柱', '日柱', '时柱')

# 常用年代区间（默认优先展示）
MODERN_YEAR_MIN = 1945
MODERN_YEAR_MAX = 2020

# 允许剥离的常见标注前缀/后缀（字符集均不与十天干/十二地支重叠）
_LABEL_PREFIX_RE = re.compile(
    r'(?:乾造|坤造|男命|女命|四柱|八字|年柱|月柱|日柱|时柱)\s*[:：]?'
)
_GENDER_PREFIX_RE = re.compile(r'^\s*[男女]\s*[:：]\s*')
_SEP_RE = re.compile(r'[\s,，、/|;；:：\-—·　]+')
_TRAILING_UNIT_RE = re.compile(r'^(.{2})[年月日时柱]$')


def _normalize_sect(sect: Any) -> int:
    try:
        return 1 if int(sect) == 1 else 2
    except (TypeError, ValueError):
        return 2


def _tokenize_sizhu_text(sizhu_text: str) -> Tuple[List[str], str]:
    raw = str(sizhu_text or '').strip()
    if not raw:
        return [], '请输入四柱八字（如：丙寅 庚子 壬寅 庚戌）'

    cleaned = _GENDER_PREFIX_RE.sub('', raw)
    cleaned = _LABEL_PREFIX_RE.sub(' ', cleaned).strip()
    if not cleaned:
        return [], '未识别到有效四柱干支，请输入 4 组干支（如：丙寅 庚子 壬寅 庚戌）'

    parts = [p.strip() for p in _SEP_RE.split(cleaned) if p.strip()]

    # 若首项是单独的“男”或“女”且剩余项足以组成四柱，则自动跳过性别前缀
    if len(parts) > 1 and parts[0] in ('男', '女'):
        rest = parts[1:]
        if len(rest) == 4 or (len(rest) == 1 and len(rest[0]) == 8):
            parts = rest

    # 剥离类似 “丙寅年 庚子月 壬寅日 庚戌时” 中的末尾单位字
    normalized_parts: List[str] = []
    for p in parts:
        m = _TRAILING_UNIT_RE.match(p)
        normalized_parts.append(m.group(1) if m else p)
    parts = normalized_parts

    if len(parts) == 1 and len(parts[0]) == 8:
        s = parts[0]
        return [s[0:2], s[2:4], s[4:6], s[6:8]], ''

    if len(parts) == 4:
        return parts, ''

    # 支持两两连写等偶数切分，例如 “丙寅庚子 壬寅庚戌”
    if parts and all(len(p) % 2 == 0 for p in parts) and sum(len(p) for p in parts) == 8:
        joined = ''.join(parts)
        return [joined[0:2], joined[2:4], joined[4:6], joined[6:8]], ''

    return [], (
        f'四柱格式无法解析为 4 组干支：当前识别到 {len(parts)} 段（{" / ".join(parts[:6])}），'
        '请按「年柱 月柱 日柱 时柱」输入，例如：丙寅 庚子 壬寅 庚戌'
    )


def _validate_pillars(pillars: List[str], sect: int = 2) -> Tuple[List[str], str]:
    if len(pillars) != 4:
        return [], f'四柱数量必须为 4 柱（年、月、日、时），当前为 {len(pillars)} 柱'

    cleaned: List[str] = []
    for idx, raw_p in enumerate(pillars):
        pos = PILLAR_NAMES[idx]
        p = str(raw_p or '').strip()
        m = _TRAILING_UNIT_RE.match(p)
        if m:
            p = m.group(1)
        if len(p) != 2:
            return [], f'{pos}「{p}」长度须为 2 个汉字（1天干 + 1地支），例如「丙寅」'
        gan, zhi = p[0], p[1]
        if gan not in GAN_INDEX:
            return [], f'{pos}「{p}」天干「{gan}」无效（须为甲乙丙丁戊己庚辛壬癸之一）'
        if zhi not in ZHI_INDEX:
            return [], f'{pos}「{p}」地支「{zhi}」无效（须为子丑寅卯辰巳午未申酉戌亥之一）'
        g_idx = GAN_INDEX[gan]
        z_idx = ZHI_INDEX[zhi]
        if (g_idx % 2) != (z_idx % 2) or p not in JIA_ZI_SET:
            gan_yy = '阳' if g_idx % 2 == 0 else '阴'
            zhi_yy = '阳' if z_idx % 2 == 0 else '阴'
            return [], (
                f'{pos}「{p}」不是有效的六十甲子'
                f'（天干「{gan}」属{gan_yy}、地支「{zhi}」属{zhi_yy}，须阳干配阳支、阴干配阴支）'
            )
        cleaned.append(p)

    year_gz, month_gz, day_gz, hour_gz = cleaned

    # 五虎遁校验：年干 + 月支 -> 月干
    year_gan = year_gz[0]
    month_gan, month_zhi = month_gz[0], month_gz[1]
    yin_month_gan_idx = ((GAN_INDEX[year_gan] % 5) * 2 + 2) % 10
    month_offset = (ZHI_INDEX[month_zhi] - 2) % 12  # 寅=0, 卯=1, ..., 子=10, 丑=11
    expected_month_gan = GAN_LIST[(yin_month_gan_idx + month_offset) % 10]
    if month_gan != expected_month_gan:
        return [], (
            f'月柱不符合五虎遁：{year_gan}年 {month_zhi}月的月干应为「{expected_month_gan}」'
            f'（{expected_month_gan}{month_zhi}），而非「{month_gz}」'
        )

    # 五鼠遁校验：日干 + 时支 -> 时干（与 sect=1/2 晚子时口径对齐）
    sect_val = _normalize_sect(sect)
    day_gan = day_gz[0]
    hour_gan, hour_zhi = hour_gz[0], hour_gz[1]
    zi_hour_gan_idx = (GAN_INDEX[day_gan] % 5) * 2
    hour_offset = ZHI_INDEX[hour_zhi]  # 子=0, 丑=1, ..., 亥=11
    expected_hour_gan = GAN_LIST[(zi_hour_gan_idx + hour_offset) % 10]

    if hour_zhi == '子':
        late_zi_gan = GAN_LIST[(zi_hour_gan_idx + 2) % 10]
        if sect_val == 2:
            if hour_gan not in (expected_hour_gan, late_zi_gan):
                return [], (
                    f'时柱不符合五鼠遁：{day_gan}日 子时的时干应为「{expected_hour_gan}」'
                    f'（早子时 {expected_hour_gan}子）或「{late_zi_gan}」'
                    f'（晚子时 {late_zi_gan}子），而非「{hour_gz}」'
                )
        else:
            # sect == 1（晚子时按次日日柱）：无论早/晚子时，时干均严格与所填日柱的日干一致
            if hour_gan != expected_hour_gan:
                if hour_gan == late_zi_gan:
                    return [], (
                        f'时柱不符合五鼠遁（当前流派 sect=1 晚子时按次日日柱）：'
                        f'{day_gan}日 子时应为「{expected_hour_gan}子」，而非「{hour_gz}」'
                        '（若该四柱按晚子时当日日柱排盘，请切换至 sect=2）'
                    )
                return [], (
                    f'时柱不符合五鼠遁：{day_gan}日 子时的时干应为「{expected_hour_gan}」'
                    f'（{expected_hour_gan}子），而非「{hour_gz}」'
                )
    else:
        if hour_gan != expected_hour_gan:
            return [], (
                f'时柱不符合五鼠遁：{day_gan}日 {hour_zhi}时的时干应为「{expected_hour_gan}」'
                f'（{expected_hour_gan}{hour_zhi}），而非「{hour_gz}」'
            )

    return cleaned, ''


def parse_sizhu_input(
    sizhu_text: Optional[str] = None,
    year_gz: Optional[str] = None,
    month_gz: Optional[str] = None,
    day_gz: Optional[str] = None,
    hour_gz: Optional[str] = None,
    sect: int = 2,
) -> Tuple[List[str], str]:
    """
    解析并校验四柱输入，支持：
    - 四个独立参数 (year_gz, month_gz, day_gz, hour_gz)
    - 单字符串 sizhu_text（空格、中英文冒号、逗号、斜杠、换行、或 8 字连写均可）
    返回 (pillars_list, error_str)；合法时 error_str 为 ''，非法时 pillars_list 为 []。
    """
    individual = [
        str(year_gz or '').strip(),
        str(month_gz or '').strip(),
        str(day_gz or '').strip(),
        str(hour_gz or '').strip(),
    ]
    if any(individual):
        missing = [PILLAR_NAMES[i] for i, v in enumerate(individual) if not v]
        if missing:
            return [], f'请完整填写四柱干支，当前缺少：{"、".join(missing)}'
        return _validate_pillars(individual, sect=sect)

    tokens, err = _tokenize_sizhu_text(sizhu_text or '')
    if err:
        return [], err
    return _validate_pillars(tokens, sect=sect)


def _slot_meta(hour_zhi: str, slot_kind: str) -> Tuple[str, str, int, int]:
    """返回 (shichen, time_range, h_start, h_end)。"""
    if hour_zhi == '子':
        if slot_kind == 'late_zi':
            return '晚子时', '23:00-23:59', 23, 23
        return '早子时', '00:00-00:59', 0, 0
    z_idx = ZHI_INDEX[hour_zhi]
    h_start = z_idx * 2 - 1
    h_end = z_idx * 2
    return f'{hour_zhi}时', f'{h_start:02d}:00-{h_end:02d}:59', h_start, h_end


def _build_probe_times(
    year: int,
    month: int,
    day: int,
    hour_zhi: str,
    slot_kind: str,
    start_jie: Optional[Solar] = None,
    end_jie: Optional[Solar] = None,
) -> List[Tuple[int, int]]:
    """
    构造指定日期与时辰段内的探测 (hour, minute) 序列：
    - 常规日优先命中时辰中点（与 lunar-python / 常见真太阳时默认一致）；
    - 交节气边界日自动加入交节后 +1 分 / 交节前 -1 分及首尾安全分钟，避免 :00 落错节气侧。
    """
    _, _, h_start, h_end = _slot_meta(hour_zhi, slot_kind)
    probes: List[Tuple[int, int]] = []

    def _add(h: int, m: int) -> None:
        if h_start <= h <= h_end and 0 <= m <= 59 and (h, m) not in probes:
            probes.append((h, m))

    if hour_zhi == '子':
        h0 = 23 if slot_kind == 'late_zi' else 0
        for m in (30, 5, 55, 0, 59):
            _add(h0, m)
    else:
        _add(h_end, 0)
        _add(h_end, 30)
        _add(h_start, 30)
        _add(h_end, 55)
        _add(h_start, 5)
        _add(h_end, 59)
        _add(h_start, 0)

    # 针对 start_jie（入本节之后）与 end_jie（交下节之前）精确补点
    for jie_solar, is_start in ((start_jie, True), (end_jie, False)):
        if jie_solar is None:
            continue
        if (jie_solar.getYear(), jie_solar.getMonth(), jie_solar.getDay()) != (year, month, day):
            continue
        jh = jie_solar.getHour()
        jm = jie_solar.getMinute()
        if h_start <= jh <= h_end:
            if is_start:
                # 交节后 +1 分钟（处理秒数非 0 时 pa_pan(second=0) 被判在节前的情况）
                if jm < 59:
                    _add(jh, jm + 1)
                elif jh < h_end:
                    _add(jh + 1, 0)
                _add(jh, jm)
                _add(h_end, 59)
            else:
                # 交下节前 -1 分钟
                if jm > 0:
                    _add(jh, jm - 1)
                elif jh > h_start:
                    _add(jh - 1, 59)
                _add(h_start, 0)

    return probes


def _verify_candidate_with_pa_pan(
    target_pillars: List[str],
    gender: str,
    sect: int,
    year: int,
    month: int,
    day: int,
    hour_zhi: str,
    slot_kind: str,
    start_jie: Optional[Solar] = None,
    end_jie: Optional[Solar] = None,
) -> Optional[Dict[str, Any]]:
    """
    强制通过 bazi_pan.pa_pan() 进行 100% 往返校验，并构建候选记录及风险提示。
    """
    probes = _build_probe_times(
        year=year,
        month=month,
        day=day,
        hour_zhi=hour_zhi,
        slot_kind=slot_kind,
        start_jie=start_jie,
        end_jie=end_jie,
    )

    matched_chart: Optional[Dict[str, Any]] = None
    matched_hm: Optional[Tuple[int, int]] = None

    for h, m in probes:
        try:
            chart = bazi_pan.pa_pan(
                gender=gender,
                year=year,
                month=month,
                day=day,
                hour=h,
                minute=m,
                is_lunar=False,
                sect=sect,
                include_liuyue=False,
            )
        except Exception:
            continue
        got_pillars = [chart['四柱'][k]['pillar'] for k in PILLAR_NAMES]
        if got_pillars == target_pillars:
            matched_chart = chart
            matched_hm = (h, m)
            break

    if matched_chart is None or matched_hm is None:
        return None

    h, m = matched_hm
    shichen, time_range, _, _ = _slot_meta(hour_zhi, slot_kind)
    solar_str = f'{year:04d}-{month:02d}-{day:02d}'

    solar_obj = Solar.fromYmdHms(year, month, day, h, m, 0)
    lunar_obj = solar_obj.getLunar()
    is_leap_month = lunar_obj.getMonth() < 0
    lunar_month_cn = lunar_obj.getMonthInChinese()

    jie_qi = matched_chart.get('jie_qi') or {}
    prev_time = str(jie_qi.get('prev_time') or '')
    next_time = str(jie_qi.get('next_time') or '')
    prev_name = str(jie_qi.get('prev_name') or '')
    next_name = str(jie_qi.get('next_name') or '')

    is_prev_jie_day = prev_time.startswith(solar_str)
    is_next_jie_day = next_time.startswith(solar_str)
    is_jieqi_day = is_prev_jie_day or is_next_jie_day
    is_zi_hour = (hour_zhi == '子')

    warnings: List[str] = []
    if is_zi_hour:
        if sect == 1:
            if slot_kind == 'late_zi':
                warnings.append(
                    '早/晚子时跨日口径风险（sect=1）：此为前一日晚子时（23:00-23:59），'
                    '与次日早子时八字完全相同但农历日期差一天、紫微盘不同，请核实准确时刻。'
                )
            else:
                warnings.append(
                    '早/晚子时跨日口径风险（sect=1）：此为当日早子时（00:00-00:59），'
                    '与前一日晚子时八字完全相同但农历日期差一天、紫微盘不同，请核实准确时刻。'
                )
        else:
            if slot_kind == 'late_zi':
                warnings.append(
                    '晚子时跨日口径风险（sect=2）：此为晚子时（23:00-23:59），'
                    '八字按当日日柱但时干进次日，紫微斗数晚子时亦可能换日安星，请核实具体分钟。'
                )
            else:
                warnings.append(
                    '早/晚子时跨日口径风险：此为早子时（00:00-00:59），'
                    '若命主实际生于前一日23:00-23:59且原盘按次日日柱口径，请切换 sect=1 核对。'
                )

    if is_leap_month:
        warnings.append(
            f'农历闰月紫微核对提示：该日属农历{lunar_month_cn}月，'
            '八字按节气不受闰月影响，但紫微斗数各派对闰月处理有别（iztro 默认按 fixLeap 处理），请留意核对。'
        )

    if is_prev_jie_day:
        warnings.append(
            f'交节气日边界提示：当日交「{prev_name}」（{prev_time}），'
            '须生于交节之后方为本四柱，请核实出生具体时分。'
        )
    if is_next_jie_day:
        warnings.append(
            f'交节气日边界提示：当日将交「{next_name}」（{next_time}），'
            '须生于交节之前方为本四柱，请核实出生具体时分。'
        )

    if is_zi_hour or is_jieqi_day:
        warnings.append(
            '真太阳时经度边界提示：若出生地经度明显偏离东经120°，'
            '子时跨日或交节气边界时刻可能因真太阳时换算发生偏移，请结合出生地核实。'
        )

    return {
        'solar': solar_str,
        'year': year,
        'month': month,
        'day': day,
        'hour': h,
        'minute': m,
        'shichen': shichen,
        'time_range': time_range,
        'lunar': matched_chart['农历'],
        'is_leap_month': is_leap_month,
        'is_jieqi_day': is_jieqi_day,
        'sect': sect,
        'is_modern_preferred': MODERN_YEAR_MIN <= year <= MODERN_YEAR_MAX,
        'warnings': warnings,
    }


def _enumerate_candidate_slots(
    year_gz: str,
    month_gz: str,
    day_gz: str,
    hour_gz: str,
    sect: int,
    start_year: int,
    end_year: int,
) -> List[Tuple[int, int, int, str, Optional[Solar], Optional[Solar]]]:
    """
    枚举 [start_year, end_year] 内所有可能的 (year, month, day, slot_kind, start_jie, end_jie) 候选槽位：
    1. 结合 lunar_python.Solar.fromBaZi 直接命中的日期；
    2. 按 60 年周期扫描每个匹配年柱的节气月令窗口 [start_jie, end_jie]，覆盖：
       - 超出 datetime.now().year 的未来年份（如至 2040）
       - 交节气当日（包括 29/30/31/32 天月令尾部）
       - sect=1 子时同时覆盖当日早子时与前一日晚子时
       - sect=2 早子时与晚子时严格区分
    """
    hour_zhi = hour_gz[1]
    day_gan_idx = GAN_INDEX[day_gz[0]]
    early_zi_gan = GAN_LIST[(day_gan_idx % 5) * 2]

    if hour_zhi != '子':
        target_slots = ['normal']
    elif sect == 2:
        target_slots = ['early_zi'] if hour_gz[0] == early_zi_gan else ['late_zi']
    else:
        # sect == 1：早子时（当日 00:xx）与晚子时（前一日 23:xx）均可对应同一四柱
        target_slots = ['early_zi', 'late_zi']

    seen_keys = set()
    slots: List[Tuple[int, int, int, str, Optional[Solar], Optional[Solar]]] = []

    def _register(
        y: int,
        m: int,
        d: int,
        slot_kind: str,
        s_jie: Optional[Solar],
        e_jie: Optional[Solar],
    ) -> None:
        if not (start_year <= y <= end_year):
            return
        key = (y, m, d, slot_kind)
        if key in seen_keys:
            return
        seen_keys.add(key)
        slots.append((y, m, d, slot_kind, s_jie, e_jie))

    # 1. 按 60 年周期与精确节气窗口枚举（提供准确的 start_jie / end_jie 元数据）
    m_idx = (ZHI_INDEX[month_gz[1]] - 2) % 12  # 寅=0 .. 丑=11
    start_jie_name = Lunar.JIE_QI_IN_USE[4 + m_idx * 2]
    end_jie_name = Lunar.JIE_QI_IN_USE[4 + (m_idx + 1) * 2]
    target_day_jz_idx = LunarUtil.getJiaZiIndex(day_gz)

    # 计算第一个 >= (start_year - 1) 且年柱 == year_gz 的农历基准年
    # 公元 4 年为甲子年（index 0）
    year_jz_idx = LunarUtil.getJiaZiIndex(year_gz)
    base_y = start_year - 1
    rem = (year_jz_idx - ((base_y - 4) % 60)) % 60
    y_cycle = base_y + rem

    # 需检查到 end_year + 1 防止跨年边界遗漏，但最小不低于 1900（lunar-python 有效历表范围内）
    while y_cycle <= end_year + 1:
        if y_cycle >= 1899:
            try:
                jie_qi_table = Lunar.fromYmd(y_cycle, 1, 1).getJieQiTable()
                start_jie = jie_qi_table[start_jie_name]
                end_jie = jie_qi_table[end_jie_name]

                start_day_solar = Solar.fromYmd(
                    start_jie.getYear(), start_jie.getMonth(), start_jie.getDay()
                )
                start_day_jz_idx = LunarUtil.getJiaZiIndex(
                    start_day_solar.getLunar().getDayInGanZhiExact2()
                )
                day_offset = (target_day_jz_idx - start_day_jz_idx) % 60

                # 一个节气月最长 32 天；对 sect=1 晚子时（前一日 23:xx），D 可为 end_day + 1（offset <= 33）
                if day_offset <= 33:
                    cand_day = start_day_solar.next(day_offset) if day_offset > 0 else start_day_solar
                    for slot_kind in target_slots:
                        if sect == 1 and slot_kind == 'late_zi':
                            prev_day = cand_day.next(-1)
                            _register(
                                prev_day.getYear(),
                                prev_day.getMonth(),
                                prev_day.getDay(),
                                'late_zi',
                                start_jie,
                                end_jie,
                            )
                        else:
                            _register(
                                cand_day.getYear(),
                                cand_day.getMonth(),
                                cand_day.getDay(),
                                slot_kind,
                                start_jie,
                                end_jie,
                            )
            except Exception:
                pass
        y_cycle += 60

    # 2. 同时调用 lunar_python.Solar.fromBaZi 兜底补齐（防止任何特殊节气历表差异）
    try:
        from_bazi_base = max(1900, start_year - 1)
        if from_bazi_base <= datetime.now().year:
            for s in Solar.fromBaZi(
                year_gz, month_gz, day_gz, hour_gz, sect=sect, base_year=from_bazi_base
            ):
                if hour_zhi == '子':
                    sk = 'late_zi' if s.getHour() == 23 else 'early_zi'
                else:
                    sk = 'normal'
                if sk in target_slots:
                    _register(s.getYear(), s.getMonth(), s.getDay(), sk, None, None)
                    if sect == 1 and hour_zhi == '子' and sk == 'early_zi':
                        prev_d = s.next(-1)
                        _register(
                            prev_d.getYear(),
                            prev_d.getMonth(),
                            prev_d.getDay(),
                            'late_zi',
                            None,
                            None,
                        )
    except Exception:
        pass

    return slots


def reverse_sizhu(
    year_gz: str,
    month_gz: str,
    day_gz: str,
    hour_gz: str,
    gender: str = '男',
    sect: int = 2,
    start_year: int = 1900,
    end_year: int = 2040,
    year_hint: Optional[int] = None,
) -> Dict[str, Any]:
    """
    根据四柱反推所有符合条件的公历出生时刻，并 100% 经由 bazi_pan.pa_pan() 往返核验。
    """
    sect_val = _normalize_sect(sect)
    gender_val = '女' if str(gender or '').strip() == '女' else '男'

    try:
        sy = int(start_year)
        ey = int(end_year)
    except (TypeError, ValueError):
        return {
            'ok': False,
            'error': '检索起止年份须为有效整数',
            'pillars': [],
            'sect': sect_val,
            'count': 0,
            'candidates': [],
        }

    if sy < 1900 or ey > 2100 or sy > ey:
        return {
            'ok': False,
            'error': f'检索年份范围无效（须满足 1900 <= start_year <= end_year <= 2100，当前为 {sy}–{ey}）',
            'pillars': [],
            'sect': sect_val,
            'count': 0,
            'candidates': [],
        }

    hint_val: Optional[int] = None
    if year_hint is not None and str(year_hint).strip() != '':
        try:
            hint_val = int(year_hint)
        except (TypeError, ValueError):
            return {
                'ok': False,
                'error': f'大致年份「{year_hint}」不是有效年份整数',
                'pillars': [],
                'sect': sect_val,
                'count': 0,
                'candidates': [],
            }

    pillars, err = parse_sizhu_input(
        year_gz=year_gz,
        month_gz=month_gz,
        day_gz=day_gz,
        hour_gz=hour_gz,
        sect=sect_val,
    )
    if err:
        return {
            'ok': False,
            'error': err,
            'pillars': [],
            'sect': sect_val,
            'count': 0,
            'candidates': [],
        }

    y_gz, m_gz, d_gz, h_gz = pillars
    hour_zhi = h_gz[1]

    raw_slots = _enumerate_candidate_slots(
        year_gz=y_gz,
        month_gz=m_gz,
        day_gz=d_gz,
        hour_gz=h_gz,
        sect=sect_val,
        start_year=sy,
        end_year=ey,
    )

    candidates: List[Dict[str, Any]] = []
    for y, m, d, slot_kind, start_jie, end_jie in raw_slots:
        cand = _verify_candidate_with_pa_pan(
            target_pillars=pillars,
            gender=gender_val,
            sect=sect_val,
            year=y,
            month=m,
            day=d,
            hour_zhi=hour_zhi,
            slot_kind=slot_kind,
            start_jie=start_jie,
            end_jie=end_jie,
        )
        if cand is not None:
            candidates.append(cand)

    # 排序：若提供 year_hint 按年份距离升序；否则常用年代 (1945–2020) 优先，其内按年份降序
    if hint_val is not None:
        candidates.sort(
            key=lambda c: (
                abs(c['year'] - hint_val),
                -c['year'],
                -c['month'],
                -c['day'],
                -c['hour'],
            )
        )
    else:
        candidates.sort(
            key=lambda c: (
                0 if c['is_modern_preferred'] else 1,
                -c['year'],
                -c['month'],
                -c['day'],
                -c['hour'],
            )
        )

    if candidates:
        message = f'共反推出 {len(candidates)} 个候选公历日期（均已通过八字引擎 100% 往返校验）'
    else:
        message = (
            f'四柱干支符合六十甲子、五虎遁与五鼠遁规则，但在公历 {sy}–{ey} 年间无匹配日期'
            '（该日柱未落入对应年月的节气月令区间内，建议核对干支或调整检索年份范围）。'
        )

    return {
        'ok': True,
        'pillars': pillars,
        'sect': sect_val,
        'gender': gender_val,
        'start_year': sy,
        'end_year': ey,
        'year_hint': hint_val,
        'count': len(candidates),
        'candidates': candidates,
        'message': message,
    }
