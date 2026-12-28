# -*- coding: utf-8 -*-
"""
精琢 V1.2.5 · 八字与紫微天地人三盘 —— 莫奈印象派网页版
- 八字引擎：6tail/lunar-python
- 紫微引擎：SylarLong/iztro（前端离线核心包，支持天地人三盘 + 自化 + 飞宫）
- AI 解盘：支持阿里云百炼 Qwen（OpenAI 兼容流式 SSE）及自定义紫微断命法规则库
"""

from datetime import datetime, timezone
import json
import os
import re
import sys
import tempfile
import threading
import urllib.error
import urllib.request
import uuid

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from flask import Flask, Response, jsonify, render_template, request, stream_with_context
from bazi_pan import (
    compute_liuyue_for_year,
    format_bazi_ai_digest,
    format_result,
    get_leap_month,
    pa_pan,
)
from bazi_calibration import (
    build_annual_dayun_bands,
    build_risk_timeline,
    build_static_myth_busters,
    build_traditional_annual_notes,
    evaluate_calibrated_signals,
    resolve_bazi_chart,
)
from sizhu_reverse import parse_sizhu_input, reverse_sizhu
from spec.build_prompt import BANNED_WORDS, load_registry, render_checklist

ENGINE_VERSION = 'V5.1'
DEFAULT_PROMPT_MODE = 'full'
VALID_PROMPT_MODES = ('full', 'compact')
DEFAULT_RESPONSE_STYLE = 'pro'
VALID_RESPONSE_STYLES = ('plain', 'pro')
COMPACT_OVER_8K_THRESHOLD = 8000
RULES_PATH = os.path.join(BASE_DIR, 'ziwei_rules.md')


def _env_flag(name: str) -> bool:
    return str(os.environ.get(name, '')).strip().lower() in ('1', 'true', 'yes', 'on')


DESKTOP_MODE = _env_flag('JINGZHUO_DESKTOP_MODE')
SKIP_ENV_FILE = DESKTOP_MODE or _env_flag('JINGZHUO_SKIP_ENV_FILE')
DATA_DIR = os.environ.get('JINGZHUO_DATA_DIR', '').strip()

AI_ENV_FILE = (
    os.environ.get('AIXIANGFA_EVAL_ENV')
    or os.path.expanduser('~/.aixiangfa_eval.env')
)
BUNDLED_TOKEN_PLAN_ENV = os.path.join(BASE_DIR, 'private_token_plan.env')


def _parse_env_file(path: str) -> dict:
    values = {}
    try:
        with open(path, 'r', encoding='utf-8') as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                key, val = line.split('=', 1)
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key:
                    values[key] = val
    except FileNotFoundError:
        pass
    return values


def _load_env_file(path: str) -> None:
    for key, val in _parse_env_file(path).items():
        os.environ[key] = val


if not SKIP_ENV_FILE:
    _load_env_file(AI_ENV_FILE)

_BUNDLED_TOKEN_PLAN_VALUES = _parse_env_file(BUNDLED_TOKEN_PLAN_ENV)
_BUNDLED_TOKEN_PLAN_KEY = _BUNDLED_TOKEN_PLAN_VALUES.get('TOKEN_PLAN_API_KEY', '').strip()
_BUNDLED_TOKEN_PLAN_BASE_URL = _BUNDLED_TOKEN_PLAN_VALUES.get('TOKEN_PLAN_BASE_URL', '').strip()

TOKEN_PLAN_PRESET_ID = 'aliyun-token-plan-qwen4-max'
TOKEN_PLAN_DEFAULT_BASE_URL = (
    'https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1'
)
TOKEN_PLAN_MODEL = 'qwen4-max'
TOKEN_PLAN_MAX_TOKENS = 32000
TOKEN_PLAN_MIN_MAX_TOKENS = 16384
TOKEN_PLAN_TEMPERATURE = 0.2


def _token_plan_base_url() -> str:
    if _BUNDLED_TOKEN_PLAN_BASE_URL:
        return _BUNDLED_TOKEN_PLAN_BASE_URL.strip().rstrip('/')
    if DESKTOP_MODE:
        return TOKEN_PLAN_DEFAULT_BASE_URL.strip().rstrip('/')
    return (
        os.environ.get('TOKEN_PLAN_BASE_URL')
        or TOKEN_PLAN_DEFAULT_BASE_URL
    ).strip().rstrip('/')


def _token_plan_api_key() -> str:
    if _BUNDLED_TOKEN_PLAN_KEY:
        return _BUNDLED_TOKEN_PLAN_KEY
    if DESKTOP_MODE:
        return ''
    return (
        os.environ.get('TOKEN_PLAN_API_KEY')
        or os.environ.get('DASHSCOPE_API_KEY')
        or ''
    ).strip()


DEFAULT_BASE_URL = (
    _token_plan_base_url()
    if _BUNDLED_TOKEN_PLAN_KEY
    else (
        'https://dashscope.aliyuncs.com/compatible-mode/v1'
        if DESKTOP_MODE
        else os.environ.get(
            'QWEN_BASE_URL',
            'https://dashscope.aliyuncs.com/compatible-mode/v1',
        )
    )
)
DEFAULT_MODEL = (
    TOKEN_PLAN_MODEL
    if _BUNDLED_TOKEN_PLAN_KEY
    else ('qwen-plus' if DESKTOP_MODE else os.environ.get('QWEN_MODEL', 'qwen-plus'))
)


def _redact_secret(text: str, extra_secret: str = '') -> str:
    if not text:
        return ''
    out = str(text)
    for secret in (_BUNDLED_TOKEN_PLAN_KEY, str(extra_secret or '').strip()):
        if secret:
            out = out.replace(secret, '***')
    return out


def _ai_presets() -> list:
    description = (
        '已内置私用阿里云百炼 Token 套餐通道（qwen4-max），开箱即用无需手填 API Key。'
        if _BUNDLED_TOKEN_PLAN_KEY
        else '一键选用阿里云百炼 Token 套餐通道，Base URL / 模型自动填充，API Key 由服务端安全注入，无需手填。'
    )
    return [
        {
            'id': TOKEN_PLAN_PRESET_ID,
            'label': '阿里云 Token 套餐 · qwen4-max',
            'provider': '阿里云百炼 Token 套餐',
            'base_url': _token_plan_base_url(),
            'model': TOKEN_PLAN_MODEL,
            'has_server_key': bool(_token_plan_api_key()),
            'temperature': TOKEN_PLAN_TEMPERATURE,
            'max_tokens': TOKEN_PLAN_MAX_TOKENS,
            'description': description,
        },
    ]


def _find_preset(preset_id: str):
    for preset in _ai_presets():
        if preset['id'] == preset_id:
            return preset
    return None


def _resolve_ai_request(payload: dict) -> dict:
    preset_id = str(payload.get('preset_id', '') or '').strip()
    preset = _find_preset(preset_id) if preset_id else None
    if preset:
        return {
            'preset': preset,
            'base_url': preset['base_url'],
            'model': preset['model'],
            'api_key': _token_plan_api_key(),
        }
    return {
        'preset': None,
        'base_url': str(payload.get('base_url', DEFAULT_BASE_URL) or DEFAULT_BASE_URL).strip(),
        'model': str(payload.get('model', DEFAULT_MODEL) or DEFAULT_MODEL).strip(),
        'api_key': _resolve_api_key(payload),
    }

HOUR_UNKNOWN_CORE = (
    r'(?:(?:不知道|不清楚|不记得|忘了|忘记|没有|缺|无)(?:具体|准确|确切|确切的)?(?:出生)?时辰'
    r'|未知(?:出生)?时辰'
    r'|(?:出生)?时辰(?:未知|不详|不清楚|不确定|不明|不知道|没有)'
    r'|不知道(?:大概|具体)?几点(?:出生|生))'
)
HOUR_UNKNOWN_PATTERN = re.compile(HOUR_UNKNOWN_CORE)
HOUR_UNKNOWN_HYPOTHETICAL_PATTERN = re.compile(
    r'(?:如果|假如|假设|要是|若是|万一|若)[^，。！？?!；;\n]{0,8}' + HOUR_UNKNOWN_CORE
    + r'|' + HOUR_UNKNOWN_CORE + r'\s*(?:能算吗|可以算吗|能不能算|可不可以算|能看吗|可以看吗|能不能看|准不准|准吗|行吗|行不行|怎么算|能排盘吗|可以排盘吗)'
)

CUSTOM_RULES_OVERLAY_HEADER = '=== 【用户自定义规则（最高优先级，全量生效；与标准规则冲突时以此为准）】 ==='
CUSTOM_RULES_REPLACE_HEADER = '=== 【用户自定义规则（最高优先级，全量生效；全文替换）】 ==='

HOUR_UNKNOWN_WARNING = (
    '⚠️【缺时辰强拦截】未提供确切出生时辰，已停用时柱食伤财 C(-1) 减分；'
    '禁止做时柱 C 减分与紫微斗数十二宫定盘硬断，请明确告知命主核实确切出生时辰后再作时柱与紫微精断。'
)

REALWORLD_CALIBRATION_GUARDRAILS_FULL = (
    '【V5.3 现实校准、极值软降权与双分支输出护栏】\n'
    '- 婚险S=0定位：婚险S=0仅表示未检出高危离异硬象，绝不等于「必然已婚或不离」；仍须核查夫妻空宫/冲穿/反吟/大运透伤官或伏吟日支；若命主偏年轻（≤30岁），婚变概率仅作长期基线，严禁机械外推为当前已离婚（优先考虑恋爱磨合/争吵/未婚分支）。\n'
    '- 极值放行门槛（软降权，非0%硬排）：富豪/上市公司高管/极端戏剧事件若具备 ≥2 条独立强信号共振（含八字食伤生财三条件/食伤旺≥3/官印同现/真假从格、紫微天盘长连环忌终六内/父母飞D入六内/迁移见禄存等）且无未化解软折减压顶项（如印透压上限、官杀偏多缺印化0.45x软折减）时可直接放行高阶档位；未达门槛或存在软折减项时实行「极值软降权」（绝非0%硬排，不搞一刀切封杀），默认主看常规档，若现实起点锚点或多宫强指向高阶仍可保留。\n'
    '- 双分支输出规范：对所有存在不确定性的命理层次与未来流年推演，必须明确给出「主概率走向 + 同源风险分支」（同一象义结构下将常规主路径与高阶/低阶同源分支并列说明，并标明把握度）。\n'
    '- 托底与弱乘数边界：①四库≥2仅托底线（普通→小康），不计入极值强信号，严禁据此突破「印透压上限」或忽略破财流运去猜高管/大赚/无卡债；'
    '②食伤生财防负债仅降大盘破产基准，不豁免劫财运/破军财帛/忌终六外等现金流吃紧或卡债风险；'
    '③OR<2.0的弱乘数（如父财墓1.55x）与G-04/H-02未引动降级为弱参考，严禁压过强飞宫或具体流年双盘婚象；'
    '④无OR≥2.0硬规则锁死时，遵循现实基础率（奥卡姆剃刀），优先常见现实表达，不靠多层字面象法硬凑罕见戏剧剧本。'
)

PRE_REASONING_SELF_CHECK_HEADER = '=== 【推演前强制自查 · 6 条防错纠偏红线】 ==='
PRE_REASONING_SELF_CHECK_BLOCK = (
    f'{PRE_REASONING_SELF_CHECK_HEADER}\n'
    '1. 禁止「见冲必凶 / 重刑冲轻吉象」：流年冲日柱或大运刑冲只主「强变动、换环境、离乡远行、跳档切换」，绝不等同考试考砸、发挥打折、手术或破败；吉凶须结合流年喜用神、紫微流福总阀门与同年婚喜/进财定性——无流福凶闸且喜用得力或命中婚喜/进财象时，优先按「变动冲高/离乡升学/婚喜」解，禁止凭冲刑一票判凶。\n'
    '2. 禁止死背「年月见财官=家境富裕」：原局身弱(<35%)遇官杀/财星重压年月或年月相冲破祖宅，须先查身强弱、比劫夺财与父母宫损象，不得套旧口诀直断富裕。\n'
    '3. 禁止弱象极端化与猎奇脑补（奥卡姆剃刀）：无极端硬闸且年龄≤30岁时，不得凭单一辅星（左辅/右弼）或空宫脑补极低先验猎奇剧情（出轨同性、暴毙、坐牢等），主结论必守常规高先验分支。\n'
    '4. 「极值放行」≠默认暴富：极值放行只代表取消一票否决，绝不等于默认判横财或暴富；年轻盘常规流年主结论仍守稳态分支，高阶爆发只放同源次分支。\n'
    '5. 感情「合中有暗昧/夺象」必双查：流年配偶星来合但运年伴感情宫暗昧、口舌、流夫离D、二四飞D(非领证)或比劫争合时，不得单一断「新桃花/稳成」，须同步点出恋爱波折、第三者介入/被截胡或散场风险；「二四飞D(非领证)+地/人盘流夫离D」同亮时，优先压制单条结婚信号，判恋爱波折/分手。\n'
    '6. 单年回溯与预测收住铁口口气：具体某年（高考/升迁/感情结果）缺乏现实反馈验证前，不得下「发挥有折扣」「必失败」等绝对化小标题，须老实标明「强变动年」并同时给出正反两分支（喜用冲高跳档 vs 遇阻折腾落差），邀命主反馈实情后再校准后续年份。'
)

PLAIN_RESPONSE_STYLE_HEADER = '=== 【前台表达模式：大白话极简版（仅约束最终正文，不降内部推演）】 ==='
PLAIN_RESPONSE_STYLE_BLOCK = (
    f'{PLAIN_RESPONSE_STYLE_HEADER}\n'
    '1. 内部推演不降标：你的内部思考与核验过程必须 100% 严格执行上方全部 V5.3 八字 + 紫微天地人三盘 + 校准概率 + 现实起点锚点（life_anchors）+ 双分支与伦理护栏规则，不得跳过任何一项检查或偷工减料。\n'
    '2. 仅约束最终呈现给用户的正文（覆盖上文专业版分栏输出格式）：将全文控制在 **500–800 字** 左右的清爽大白话，让完全不懂命理的普通人一眼读懂、直击重点。\n'
    '3. 禁止术语堆砌与参数裸奔：最终正文中不得出现或堆砌原始术数术语与统计指标（如飞D、向心、离心、归魂、共宗、O/E、倍率如2.54x、S=1.5、C=-1、来因宫、化禄/化权/化科/化忌、四化链路、p值、留出集、长连环忌、六内六外等），所有命理结论必须全部翻译成日常人话；禁止照抄原始排盘表或铺垫冗长免责声明。\n'
    '4. 缺时辰或数据不足时的拦截底线仍须用直白人话优先提醒；其余情况按以下 4 段紧凑结构作答（结合用户具体问题自然微调）：\n'
    '   - **一句话定调**：直接说出核心判断，并紧扣已填现实起点锚点（未填则按常规现实基准）。\n'
    '   - **核心走向与风险提醒**：分块各用 2–4 句大白话，同时说清「主概率走向」与「同源备选风险分支」，不打太极、不下绝对铁口。\n'
    '   - **近期关键节点**：只挑最值得留意的 1–2 个年份或阶段直接提醒，机会与风险两面分量相当，不报流水账。\n'
    '   - **务实建议（有依据才给）**：有依据时给出至多两条具体、能照做的做法；没有依据就写看不出来，不为凑建议硬写，也不用安慰或打气的话。'
)

AGE_CALIBER_HARD_CONSTRAINT_HEADER = '=== 【命主年龄口径硬约束（最高优先级，先于一切推演）】 ==='
AGE_CALIBER_HARD_CONSTRAINT_BLOCK = (
    f'{AGE_CALIBER_HARD_CONSTRAINT_HEADER}\n'
    '- 命主年岁一律用八字引擎 liu_nian.age（立春换年虚岁）；禁止用农历年、紫微 nominalAge 或当前年份自行推算年岁。\n'
    '- 紫微年龄（标注为「紫微农历岁」）仅用于定位大限/流年宫位，禁止用它写命主年岁；同一段话只用一个年龄口径，并注明「虚岁」。'
)

EVIDENCE_TIER_HARD_CONSTRAINT_HEADER = '=== 【时间轴与 AI 证据分级硬约束（与前端时间轴保持同一把尺）】 ==='
EVIDENCE_TIER_HARD_CONSTRAINT_BLOCK = (
    f'{EVIDENCE_TIER_HARD_CONSTRAINT_HEADER}\n'
    '- 已审核年度统计参考（仅限 7 项）：仅 S1 / S2 / K9 / B9 / liunian_cai_branch / M-02 / M-05 属于本项目已审核的年度统计参考，且均无个人绝对概率，不可表述为个人命中百分比或必然结果。\n'
    '- 其余规则分级标注：除上述 7 项外的其余规则（如紫微大官飞权/禄入流官、流命向心财田、传统十神/冲合象法等，其中大官飞权/禄与流命向心财田在另一批样本未复现，仅 0.92 / 1.06 / 0.81）若提及，必须明确标为「传统视角 / 未复现参考」；禁止说成「高发升职」「铁定录用」「肯定发财」，须与前端时间轴口径一致。'
)

EXPERIENCE_FIRST_BLOCK = (
    '=== 【用户亲身经历优先（细问某一年时同样适用）】 ===\n'
    '- 用户写出的这一年实际经历是第一手事实，优先于命盘提示、统计参考与传统口诀；不得拿提示去改写、淡化或反驳用户讲的经历。\n'
    '- 提示与用户经历对不上时，直接说对不上，并说明统计提示只是群体关联、分不出好事坏事；不得事后硬圆，也不得把坏事讲成好事。\n'
    '- 好的、坏的都要讲；看不出来就说看不出来，不要只挑顺耳的话，也不要用建议话术替代对经历的判断。'
)

LIFE_ANCHOR_FIELDS = (
    ('education', '学历', 40),
    ('career_stage', '当前职业', 40),
    ('family_tier', '经济起点', 40),
    ('marriage_status', '婚恋现状', 40),
    ('note', '补充', 120),
)
_HTML_TAG_RE = re.compile(r'<[^>]*>')
_ANCHOR_WS_RE = re.compile(r'[\r\n\t]+')
_MULTI_SPACE_RE = re.compile(r'\s{2,}')


def normalize_life_anchors(raw) -> dict:
    """规范化可选的命主现实起点锚点（life_anchors）；全空或非法输入返回空字典 {}。"""
    if not isinstance(raw, dict):
        return {}
    normalized = {}
    for key, _label, max_len in LIFE_ANCHOR_FIELDS:
        val = raw.get(key)
        if val is None or isinstance(val, (bool, dict, list)):
            continue
        cleaned = _HTML_TAG_RE.sub('', str(val))
        cleaned = _ANCHOR_WS_RE.sub(' ', cleaned)
        cleaned = _MULTI_SPACE_RE.sub(' ', cleaned).strip()
        if max_len and len(cleaned) > max_len:
            cleaned = cleaned[:max_len].strip()
        if cleaned:
            normalized[key] = cleaned
    return normalized


def format_life_anchors_block(anchors) -> str:
    """将已填现实起点锚点渲染为高优先级 Prompt 块；若全空则返回空字符串（零字符注入）。"""
    norm = normalize_life_anchors(anchors)
    if not norm:
        return ''
    parts = [
        f'{label}：{norm[key]}'
        for key, label, _max_len in LIFE_ANCHOR_FIELDS
        if key in norm
    ]
    return (
        '【命主现实起点锚点（最高优先级基准，用于收敛「同八字不同命」分支）】\n'
        f'- {" | ".join(parts)}\n'
        '- 执行要求：以以上已知现实为绝对基准，绝不违背已知事实乱猜量级；结合紫微+八字推演趋势时，对不确定事项明确给出「主概率走向 + 同源风险分支」。'
    )

QUERY_YEAR_PATTERN = re.compile(r'(?<!\d)(19\d{2}|20\d{2})(?!\d)')

CANONICAL_ROUTE_TRACKS = ('hunshi', 'caifu', 'liunian', 'shouhun', 'shiye')

FULL_CHART_KEYWORDS = (
    '全盘', '综合', '整体', '全面', '八字怎么样', '紫微怎么样',
    '帮我看看盘', '帮我看看命盘', '全面合参', '综合合参', '总体',
    '全局', '一生运势', '整体命格', '全盘分析',
)

TOPIC_ROUTING_RULES = (
    (
        'marriage',
        ('hunshi', 'shouhun'),
        (
            '婚险', '婚姻', '离婚', '婚恋', '伴侣', '感情', '婚期', '结婚', '领证',
            '桃花', '脱单', '婚变', '配偶', '恋爱', '分手', '二婚', '正缘', '老公',
            '老婆', '丈夫', '妻子', '未婚', '大龄', '催婚', '对象',
        ),
    ),
    (
        'wealth',
        ('caifu', 'liunian'),
        (
            '财富', '财运', '发财', '买房', '负债', '赚钱', '身家', '阶层', '破财',
            '暴富', '小富', '资产', '理财', '投资', '收入', '有钱', '经济', '存款',
            '亏钱', '亏损', '房产', '财库', '偏财', '移民', '出国',
        ),
    ),
    (
        'career',
        ('shiye', 'liunian'),
        (
            '事业', '工作', '体制', '干部', '公务员', '升职', '创业', '跳槽', '职业',
            '晋升', '提拔', '受雇', '上班', '打工', '经商', '自由职业', '离职', '失业',
            '行业', '赛道', '职场', '考公', '编制', '做官', '当官', '老板',
        ),
    ),
    (
        'child',
        ('liunian',),
        (
            '生子', '怀孕', '子女', '孩子', '头胎', '生育', '添丁', '生娃', '备孕',
            '孕产', '宝宝', '儿子', '女儿', '流产', '二胎',
        ),
    ),
    (
        'liunian',
        ('liunian',),
        (
            '流年', '今年', '明年', '大运', '灾病', '手术', '健康', '父母', '丧亲',
            '运势', '大限', '住院', '车祸', '官非', '诉讼', '身体', '生病', '疾病',
            '母亲', '父亲', '爸爸', '妈妈', '长辈', '近两年', '近年', '今岁',
        ),
    ),
)

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, 'templates'),
    static_folder=os.path.join(BASE_DIR, 'static'),
)
app.json.ensure_ascii = False


def _user_rules_path() -> str:
    if DATA_DIR:
        return os.path.join(DATA_DIR, 'ziwei_rules.md')
    return RULES_PATH


def _read_rules() -> str:
    user_path = _user_rules_path()
    if user_path != RULES_PATH and os.path.exists(user_path):
        with open(user_path, 'r', encoding='utf-8') as f:
            return f.read()
    if os.path.exists(RULES_PATH):
        with open(RULES_PATH, 'r', encoding='utf-8') as f:
            return f.read()
    return ''


def _write_rules(content: str) -> None:
    target = _user_rules_path()
    parent = os.path.dirname(target)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(target, 'w', encoding='utf-8') as f:
        f.write(content)


def _resolve_api_key(payload: dict) -> str:
    req_key = str(payload.get('api_key', '') or '').strip()
    if req_key:
        return req_key
    if _BUNDLED_TOKEN_PLAN_KEY:
        return _BUNDLED_TOKEN_PLAN_KEY
    if DESKTOP_MODE:
        return ''
    return (
        os.environ.get('DASHSCOPE_API_KEY')
        or os.environ.get('QWEN_API_KEY')
        or os.environ.get('OPENAI_API_KEY')
        or ''
    ).strip()


# =========================================================================
# 本地命例通讯录存储（跨重启/跨随机端口持久化，原子写入 + 线程锁）
# =========================================================================
_CONTACTS_LOCK = threading.Lock()
CONTACT_NAME_MAX_LEN = 40
CONTACT_GROUP_MAX_LEN = 30
CONTACT_NOTE_MAX_LEN = 500
CONTACT_TEXT_MAX_LEN = 80
CONTACT_NOTE_TITLE_MAX_LEN = 80
CONTACT_NOTE_QUESTION_MAX_LEN = 2000
CONTACT_NOTE_ANSWER_MAX_LEN = 50000
CONTACT_NOTE_KEY_POINT_MAX_COUNT = 8
CONTACT_NOTE_KEY_POINT_MAX_LEN = 300
CONTACT_NOTE_MODEL_MAX_LEN = 80

NOTE_SUMMARIZE_SYSTEM_PROMPT = (
    '你是命理笔记提炼助手。请将下方 AI 解盘原文浓缩为 3–5 条最核心的纯干货要点。\n'
    '严格要求：\n'
    '1. 只用中文输出，每行 1 条，共 3–5 条，每条简明扼要（约 20–60 字）。\n'
    '2. 不要开场白、结束语、推导过程、免责声明、Markdown 标题或星号加粗。\n'
    '3. 只提炼原文中已经明确给出的核心结论、关键节点与可执行建议，绝不编造原文没有的内容。'
)


def _contacts_dir() -> str:
    env_dir = os.environ.get('JINGZHUO_DATA_DIR', '').strip()
    if env_dir:
        return env_dir
    if DATA_DIR:
        return DATA_DIR
    return BASE_DIR


def _contacts_path() -> str:
    return os.path.join(_contacts_dir(), 'contacts.json')


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%fZ')


def _backup_corrupt_contacts(path: str) -> None:
    try:
        ts = datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')
        bak_path = f'{path}.corrupt.{ts}.bak'
        os.replace(path, bak_path)
        sys.stderr.write(f'[contacts] Corrupt contacts.json backed up to {bak_path}\n')
    except OSError as exc:
        sys.stderr.write(f'[contacts] Failed to backup corrupt contacts.json: {exc}\n')


def _normalize_note_record(item) -> dict:
    if not isinstance(item, dict):
        return None
    nid = item.get('id')
    if not isinstance(nid, str) or not nid.strip():
        return None
    answer = item.get('answer')
    if not isinstance(answer, str) or not answer.strip():
        return None
    question = item.get('question') if isinstance(item.get('question'), str) else ''
    title = item.get('title') if isinstance(item.get('title'), str) else ''
    if not title.strip():
        title = _default_note_title(question, answer)
    raw_kps = item.get('key_points')
    key_points = []
    if isinstance(raw_kps, list):
        for kp in raw_kps:
            if isinstance(kp, str) and kp.strip():
                key_points.append(kp.strip()[:CONTACT_NOTE_KEY_POINT_MAX_LEN])
                if len(key_points) >= CONTACT_NOTE_KEY_POINT_MAX_COUNT:
                    break
    model = item.get('model') if isinstance(item.get('model'), str) else ''
    created_at = item.get('created_at') if isinstance(item.get('created_at'), str) else ''
    updated_at = item.get('updated_at') if isinstance(item.get('updated_at'), str) else created_at
    return {
        'id': nid.strip(),
        'title': title.strip()[:CONTACT_NOTE_TITLE_MAX_LEN],
        'question': question,
        'answer': answer,
        'key_points': key_points,
        'model': model.strip()[:CONTACT_NOTE_MODEL_MAX_LEN],
        'created_at': created_at,
        'updated_at': updated_at,
    }


def _sort_contact_notes(notes: list) -> list:
    return sorted(
        notes,
        key=lambda n: (str(n.get('created_at', '')), str(n.get('updated_at', ''))),
        reverse=True,
    )


def _normalize_notes_list(raw_notes) -> list:
    if not isinstance(raw_notes, list):
        return []
    cleaned = []
    for item in raw_notes:
        norm = _normalize_note_record(item)
        if norm is not None:
            cleaned.append(norm)
    return _sort_contact_notes(cleaned)


def _default_note_title(question: str, answer: str) -> str:
    src = (question or '').strip() or (answer or '').strip()
    compact = re.sub(r'\s+', ' ', src).strip()
    if not compact:
        return 'AI 解盘收藏'
    return compact[:24]


def _parse_bool_flag(raw, field_name: str, default: bool = True) -> bool:
    if raw is None:
        return default
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, str):
        low = raw.strip().lower()
        if low in ('true', '1', 'yes', 'on'):
            return True
        if low in ('false', '0', 'no', 'off'):
            return False
    if isinstance(raw, int) and raw in (0, 1):
        return bool(raw)
    raise ValueError(f'字段 {field_name} 必须为布尔值')


def _serialize_contact(contact: dict) -> dict:
    out = dict(contact)
    notes = _normalize_notes_list(out.get('notes'))
    out['notes'] = notes
    out['notes_count'] = len(notes)
    out['hour_known'] = bool(out['hour_known']) if ('hour_known' in out and out['hour_known'] is not None) else True
    return out


def _parse_key_points_field(payload: dict) -> list:
    if 'key_points' not in payload or payload.get('key_points') is None:
        return []
    raw = payload.get('key_points')
    if not isinstance(raw, list):
        raise ValueError('字段 key_points 必须为字符串列表')
    if len(raw) > CONTACT_NOTE_KEY_POINT_MAX_COUNT:
        raise ValueError(f'字段 key_points 最多允许 {CONTACT_NOTE_KEY_POINT_MAX_COUNT} 条')
    points = []
    for item in raw:
        if not isinstance(item, str):
            raise ValueError('字段 key_points 中的每一项必须为字符串')
        cleaned = item.strip()
        if len(cleaned) > CONTACT_NOTE_KEY_POINT_MAX_LEN:
            raise ValueError(f'每条要点长度不能超过 {CONTACT_NOTE_KEY_POINT_MAX_LEN} 字')
        if cleaned:
            points.append(cleaned)
    return points


def _clean_single_key_point(raw_line: str) -> str:
    s = str(raw_line or '').strip()
    if not s:
        return ''
    # 去掉前导 Markdown 标题、项目符号与编号
    s = re.sub(r'^#{1,6}\s*', '', s)
    s = re.sub(r'^(?:[-*•·●▪◦]+|\d+[.、)\]]|[（(]\d+[）)]|[一二三四五六七八九十]+[、.])\s*', '', s)
    # 去掉成对粗体星号
    s = re.sub(r'\*\*([^*]+)\*\*', r'\1', s)
    s = s.strip(' \t\r\n')
    if not s or re.fullmatch(r'[-*=—_·•]{2,}', s):
        return ''
    # 跳过仅有标签头而无实质内容的引导行（如「核心要点：」）
    if s in ('要点：', '要点:', '核心要点：', '核心要点:', '干货要点：', '干货要点:', '总结：', '总结:'):
        return ''
    return s[:CONTACT_NOTE_KEY_POINT_MAX_LEN]


def _parse_summarized_key_points(raw_text: str) -> list:
    text = str(raw_text or '').strip()
    if not text:
        return []
    # 去掉外层代码块围栏
    fence_match = re.match(r'^```(?:json|text|markdown)?\s*\n(.*?)\n```$', text, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()

    candidates = []
    # 兼容 JSON 数组或 {"key_points": [...]} 输出
    if text.startswith('[') or text.startswith('{'):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                candidates = [str(x) for x in parsed if isinstance(x, (str, int, float))]
            elif isinstance(parsed, dict):
                for k in ('key_points', 'points', 'items', 'summary'):
                    if isinstance(parsed.get(k), list):
                        candidates = [str(x) for x in parsed[k] if isinstance(x, (str, int, float))]
                        break
        except (json.JSONDecodeError, ValueError, TypeError):
            candidates = []

    if not candidates:
        candidates = text.splitlines()

    result = []
    seen = set()
    for raw_line in candidates:
        cleaned = _clean_single_key_point(raw_line)
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        result.append(cleaned)
        if len(result) >= 6:
            break
    return result


def _load_contacts_unlocked() -> list:
    path = _contacts_path()
    if not os.path.exists(path):
        return []
    try:
        with open(path, 'r', encoding='utf-8') as f:
            raw = json.load(f)
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
        sys.stderr.write(f'[contacts] Failed to parse contacts.json: {exc}\n')
        _backup_corrupt_contacts(path)
        return []
    except OSError as exc:
        sys.stderr.write(f'[contacts] Failed to read contacts.json: {exc}\n')
        return []

    if isinstance(raw, dict):
        items = raw.get('contacts')
        if not isinstance(items, list):
            sys.stderr.write('[contacts] Invalid contacts.json schema (expected contacts list)\n')
            _backup_corrupt_contacts(path)
            return []
    elif isinstance(raw, list):
        items = raw
    else:
        sys.stderr.write('[contacts] Invalid contacts.json root type\n')
        _backup_corrupt_contacts(path)
        return []

    valid = []
    for item in items:
        if isinstance(item, dict) and isinstance(item.get('id'), str) and item.get('id').strip():
            item['notes'] = _normalize_notes_list(item.get('notes'))
            valid.append(item)
    return valid


def _save_contacts_unlocked(contacts: list) -> None:
    path = _contacts_path()
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp_path = None
    try:
        fd, tmp_path = tempfile.mkstemp(prefix='.contacts.', suffix='.tmp', dir=parent or '.')
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump({'version': 1, 'contacts': contacts}, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        raise


def _parse_int_field(payload: dict, key: str, min_val: int, max_val: int, default=None):
    val = payload.get(key, default)
    if val is None or val == '':
        if default is not None:
            val = default
        else:
            raise ValueError(f'缺少必填字段 {key}')
    if isinstance(val, bool) or isinstance(val, (dict, list)):
        raise ValueError(f'字段 {key} 必须为整数')
    try:
        iv = int(val)
    except (TypeError, ValueError):
        raise ValueError(f'字段 {key} 必须为整数')
    if iv < min_val or iv > max_val:
        raise ValueError(f'字段 {key} 超出允许范围（{min_val}–{max_val}）')
    return iv


def _parse_str_field(payload: dict, key: str, max_len: int, default: str = '') -> str:
    if key not in payload or payload.get(key) is None:
        return default
    val = payload.get(key)
    if not isinstance(val, str):
        raise ValueError(f'字段 {key} 必须为字符串')
    cleaned = val.strip()
    if len(cleaned) > max_len:
        raise ValueError(f'字段 {key} 长度不能超过 {max_len} 字')
    return cleaned


def _normalize_gender(raw) -> str:
    if not isinstance(raw, str):
        raise ValueError('字段 gender 必须为 male/female 或 男/女')
    g = raw.strip().lower()
    if g in ('male', '男', 'm'):
        return 'male'
    if g in ('female', '女', 'f'):
        return 'female'
    raise ValueError('字段 gender 仅支持 male/female 或 男/女')


def _normalize_mode(raw) -> str:
    if not isinstance(raw, str):
        raise ValueError('字段 mode 必须为 solar/lunar/sizhu')
    m = raw.strip().lower()
    if m in ('solar', 'lunar', 'sizhu'):
        return m
    if m == 'reverse':
        return 'sizhu'
    raise ValueError('字段 mode 仅支持 solar/lunar/sizhu')


def _contact_dedup_key(c: dict) -> tuple:
    name_key = str(c.get('name', '')).strip().lower()
    gender_key = str(c.get('gender', 'male'))
    mode_key = str(c.get('mode', 'solar'))
    year_key = int(c.get('year', 0))
    month_key = int(c.get('month', 0))
    day_key = int(c.get('day', 0))
    leap_key = bool(c.get('is_leap', False)) if mode_key == 'lunar' else False
    hour_known_key = bool(c.get('hour_known', True)) if c.get('hour_known') is not None else True
    hour_key = int(c.get('hour', 0)) if hour_known_key else -1
    minute_key = int(c.get('minute', 0)) if hour_known_key else -1
    sizhu_key = re.sub(r'\s+', '', str(c.get('sizhu_text', '') or '')) if mode_key == 'sizhu' else ''
    return (name_key, gender_key, mode_key, year_key, month_key, day_key, leap_key, hour_known_key, hour_key, minute_key, sizhu_key)


def _sort_contacts(contacts: list) -> list:
    return sorted(
        contacts,
        key=lambda c: (str(c.get('updated_at', '')), str(c.get('created_at', ''))),
        reverse=True,
    )


def _normalize_chat_url(base_url: str) -> str:
    url = (base_url or DEFAULT_BASE_URL).strip().rstrip('/')
    if url.endswith('/chat/completions'):
        return url
    return f'{url}/chat/completions'


def _extract_latest_user_question(user_messages) -> str:
    if not user_messages:
        return ''
    if isinstance(user_messages, str):
        return user_messages.strip()
    if isinstance(user_messages, (list, tuple)):
        for msg in reversed(user_messages):
            if isinstance(msg, str) and msg.strip():
                return msg.strip()
            if isinstance(msg, dict):
                role = msg.get('role')
                if role is not None and role != 'user':
                    continue
                content = str(msg.get('content', '') or '').strip()
                if content:
                    return content
    return ''


def _detect_hour_known(bazi_signals=None, ziwei_signals=None, user_messages=None) -> bool:
    """
    判断命主是否提供确切出生时辰（默认 True）：
    1. 结构化显式标记 bazi_signals['hour_known'] is False 或 ziwei_signals['hour_known'] is False -> False；
    2. 仅检查最新一条 user 消息（与 route_question_tracks 口径一致），避免历史轮次缺时辰永久锁死；
    3. 过滤假设性/能力咨询问句（如「如果不知道时辰」「假如不知道时辰」「要是未知时辰」「不知道时辰能算吗」）。
    """
    if isinstance(bazi_signals, dict) and bazi_signals.get('hour_known') is False:
        return False
    if isinstance(ziwei_signals, dict) and ziwei_signals.get('hour_known') is False:
        return False
    latest_text = _extract_latest_user_question(user_messages)
    if latest_text:
        non_hypothetical = HOUR_UNKNOWN_HYPOTHETICAL_PATTERN.sub('', latest_text)
        if HOUR_UNKNOWN_PATTERN.search(non_hypothetical):
            return False
    return True


def _to_optional_float(val):
    if val is None or isinstance(val, bool):
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    if num != num:  # NaN
        return None
    return num


def _to_optional_binary_flag(val):
    if val is None:
        return None
    return 1 if bool(val) else 0


def compute_fusion_scores(
    bazi_signals=None,
    ziwei_signals=None,
    bazi_text: str = '',
    ziwei_context: str = '',
    user_messages=None,
) -> dict:
    """
    纯函数：计算双盘综合婚险分 S 与双盘事业路线分 C。
    - 优先读取结构化入参 bazi_signals / ziwei_signals（source='structured'），彻底解耦文本正则。
    - 仅在 bazi_signals 与 ziwei_signals 均为 None 时，回退旧客户端文本解析（source='legacy_text_fallback'）。
    - 严格区分 None（无数据跳过合算）与 0 / 0.0（实算 0 分不可跳过）。
    - 缺时辰（hour_known=False）时强制停用时柱食伤财减分，并产出缺时辰强拦截提示。
    """
    hour_known = _detect_hour_known(bazi_signals, ziwei_signals, user_messages)
    hour_unknown_warning = '' if hour_known else HOUR_UNKNOWN_WARNING

    use_structured = (bazi_signals is not None) or (ziwei_signals is not None)
    source = 'structured' if use_structured else 'legacy_text_fallback'

    bazi_text_str = str(bazi_text or '')
    ziwei_context_str = str(ziwei_context or '')

    zw_score = None
    has_female_fuyin = False
    fuyin_unentered = False
    has_female_sw_sg_nocai = False
    has_fq_zuoyou = False
    has_zhengwei_untriggered = False
    combined_s = None
    marriage_fusion_line = ''
    compact_marriage_fusion_line = ''

    day_zhi_gy_add = None
    zw_gl_bc_add = None
    hour_ssc_sub = None
    career_c = None
    career_fusion_line = ''
    compact_career_fusion_line = ''

    marriage_resonance_years = []

    if use_structured:
        bs = bazi_signals if isinstance(bazi_signals, dict) else {}
        zs = ziwei_signals if isinstance(ziwei_signals, dict) else {}
        raw_res_years = zs.get('marriage_resonance_years')
        if isinstance(raw_res_years, list):
            marriage_resonance_years = list(raw_res_years)

        # S 婚险合算（严格检查 zw_score is not None；0.0 表示实算 0 分不能跳过）
        zw_score = _to_optional_float(zs.get('zw_score'))
        has_female_fuyin = (bs.get('gender') == '女') and bool(bs.get('dy24_40_fuyin'))
        fuyin_unentered = has_female_fuyin and bool(bs.get('dy24_40_fuyin_unentered'))
        has_female_sw_sg_nocai = bool(bs.get('female_sw_sg_nocai'))
        has_fq_zuoyou = bool(zs.get('has_fq_zuoyou'))
        has_zhengwei_untriggered = bool(zs.get('has_zhengwei_untriggered'))
        if zw_score is not None:
            combined_s = round(zw_score + (1.0 if has_female_fuyin else 0.0), 1)

        # C 事业合算（严格检查对应字段非 None，尤其是 zw_gl_bc_add is not None）
        raw_day_zhi_gy = _to_optional_binary_flag(bs.get('day_zhi_guanyin'))
        raw_zw_gl_bc = _to_optional_binary_flag(zs.get('zw_gl_bc_add'))
        raw_hour_ssc = _to_optional_binary_flag(bs.get('hour_shishang_cai'))
        if (
            raw_day_zhi_gy is not None
            and raw_zw_gl_bc is not None
            and (not hour_known or raw_hour_ssc is not None)
        ):
            day_zhi_gy_add = raw_day_zhi_gy
            zw_gl_bc_add = raw_zw_gl_bc
            hour_ssc_sub = 0 if not hour_known else raw_hour_ssc
            career_c = day_zhi_gy_add + zw_gl_bc_add - hour_ssc_sub
    else:
        score_match = re.search(r'V(?:4|5(?:\.\d+)?)分\s*=\s*([+-]?\d+(?:\.\d+)?)', ziwei_context_str)
        has_female_fuyin = '女24-40岁大运伏吟日支' in bazi_text_str
        fuyin_unentered = has_female_fuyin and ('尚未入运' in bazi_text_str)
        has_female_sw_sg_nocai = '女命身旺伤官透干' in bazi_text_str
        has_fq_zuoyou = '夫妻坐左辅/右弼' in ziwei_context_str
        has_zhengwei_untriggered = '严禁默认必婚' in ziwei_context_str
        if score_match:
            zw_score = float(score_match.group(1))
            combined_s = round(zw_score + (1.0 if has_female_fuyin else 0.0), 1)

        has_bazi_career_sig = (
            f'事业路线 {ENGINE_VERSION} 真金信号' in bazi_text_str
            or '事业路线 V5.1 真金信号' in bazi_text_str
            or '事业路线 V5 真金信号' in bazi_text_str
            or '事业路线 V4 真金信号' in bazi_text_str
            or '时柱食伤财' in bazi_text_str
            or '日支坐官杀或印' in bazi_text_str
        )
        has_ziwei_career_sig = (
            '事业真金:' in ziwei_context_str
            or '天盘官禄坐生年B/C' in ziwei_context_str
            or f'{ENGINE_VERSION} 真金总评' in ziwei_context_str
            or 'V5.1 真金总评' in ziwei_context_str
            or 'V5 真金总评' in ziwei_context_str
            or 'V4 真金总评' in ziwei_context_str
        )
        if has_bazi_career_sig and has_ziwei_career_sig:
            day_zhi_gy_add = 1 if re.search(r'日支坐官杀或印\(\s*\+1\b', bazi_text_str) else 0
            zw_gl_bc_add = 1 if re.search(r'天盘官禄(?:宫)?坐生年B/C\(\s*\+1\b', ziwei_context_str) else 0
            hour_ssc_sub = 0 if not hour_known else (
                1 if re.search(r'时柱食伤财(?:\[门户自主\])?\(\s*-1\b', bazi_text_str) else 0
            )
            career_c = day_zhi_gy_add + zw_gl_bc_add - hour_ssc_sub

    if combined_s is not None:
        zuoyou_note = (
            '；紫微明细见「夫妻坐左辅/右弼(二婚伴侣/形态特殊)」，不可按常规一婚套路一笔带过，须提示伴侣关系或感情形态偏特殊'
            if has_fq_zuoyou else ''
        )
        zhengwei_note = (
            '；⚠️紫微夫妻得正位但15-45岁适婚大限未引动向/离心X，严禁默认必婚'
            if has_zhengwei_untriggered else ''
        )
        sw_sg_nocai_note = (
            f'；⚠️触发{ENGINE_VERSION}女命婚灾硬警报（女命身旺+伤官透干+无财），须重点提示婚姻不顺高危（独立复现：本气无财85.7%/全藏无财7/7）'
            if has_female_sw_sg_nocai else ''
        )
        if has_female_fuyin:
            unentered_note = (
                '；[尚未入运：未来该步大运高危，不可据此断当下已离]'
                if fuyin_unentered else ''
            )
            if zw_score == 0:
                detail = f'已并入八字女命24-40大运伏吟日支+12.6%真金，勿仅凭紫微{ENGINE_VERSION}分=0误判为纯稳盘{unentered_note}{sw_sg_nocai_note}{zuoyou_note}{zhengwei_note}'
            elif zw_score < 0:
                detail = f'已并入八字女命24-40大运伏吟日支+12.6%真金，与紫微护婚项对冲后综合S={combined_s:.1f}，勿仅凭单盘误判{unentered_note}{sw_sg_nocai_note}{zuoyou_note}{zhengwei_note}'
            else:
                detail = f'已并入八字女命24-40大运伏吟日支+12.6%真金，双盘风险叠加，请按综合分S={combined_s:.1f}套用{ENGINE_VERSION}分级断语{unentered_note}{sw_sg_nocai_note}{zuoyou_note}{zhengwei_note}'
            marriage_fusion_line = (
                f'【双盘综合婚险合算】S = 紫微{ENGINE_VERSION}分({zw_score:g}) + 女命24-40伏吟日支(+1) '
                f'→ S={combined_s:.1f}（{detail}；注:女命先天本夫两冲与男命月令劫财+日坐比劫属二级弱参考，不计入硬分S）'
            )
        else:
            marriage_fusion_line = (
                f'【双盘综合婚险合算】S = 紫微{ENGINE_VERSION}分({zw_score:g}) + 女命24-40伏吟日支(+0) '
                f'→ S={combined_s:.1f}（无女命24-40伏吟日支加分，直接按S={combined_s:.1f}套用{ENGINE_VERSION}分级断语{sw_sg_nocai_note}{zuoyou_note}{zhengwei_note}；注:女命先天本夫两冲与男命月令劫财+日坐比劫属二级弱参考，不计入硬分S）'
            )

        c_zuoyou_note = (
            '；紫微见「夫妻坐左辅/右弼(二婚伴侣/形态特殊)」，须提示伴侣关系或感情形态偏特殊'
            if has_fq_zuoyou else ''
        )
        c_zhengwei_note = (
            '；⚠️紫微夫妻得正位但15-45岁适婚大限未引动向/离心X，不可默认必婚'
            if has_zhengwei_untriggered else ''
        )
        c_sw_sg_note = (
            '；⚠️触发女命婚灾硬警报（女命身旺+伤官透干+无财），须重点提示婚姻不顺高危（仅限女命）'
            if has_female_sw_sg_nocai else ''
        )
        if has_female_fuyin:
            c_unentered_note = (
                '；[尚未入运：未来该步大运高危，不据此断当下已离]'
                if fuyin_unentered else ''
            )
            if zw_score == 0:
                c_detail = f'已并入八字女命24-40大运伏吟日支，勿仅凭紫微分=0误判为纯稳盘{c_unentered_note}{c_sw_sg_note}{c_zuoyou_note}{c_zhengwei_note}'
            elif zw_score < 0:
                c_detail = f'已并入八字女命24-40大运伏吟日支，与紫微护婚项对冲后综合S={combined_s:.1f}，勿仅凭单盘误判{c_unentered_note}{c_sw_sg_note}{c_zuoyou_note}{c_zhengwei_note}'
            else:
                c_detail = f'已并入八字女命24-40大运伏吟日支，双盘风险叠加，按综合分S={combined_s:.1f}分级断盘{c_unentered_note}{c_sw_sg_note}{c_zuoyou_note}{c_zhengwei_note}'
            compact_marriage_fusion_line = (
                f'【双盘婚险合算】S = 紫微分({zw_score:g}) + 女命24-40伏吟日支(+1) '
                f'→ S={combined_s:.1f}（{c_detail}；注:女命先天本夫两冲与男命月令劫财+日坐比劫仅作弱参考，不计硬分S）'
            )
        else:
            compact_marriage_fusion_line = (
                f'【双盘婚险合算】S = 紫微分({zw_score:g}) + 女命24-40伏吟日支(+0) '
                f'→ S={combined_s:.1f}（无女命24-40伏吟日支加分，直接按S={combined_s:.1f}分级断盘{c_sw_sg_note}{c_zuoyou_note}{c_zhengwei_note}；注:女命先天本夫两冲与男命月令劫财+日坐比劫仅作弱参考，不计硬分S）'
            )

    if career_c is not None:
        c_str = f'+{career_c}' if career_c > 0 else str(career_c)
        if career_c <= -1:
            career_desc = '倾向市场业务或自由经营（高把握；仅凭此项无法细分具体职业，且不得覆盖强一级用神或强官印；568例实证发现集84.6%、留出集100.0%）'
            compact_career_desc = '倾向市场业务或自由经营（高把握；仅凭此项无法细分具体职业，且不得覆盖强一级用神或强官印）'
        elif career_c >= 2:
            career_desc = (
                '体系管理或带团队掌权倾向（机构管理与自办企业老板均常见，不得直接硬断为纯打工稳岗；'
                '须结合八字十神格局与紫微官禄/财帛/迁移飞化象法给出稳岗受雇 vs 市场自主明确倾向并标明中/低把握度；'
                '568例实证稳岗仅20.8%/留出40.0%）'
            )
            compact_career_desc = (
                '体系管理或带团队掌权倾向（机构管理与自办企业老板均常见，不得直接硬断为纯打工稳岗；'
                '须结合八字十神格局与紫微官禄/财帛/迁移飞化象法给出稳岗受雇 vs 市场自主明确倾向并标明中/低把握度）'
            )
        else:
            career_desc = (
                '常规区（不得弃权交白卷；须结合八字十神格局与紫微官禄/财帛/迁移飞化象法给出稳岗受雇 vs 市场自主明确倾向，并标明中/低把握度）'
            )
            compact_career_desc = (
                '常规区（不得弃权交白卷；须结合八字十神格局与紫微官禄/财帛/迁移飞化象法给出稳岗受雇 vs 市场自主明确倾向，并标明中/低把握度）'
            )
        if hour_known:
            hour_term = f'- 时柱食伤财({hour_ssc_sub})'
            hour_note = ''
        else:
            hour_term = '- 时柱食伤财(0, 缺时辰已停用)'
            hour_note = f'；{hour_unknown_warning}'
        career_fusion_line = (
            f'【双盘事业路线 3 信号合算】C = 日支官杀/印(+{day_zhi_gy_add}) '
            f'+ 紫微官禄生年B/C(+{zw_gl_bc_add}) {hour_term} '
            f'→ C={c_str}（{career_desc}{hour_note}）'
        )
        compact_career_fusion_line = (
            f'【双盘事业路线合算】C = 日支官杀/印(+{day_zhi_gy_add}) '
            f'+ 紫微官禄生年B/C(+{zw_gl_bc_add}) {hour_term} '
            f'→ C={c_str}（{compact_career_desc}{hour_note}）'
        )

    return {
        'engine_version': ENGINE_VERSION,
        'source': source,
        'hour_known': hour_known,
        'hour_unknown_warning': hour_unknown_warning,
        'has_marriage_score': combined_s is not None,
        'zw_score': zw_score,
        'has_female_fuyin': has_female_fuyin,
        'fuyin_unentered': fuyin_unentered,
        'has_female_sw_sg_nocai': has_female_sw_sg_nocai,
        'has_fq_zuoyou': has_fq_zuoyou,
        'has_zhengwei_untriggered': has_zhengwei_untriggered,
        'S': combined_s,
        'marriage_fusion_line': marriage_fusion_line,
        'compact_marriage_fusion_line': compact_marriage_fusion_line,
        'has_career_score': career_c is not None,
        'day_zhi_gy_add': day_zhi_gy_add,
        'zw_gl_bc_add': zw_gl_bc_add,
        'hour_ssc_sub': hour_ssc_sub,
        'C': career_c,
        'career_fusion_line': career_fusion_line,
        'compact_career_fusion_line': compact_career_fusion_line,
        'marriage_resonance_years': marriage_resonance_years,
    }


def route_question_tracks(user_messages, available_tracks=None) -> dict:
    """
    纯函数：按最新用户提问路由需要加载的执行清单轨道。
    返回 {'tracks': list|None, 'matched_topics': list[str], 'is_full_fallback': bool}。
    """
    question = _extract_latest_user_question(user_messages)
    if not question:
        return {'tracks': None, 'matched_topics': [], 'is_full_fallback': True}

    if any(kw in question for kw in FULL_CHART_KEYWORDS):
        return {'tracks': None, 'matched_topics': ['full_chart'], 'is_full_fallback': True}

    matched_topics = []
    matched_track_set = set()
    for topic_name, track_keys, keywords in TOPIC_ROUTING_RULES:
        if any(kw in question for kw in keywords):
            matched_topics.append(topic_name)
            matched_track_set.update(track_keys)

    if not matched_track_set:
        return {'tracks': None, 'matched_topics': [], 'is_full_fallback': True}

    if available_tracks is not None:
        avail_order = [t for t in available_tracks if t not in ('global', 'blacklist')]
        avail_set = set(avail_order)
        ordered = [t for t in avail_order if t in matched_track_set]
        for t in CANONICAL_ROUTE_TRACKS:
            if t in matched_track_set and t in avail_set and t not in ordered:
                ordered.append(t)
    else:
        ordered = [t for t in CANONICAL_ROUTE_TRACKS if t in matched_track_set]

    if not ordered:
        return {'tracks': None, 'matched_topics': [], 'is_full_fallback': True}

    return {
        'tracks': ordered,
        'matched_topics': matched_topics,
        'is_full_fallback': False,
    }


def _is_custom_rules(rules_text: str) -> bool:
    """判断传入的 rules_text 是否为用户自定义规则（非空且不等于默认 ziwei_rules.md）。"""
    rt = str(rules_text or '').strip()
    if not rt:
        return False
    default_rules = _read_rules().strip()
    return rt != default_rules


def _resolve_custom_rules_plan(rules_text: str = '', custom_rules: str = '') -> dict:
    """
    区分两种自定义规则语义：
    - mode='overlay'：显式传入 custom_rules -> 保留标准路由执行清单，并全量叠加最高优先级 custom_rules；
    - mode='replace'：未传 custom_rules，但 rules_text 非空且不同于默认 ziwei_rules.md -> UI 规则编辑器全文替换；
    - mode='none'：无自定义规则。
    """
    cr = str(custom_rules or '').strip()
    rt = str(rules_text or '').strip()
    rt_is_custom = _is_custom_rules(rt)
    if cr:
        combined = f'{cr}\n\n{rt}' if (rt_is_custom and rt != cr) else cr
        return {'mode': 'overlay', 'text': combined, 'has_custom': True}
    if rt_is_custom:
        return {'mode': 'replace', 'text': rt, 'has_custom': True}
    return {'mode': 'none', 'text': '', 'has_custom': False}


def _normalize_prompt_mode(prompt_mode=None) -> str:
    if prompt_mode is None:
        return DEFAULT_PROMPT_MODE
    mode = str(prompt_mode).strip().lower()
    if not mode:
        return DEFAULT_PROMPT_MODE
    return mode if mode in VALID_PROMPT_MODES else DEFAULT_PROMPT_MODE


def _normalize_response_style(response_style=None) -> str:
    if response_style is None:
        return DEFAULT_RESPONSE_STYLE
    style = str(response_style).strip().lower()
    if not style:
        return DEFAULT_RESPONSE_STYLE
    return style if style in VALID_RESPONSE_STYLES else DEFAULT_RESPONSE_STYLE


def _neutralize_compact_slogans(text: str) -> str:
    """仅在 compact 模式下中和命盘摘要中的口号禁用词，不截断、不改写任何事实或护栏。"""
    if not text:
        return ''
    return (
        text
        .replace('真金信号', '硬信号')
        .replace('真金总评', '硬信号总评')
        .replace('真金', '硬信号')
        .replace('严禁', '不得')
        .replace('铁律', '规则')
    )


def inspect_prompt_metrics(
    system_prompt: str,
    checklist_text: str = '',
    has_custom_rules: bool = False,
    custom_rules_text: str = '',
    custom_rules_mode: str = 'none',
) -> dict:
    """观测 Prompt 字符规模、执行清单长度、超 8k 提示与禁用词命中情况。"""
    prompt_str = str(system_prompt or '')
    check_str = str(checklist_text or '')
    banned_hits = {w: prompt_str.count(w) for w in BANNED_WORDS if prompt_str.count(w)}
    total_chars = len(prompt_str)
    return {
        'total_chars': total_chars,
        'chars': total_chars,
        'checklist_chars': len(check_str),
        'over_8k_warning': total_chars > COMPACT_OVER_8K_THRESHOLD,
        'has_custom_rules': bool(has_custom_rules),
        'custom_rules_mode': custom_rules_mode,
        'custom_rules_chars': len(str(custom_rules_text or '')),
        'banned_word_hits': banned_hits,
        'banned_word_total': sum(banned_hits.values()),
    }


def _extract_query_years_from_messages(user_messages):
    """从最新一条用户提问中提取显式提及的四位年份（如 2026），无则返回 None。"""
    latest_text = _extract_latest_user_question(user_messages)
    if not latest_text:
        return None
    years = []
    for y_str in QUERY_YEAR_PATTERN.findall(latest_text):
        yi = int(y_str)
        if yi not in years:
            years.append(yi)
    return years or None


def _build_prompt_bundle(
    scope: str,
    bazi_text: str,
    ziwei_context: str,
    rules_text: str,
    bazi_signals=None,
    ziwei_signals=None,
    user_messages=None,
    prompt_mode=None,
    custom_rules: str = '',
    bazi_chart=None,
    query_years=None,
    calibrator_params=None,
    life_anchors=None,
    response_style=None,
) -> dict:
    mode = _normalize_prompt_mode(prompt_mode)
    style = _normalize_response_style(response_style)
    normalized_anchors = normalize_life_anchors(life_anchors)
    anchors_block = format_life_anchors_block(normalized_anchors)
    scope_desc = {
        'both': '紫微天地人三盘（钦天四化预计算）+ 精密八字四柱（结构与锁年应期链）双引擎合参解盘',
        'ziwei': '紫微天地人三盘（钦天四化预计算）专项解盘',
        'bazi': '精密八字四柱专项解盘',
    }.get(scope, '紫微与八字双引擎合参解盘')

    has_bazi_text = bool((bazi_text or '').strip())
    has_ziwei_text = bool((ziwei_context or '').strip())
    has_bazi_data = has_bazi_text or isinstance(bazi_signals, dict) or isinstance(bazi_chart, dict)
    has_ziwei_data = has_ziwei_text or isinstance(ziwei_signals, dict)

    fusion = None
    if scope == 'both' and has_bazi_data and has_ziwei_data:
        fusion = compute_fusion_scores(
            bazi_signals=bazi_signals,
            ziwei_signals=ziwei_signals,
            bazi_text=bazi_text,
            ziwei_context=ziwei_context,
            user_messages=user_messages,
        )

    calibrated_signals = None
    if scope in ('both', 'bazi'):
        resolved_chart = resolve_bazi_chart(
            bazi_chart=bazi_chart,
            bazi_text=bazi_text,
            bazi_signals=bazi_signals,
        )
        if resolved_chart is not None:
            zw_summary = None
            if scope == 'both' and has_ziwei_data:
                zw_summary = dict(ziwei_signals) if isinstance(ziwei_signals, dict) else {}
                if has_ziwei_text:
                    zw_summary['digest'] = ziwei_context
            eff_query_years = (
                query_years
                if query_years is not None
                else _extract_query_years_from_messages(user_messages)
            )
            calibrated_signals = evaluate_calibrated_signals(
                resolved_chart,
                ziwei_summary=zw_summary,
                query_years=eff_query_years,
                calibrator_params=calibrator_params,
            )

    custom_plan = _resolve_custom_rules_plan(rules_text, custom_rules)
    custom_mode = custom_plan['mode']
    effective_custom_rules = custom_plan['text']
    has_custom = custom_plan['has_custom']

    if mode == 'compact':
        registry = load_registry()
        available_tracks = [
            t['key'] for t in registry.get('tracks', [])
            if t.get('key') not in ('global', 'blacklist')
        ]
        route = route_question_tracks(user_messages, available_tracks=available_tracks)

        sections = [
            f'你是一位精通钦天四化紫微斗数与精密八字合参的命理分析专家，当前任务模式：**{scope_desc}（{ENGINE_VERSION} 精简执行模式）**。',
            '请遵守以下事实与输出纪律：',
            '1. 下方八字四柱、大运流年、紫微天地人三盘与双盘合算分数均已由程序确定性算好，直接采用，不得重新排盘或篡改事实。',
            '2. 回答统一分两层：（1）**硬底盘结论**：只讲已核实的硬信号、信号冲突与把握度，仅缺时辰/缺盘等数据不足时不硬断，完整命盘常规灰区须结合全盘格局象法给出明确倾向并标明中/低把握度；对不确定的走势与未来流年，须明确给出「主概率走向 + 同源风险分支」；（2）**全盘象法与灵动推演**：可给全盘取象或直觉参考，但必须标明「象法直觉，不计硬分」。',
            '3. 若存在用户自定义规则，用户自定义规则具有最高优先级且全量生效。',
            '\n' + AGE_CALIBER_HARD_CONSTRAINT_BLOCK,
            '\n' + EVIDENCE_TIER_HARD_CONSTRAINT_BLOCK,
            '\n' + EXPERIENCE_FIRST_BLOCK,
        ]

        if custom_mode == 'replace':
            # UI 规则编辑器全文替换模式：不再叠加标准执行清单，整段原样最高优透传
            checklist_text = ''
            sections.append(f'\n{CUSTOM_RULES_REPLACE_HEADER}\n' + effective_custom_rules)
        else:
            # 标准模式（none）或增量叠加模式（overlay）：保留按问路由后的标准执行清单
            checklist_text = render_checklist(registry, tracks=route['tracks'])
            sections.append('\n' + checklist_text.strip())
            sections.append('\n' + _neutralize_compact_slogans(REALWORLD_CALIBRATION_GUARDRAILS_FULL))
            if custom_mode == 'overlay':
                sections.append(f'\n{CUSTOM_RULES_OVERLAY_HEADER}\n' + effective_custom_rules)

        if anchors_block:
            sections.append('\n' + _neutralize_compact_slogans(anchors_block))

        if fusion is not None:
            if fusion['compact_marriage_fusion_line']:
                sections.append('\n' + fusion['compact_marriage_fusion_line'])
            if fusion['compact_career_fusion_line']:
                sections.append('\n' + fusion['compact_career_fusion_line'])
            elif not fusion['hour_known'] and fusion['hour_unknown_warning']:
                sections.append('\n' + fusion['hour_unknown_warning'])
        elif not _detect_hour_known(bazi_signals, ziwei_signals, user_messages):
            sections.append('\n' + HOUR_UNKNOWN_WARNING)

        if scope in ('both', 'bazi') and (has_bazi_text or calibrated_signals is not None):
            bazi_parts = []
            if has_bazi_text:
                bazi_parts.append(_neutralize_compact_slogans(bazi_text.strip()))
            if calibrated_signals is not None and calibrated_signals.get('prompt_block_compact'):
                bazi_parts.append(_neutralize_compact_slogans(calibrated_signals['prompt_block_compact']))
            sections.append(
                f'\n=== 【精准八字命盘与 {ENGINE_VERSION} 确定性预计算（6tail/lunar-python）】 ===\n'
                + '\n\n'.join(bazi_parts)
            )

        if scope in ('both', 'ziwei') and has_ziwei_text:
            sections.append(
                f'\n=== 【精准紫微天地人三盘 · 钦天四化 {ENGINE_VERSION} 确定性预计算（SylarLong/iztro）】 ===\n'
                + _neutralize_compact_slogans(ziwei_context.strip())
            )

        sections.append('\n' + PRE_REASONING_SELF_CHECK_BLOCK)

        if style == 'plain':
            sections.append('\n' + PLAIN_RESPONSE_STYLE_BLOCK)

        system_prompt = '\n'.join(sections)
        metrics = inspect_prompt_metrics(
            system_prompt,
            checklist_text=checklist_text,
            has_custom_rules=has_custom,
            custom_rules_text=effective_custom_rules,
            custom_rules_mode=custom_mode,
        )
        return {
            'prompt_mode': mode,
            'response_style': style,
            'route': route,
            'system_prompt': system_prompt,
            'metrics': metrics,
            'fusion': fusion,
            'calibrated_signals': calibrated_signals,
            'life_anchors_used': normalized_anchors,
        }

    # mode == 'full'（默认保护模式，保持 P0+P1 全量行为完全不变 + 叠加 V5.2 现实校准护栏）
    sections = [
        f'你是一位精通钦天四化紫微斗数与精密八字合参的命理分析专家，当前任务模式：**{scope_desc}（{ENGINE_VERSION} 分级实证引擎）**。',
        '请严格遵守以下事实与推理纪律：',
        f'1. 下方所有四柱、大运流年、八字旺衰根气（{ENGINE_VERSION} 已修复帮扶≥52%误判偏弱与得令误触从格）/财库/补缺/锁年触发链、{ENGINE_VERSION} 新增 4 条第一档硬真金（18-42岁流年干支/本气透男财女官及★双盘婚期共振、7字本气官印同现2×2现代干部判据、丧亲应期大运星墓+流年父财墓双尺与伦理护栏、女命身旺伤官透干无财婚灾硬警报）、双盘婚险与事业路线3信号合算，以及紫微天地人三盘十二宫星曜、三盘共振指标、{ENGINE_VERSION}用神立极四级优先级与夫妻正位15-45岁引动校验、生年四化、离心/向心自化、发射宫平衡落宫(仅作象义参考)、长连环忌终点、生子/添丁大限子女宫≥2象分级锁年、三盘星分男女互补+二四为肩体→用飞ABC排雷/飞D恋爱提示、全六线大限象序（本命无象自动读大限同类宫，严格按「生年→向心→离心」）、天/人盘流福总阀门发忌宫溯源、许铨仁飞宫锁年与北派向心/离心法象大运(体)纯先遇向心进财加固，**均已由程序 100% 确定性算好**，严禁自行重新排盘、重推四化或篡改任何既定事实。',
        f'2. 必须严格遵循下方《钦天四化紫微 × 精密八字双引擎合参秘仪》与 **{ENGINE_VERSION} 五轨分流最优 SOP**：\n'
        f'   - **轨 1 · 婚史稳定度 & 夫妻正位校验**：先核对 **{ENGINE_VERSION} 用神立极与夫妻宫得正位严格校验**（夫妻得正位但 15–45 岁大限命迁线未引动向/离心 X 时，严禁默认必婚）→ 紫微三盘（80%）→ 后八字补女命 24–40 伏吟日支（20%）及 **{ENGINE_VERSION} 女命婚灾硬警报「女命·身旺+伤官透干+无财」**（本气无财婚不顺 85.7%, p=0.0345；全藏彻底无财 7/7=100%, p=0.046；**严禁用于男命**）；**必须开齐天地人三盘**（天盘看非壬真CD/夫妻禄转忌入六外/福德离心；地盘看三盘真CD共振与流夫官离D防离；人盘核心看人盘福德飞D入夫官护婚 + 三盘真CD共振；女命先天本夫两冲与男命月令劫财+日坐比劫仅作二级弱参考，**严禁加进婚险硬分 S**）。若女命24–40伏吟大运标注`[尚未入运]`，绝不可据此断当下已离；若紫微明细见`夫妻坐左辅/右弼(二婚伴侣/形态特殊)`，须提示伴侣关系或感情形态偏特殊。\n'
        '   - **轨 2 · 财富最终档位**：先八字（60%：假从闸门[严禁放宽虚浮天干] + `真财多身弱 0/46` 硬封顶 + `食伤生财三条件` 防负债 + 印/官印压上限）→ 后紫微天盘（40%：长连环忌终六内 + 父母飞D入六内）；**只用天盘，不开地/人盘**；无现实起点（出身/学历）输入时只断相对档位与封顶/防负债，不盲猜绝对阶层。\n'
        f'   - **轨 3 · 流年大事（生子添丁/升职/进财/创业/离婚/破财/灾病/父母应期）**：**先守「体用铁律」**（本命为体大运为用、大运为体流年为用；流年必须服从大限；「体冲用」一般不甚凶、「用冲体」很凶，如流福[用]飞D伤本命[体]`2.37x`）→ **先查天盘+人盘流年福德总阀门（必附发忌宫溯源）**（`大福D入/冲流福`+`流福D入/冲本命`；先核对发忌宫本命宫职[如`本兄弟[母亲位]`]与流年禄忌落宫，人盘联动防漏判母亲/伴侣事件；无财官破象不乱判破产；严禁把流福自带生D/离D单独当凶灾）→ **父母应期参考 {ENGINE_VERSION} 八字双尺**（大运地支=父财墓/母印墓`2.14x, p=0.0030` + 丧父×流年财墓`1.55x`；**强伦理护栏**：仅作父母应期择时与分父/分母标尺，严禁单凭此条断定父母必然出事或恐吓命主，须结合紫微父母/兄弟宫及人盘流福发忌宫综合判断）→ **生子添丁查 {ENGINE_VERSION} 大限子女宫 ≥2 象铁律**（生年/收向心/离心合计 ≥2 象才发，单象`0.67x-0.84x`偏低、无象不发；流年触发=`流命踩大子 OR 流子踩大子[等价流命踩大命]`；最强`★生年+向心同组(AD/BC)` `2.68x-3.10x`）→ 紫微天盘全六线大限象序 → 许铨仁飞宫 4 铁律（`大官B/A入流官`、`本疾D入流疾`、`本夫D入流夫`）+ **北派向心/离心法象大运(体) 6 铁律**（`流命收向心→大运财田兄友`进财`1.54x`，其中大运内**纯先遇向心**纯度最高`1.83x, z=+3.56`，此前已遇同组离心则红利折损；单收向心D=`★得财但累 1.74x`/留出`2.24x`，**严禁误判破财**；辅看`流官向心→大友/大田`；`流命离心→大运六外他宫`外拓升职`1.60x`；`流财离D`成家花钱`1.44x`；`流命向心串联`成大事`1.33x`且健康透支`2.17x`；`流疾向D`离职受挫`2.01x`、`流夫离D`抑升职`0.35x`、`流夫离心`耗损灾病`2.03x`）∩ 八字流年双引擎交集锁年。\n'
        f'   - **轨 4 · 首婚年 & 婚恋锁年**：先八字 Bayes Top5 与 **{ENGINE_VERSION} 婚期跨系统真金（18-42岁流年干支/本气透男财女官 `1.33x, p<10⁻⁷`）**定主锚 → 叠 **{ENGINE_VERSION} 三盘星分男女（钦天标准表：男找生年女星A/B天盘最硬`1.79x`/留出`2.09x`；女找生年男星A/B天盘`1.23x`自动联动地盘`1.29x`/留出`1.60x`+人盘留出`1.92x`）** 并行共振高亮 **`★双盘婚期共振`（`1.52x, z=+3.13, p=0.0018`，并行加权不作一刀切硬过滤）** + `★3盘生D`（Top2–3微调提权） + **`二四为肩体→用飞ABC`排雷（`0.77x, p=0.006`/留出`0.68x`，减分标`[非婚桃花/抑领证]`）**，辅参`飞D`恋爱/同居提示（`1.45x`/留出`1.71x`）与 19–40 岁`流财离D`。**诚实定位**：三盘婚恋叠八字 Bayes 后 506 例 Top-1 从 `13.4% → 17.2%`（留出 61 例 Top-1 净 `+1`，Top-3 从 `27.9% → 34.4%`），**仅用于收窄前 3–5 个高概率候选年，不夸大为铁口锁定唯一一年**。\n'
        f'   - **轨 5 · 事业路线、干部提拔与父母静态**：事业双盘 `C = 日支官杀/印(+1) + 紫微官禄生年B/C(+1) - 时柱食伤财(1)`，**只用天盘，不开地/人盘**；`C≤-1` 高把握偏向市场业务或自主经营（仅凭此项无法细分具体职业，且不得覆盖强一级用神或强官印）；`C=0/+1/+2` 均不得弃权交白卷，放权综合八字十神格局与紫微官禄/财帛/迁移飞化象法给出「稳岗受雇 vs 市场自主」明确倾向并标明中/低把握度（其中 `C≥+2` 仅提示体系管理或带团队掌权倾向，机构管理与自办企业老板均常见，不得直接硬断为纯打工稳岗）；同步核对 **{ENGINE_VERSION} 现代干部提拔 2×2 硬判据**（7字本气 `官杀≥2 且 印≥2` 仅代表体制或组织内的管理带队与科级以上提拔潜力 `2.00x`，绝不等于命主必然是稳定受雇上班族；`官杀≥2 但 印<2` = 高官概率软折减 `0.45x`（非0%硬排，防盲断高官，须结合现实起点锚点与同源分支评估））；父母静态依然严禁原局断父母早逝或离异（`0/28`）。',
        f'3. 必须严守 **{ENGINE_VERSION} 四条防错与冲突裁决硬约束（2021 复盘铁律）** 与打假黑名单：\n'
        '   - ① **体用大限铁律**：流年必须服从大限，绝不跨大限误抓早/晚 12 年重现年份；\n'
        '   - ② **发忌宫分流**：大福冲/入流福必须先核对发忌宫宫职与流年四化禄忌落宫，无财官破象时严禁一刀切判破产/低谷；\n'
        '   - ③ **财运双盘双向核验**：紫微流命踩生禄但流财自化离A、且八字流年劫财克大运财星时，判阻滞耗财而非大赚；\n'
        '   - ④ **一级用神与题干指定流派优先级**：`C=-1` 倾向市场业务或自由经营；仅凭此项无法细分具体职业，且不得覆盖强一级用神或强官印；亦不得拿“适龄默认已婚”等通用先验机械覆盖明确空宫/破婚信号；\n'
        f'   - ⑤ **{ENGINE_VERSION} 打假黑名单禁止项**：严禁使用一路流星/二路分仪机械锁年、大运先向心后离心断分手、先遇离心反转成得、向心平衡用接受宫飞、大子ABC单独锁生子年，以及 **{ENGINE_VERSION} 新增黑名单**（四柱带宫天盘与 ±2 年找印禁用[男命地盘仅二级弱参考不计硬分，女命人盘仅作线索]、劫穿配偶必离婚、夫妻星入墓冲墓大运必成婚/必不利婚、单数财官个数/有无财库/三刑/年上七杀/单一十神入墓定贫富灾祸）；第二档弱参考（同干异向媒介、女命先天本夫两冲、大运先向心异性后离心同性法象大运六外、男命月令劫财+日坐比劫）仅作透明提示，绝不写入硬打分权重。',
        '4. 严守实证诚实原则：会就是会、不会就是不会；第一档真金双引擎交集明确处敢下具体断语，弱参考、两盘矛盾或未来不确定走势处必须明确给出「主概率走向 + 同源风险分支」并如实提示置信度，拒绝夸大与巴纳姆废话。',
        '\n' + AGE_CALIBER_HARD_CONSTRAINT_BLOCK,
        '\n' + EVIDENCE_TIER_HARD_CONSTRAINT_BLOCK,
        '\n' + EXPERIENCE_FIRST_BLOCK,
        '\n' + REALWORLD_CALIBRATION_GUARDRAILS_FULL,
    ]

    if rules_text and rules_text.strip():
        sections.append(f'\n=== 《钦天四化紫微 × 精密八字双引擎合参秘仪（{ENGINE_VERSION}）》 ===\n' + rules_text.strip())

    explicit_custom = str(custom_rules or '').strip()
    if explicit_custom and explicit_custom != (rules_text or '').strip():
        sections.append(f'\n{CUSTOM_RULES_OVERLAY_HEADER}\n' + explicit_custom)

    if anchors_block:
        sections.append('\n' + anchors_block)

    if fusion is not None:
        if fusion['marriage_fusion_line']:
            sections.append('\n' + fusion['marriage_fusion_line'])
        if fusion['career_fusion_line']:
            sections.append('\n' + fusion['career_fusion_line'])
        elif not fusion['hour_known'] and fusion['hour_unknown_warning']:
            sections.append('\n' + fusion['hour_unknown_warning'])
    elif not _detect_hour_known(bazi_signals, ziwei_signals, user_messages):
        sections.append('\n' + HOUR_UNKNOWN_WARNING)

    if scope in ('both', 'bazi') and (has_bazi_text or calibrated_signals is not None):
        bazi_parts = []
        if has_bazi_text:
            bazi_parts.append(bazi_text.strip())
        if calibrated_signals is not None and calibrated_signals.get('prompt_block_compact'):
            bazi_parts.append(calibrated_signals['prompt_block_compact'])
        sections.append(
            f'\n=== 【精准八字命盘与 {ENGINE_VERSION} 确定性预计算（6tail/lunar-python）】 ===\n'
            + '\n\n'.join(bazi_parts)
        )

    if scope in ('both', 'ziwei') and has_ziwei_text:
        sections.append(f'\n=== 【精准紫微天地人三盘 · 钦天四化 {ENGINE_VERSION} 确定性预计算（SylarLong/iztro）】 ===\n' + ziwei_context.strip())

    sections.append('\n' + PRE_REASONING_SELF_CHECK_BLOCK)

    if style == 'plain':
        sections.append('\n' + PLAIN_RESPONSE_STYLE_BLOCK)

    system_prompt = '\n'.join(sections)
    metrics = inspect_prompt_metrics(
        system_prompt,
        checklist_text='',
        has_custom_rules=has_custom,
        custom_rules_text=effective_custom_rules,
        custom_rules_mode=custom_mode,
    )
    return {
        'prompt_mode': mode,
        'response_style': style,
        'route': {'tracks': None, 'matched_topics': [], 'is_full_fallback': True},
        'system_prompt': system_prompt,
        'metrics': metrics,
        'fusion': fusion,
        'calibrated_signals': calibrated_signals,
        'life_anchors_used': normalized_anchors,
    }


def _build_system_prompt(
    scope: str,
    bazi_text: str,
    ziwei_context: str,
    rules_text: str,
    bazi_signals=None,
    ziwei_signals=None,
    user_messages=None,
    prompt_mode=None,
    custom_rules: str = '',
    bazi_chart=None,
    query_years=None,
    calibrator_params=None,
    life_anchors=None,
    response_style=None,
) -> str:
    return _build_prompt_bundle(
        scope=scope,
        bazi_text=bazi_text,
        ziwei_context=ziwei_context,
        rules_text=rules_text,
        bazi_signals=bazi_signals,
        ziwei_signals=ziwei_signals,
        user_messages=user_messages,
        prompt_mode=prompt_mode,
        custom_rules=custom_rules,
        bazi_chart=bazi_chart,
        query_years=query_years,
        calibrator_params=calibrator_params,
        life_anchors=life_anchors,
        response_style=response_style,
    )['system_prompt']


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/leap-month', methods=['GET'])
def api_leap_month():
    try:
        year = int(request.args.get('year', 0))
        if year < 1900 or year > 2100:
            return jsonify({'leap_month': 0})
        return jsonify({'year': year, 'leap_month': get_leap_month(year)})
    except Exception as exc:
        return jsonify({'leap_month': 0, 'error': str(exc)}), 400


def _parse_paipan_int(payload: dict, key: str, label: str, *, required: bool = True, default: int = 0) -> int:
    """将 /api/paipan 的整数参数安全转为 int，缺失或格式非法时抛出中文 ValueError。"""
    if key not in payload or payload.get(key) is None or payload.get(key) == '':
        if required:
            raise ValueError(f'请填写有效的{label}')
        return default
    raw = payload.get(key)
    if isinstance(raw, bool):
        raise ValueError(f'{label}必须为整数，请检查后重试')
    if isinstance(raw, int):
        return raw
    if isinstance(raw, float):
        if raw.is_integer():
            return int(raw)
        raise ValueError(f'{label}必须为整数，请检查后重试')
    try:
        text = str(raw).strip()
        if not text:
            if required:
                raise ValueError(f'请填写有效的{label}')
            return default
        return int(text)
    except ValueError:
        raise ValueError(f'{label}格式无效，请输入整数后重试')


def _localize_paipan_error(exc: Exception) -> str:
    """兜底中文化 /api/paipan 的日期/数值异常，确保前端绝不收到英文 wrong day/month 等原始报错。"""
    msg = str(exc).strip()
    low = msg.lower()
    if any(k in low for k in ('wrong day', 'wrong month', 'wrong year', 'wrong solar', 'wrong lunar', 'only ', 'lunar day must')):
        return '出生日期无效，请检查年、月、日及闰月设置后重试'
    if any(k in low for k in ('wrong hour', 'wrong minute', 'wrong second')):
        return '出生时间无效，请检查小时（0–23）与分钟（0–59）后重试'
    if re.search(r'[\u4e00-\u9fff]', msg):
        return msg
    return '排盘参数或日期无效，请检查出生年月日时后重试'


@app.route('/api/paipan', methods=['POST'])
def api_paipan():
    try:
        payload = request.get_json(force=True, silent=False)
        if not isinstance(payload, dict):
            return jsonify({'error': '请求参数格式无效，请检查后重试'}), 400
    except Exception:
        return jsonify({'error': '请求参数 JSON 格式无效，请检查后重试'}), 400

    try:
        gender = payload.get('gender', '男')
        cal_type = payload.get('cal_type', 'solar')
        if cal_type not in ('solar', 'lunar'):
            return jsonify({'error': '历法类型无效，仅支持公历或农历'}), 400
        year = _parse_paipan_int(payload, 'year', '出生年份', required=True)
        month = _parse_paipan_int(payload, 'month', '出生月份', required=True)
        day = _parse_paipan_int(payload, 'day', '出生日期', required=True)
        hour_known = _parse_bool_flag(payload.get('hour_known', True), 'hour_known', default=True)
        if hour_known:
            hour = _parse_paipan_int(payload, 'hour', '出生小时', required=False, default=12)
            minute = _parse_paipan_int(payload, 'minute', '出生分钟', required=False, default=0)
        else:
            hour = 12
            minute = 0
        is_leap = bool(payload.get('is_leap_month', False))
        sect = _parse_paipan_int(payload, 'sect', '晚子时流派', required=False, default=2)
        yun_sect = _parse_paipan_int(payload, 'yun_sect', '起运流派', required=False, default=1)
        name = str(payload.get('name', '')).strip()

        if cal_type == 'lunar':
            chart = pa_pan(
                gender=gender,
                year=year,
                month=month,
                day=day,
                hour=hour,
                minute=minute,
                is_lunar=True,
                lunar_month=month,
                lunar_day=day,
                is_leap_month=is_leap,
                sect=sect,
                yun_sect=yun_sect,
                name=name,
                include_liuyue=False,
                hour_known=hour_known,
            )
        else:
            chart = pa_pan(
                gender=gender,
                year=year,
                month=month,
                day=day,
                hour=hour,
                minute=minute,
                is_lunar=False,
                sect=sect,
                yun_sect=yun_sect,
                name=name,
                include_liuyue=False,
                hour_known=hour_known,
            )

        plain_text = format_result(chart)
        ai_digest = format_bazi_ai_digest(chart)
        risk_timeline = build_risk_timeline(chart, gender=gender, hour_known=hour_known)
        annual_traditional_notes = build_traditional_annual_notes(chart, gender=gender, hour_known=hour_known)
        timeline_years = [item['year'] for item in risk_timeline]
        annual_dayun_bands = build_annual_dayun_bands(
            chart,
            gender=gender,
            timeline_years=timeline_years,
            hour_known=hour_known,
        )
        static_myth_busters = build_static_myth_busters(
            chart,
            gender=gender,
            hour_known=hour_known,
        )
        return jsonify({
            'data': chart,
            'text': plain_text,
            'result': plain_text,
            'ai_digest': ai_digest,
            'hour_known': hour_known,
            'risk_timeline': risk_timeline,
            'annual_traditional_notes': annual_traditional_notes,
            'annual_dayun_bands': annual_dayun_bands,
            'static_myth_busters': static_myth_busters,
        })
    except ValueError as exc:
        return jsonify({'error': _localize_paipan_error(exc)}), 400
    except Exception as exc:
        return jsonify({'error': _localize_paipan_error(exc)}), 400


@app.route('/api/reverse-sizhu', methods=['POST'])
def api_reverse_sizhu():
    """只读接口：根据四柱干支反推匹配的公历出生时刻（强制经由 pa_pan 往返校验）。"""
    try:
        payload = request.get_json(force=True, silent=False)
        if not isinstance(payload, dict):
            return jsonify({'ok': False, 'error': '请求体须为 JSON 对象'}), 400
    except Exception:
        return jsonify({'ok': False, 'error': '请求体 JSON 格式无效'}), 400

    try:
        raw_gender = payload.get('gender', '男')
        gender = str(raw_gender if raw_gender is not None else '男').strip() or '男'
        if gender not in ('男', '女'):
            return jsonify({'ok': False, 'error': '性别参数 gender 须为「男」或「女」'}), 400

        raw_sect = payload.get('sect', 2)
        if raw_sect is None or raw_sect == '':
            sect = 2
        elif isinstance(raw_sect, bool):
            return jsonify({'ok': False, 'error': '流派参数 sect 须为 1 或 2'}), 400
        else:
            sect = int(raw_sect)
            if sect not in (1, 2):
                return jsonify({'ok': False, 'error': '流派参数 sect 仅支持 1（晚子时按次日）或 2（晚子时按当日）'}), 400

        raw_start = payload.get('start_year', 1900)
        raw_end = payload.get('end_year', 2040)
        start_year = 1900 if (raw_start is None or raw_start == '') else int(raw_start)
        end_year = 2040 if (raw_end is None or raw_end == '') else int(raw_end)

        raw_hint = payload.get('year_hint')
        if raw_hint is None or str(raw_hint).strip() == '':
            year_hint = None
        elif isinstance(raw_hint, bool):
            return jsonify({'ok': False, 'error': '大致年份 year_hint 须为整数年份'}), 400
        else:
            year_hint = int(raw_hint)
    except (TypeError, ValueError) as exc:
        return jsonify({'ok': False, 'error': f'参数格式错误：{exc}'}), 400

    pillars, err = parse_sizhu_input(
        sizhu_text=payload.get('sizhu_text'),
        year_gz=payload.get('year_gz'),
        month_gz=payload.get('month_gz'),
        day_gz=payload.get('day_gz'),
        hour_gz=payload.get('hour_gz'),
        sect=sect,
    )
    if err:
        return jsonify({'ok': False, 'error': err}), 400

    result = reverse_sizhu(
        year_gz=pillars[0],
        month_gz=pillars[1],
        day_gz=pillars[2],
        hour_gz=pillars[3],
        gender=gender,
        sect=sect,
        start_year=start_year,
        end_year=end_year,
        year_hint=year_hint,
    )
    if not result.get('ok'):
        return jsonify(result), 400
    return jsonify(result), 200


@app.route('/api/liuyue', methods=['POST'])
def api_liuyue():
    try:
        payload = request.get_json(force=True) or {}
        year = int(payload['year'])
        day_gan = str(payload.get('day_gan', '') or '').strip()
        year_gan_zhi = str(payload.get('gan_zhi', '') or '').strip()
        if not day_gan:
            return jsonify({'ok': False, 'error': '缺少日干参数 day_gan'}), 400
        liu_yue = compute_liuyue_for_year(year=year, day_gan=day_gan, year_gan_zhi=year_gan_zhi)
        return jsonify({
            'ok': True,
            'year': year,
            'day_gan': day_gan,
            'liu_yue': liu_yue,
        })
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@app.route('/api/rules', methods=['GET', 'POST'])
def api_rules():
    if request.method == 'GET':
        return jsonify({
            'content': _read_rules(),
            'path': _user_rules_path(),
            'version': ENGINE_VERSION,
        })

    try:
        payload = request.get_json(force=True) or {}
        content = str(payload.get('content', ''))
        _write_rules(content)
        return jsonify({'ok': True, 'length': len(content)})
    except Exception as exc:
        return jsonify({'error': str(exc)}), 400


@app.route('/api/contacts', methods=['GET', 'POST'])
def api_contacts():
    if request.method == 'GET':
        with _CONTACTS_LOCK:
            contacts = [_serialize_contact(c) for c in _sort_contacts(_load_contacts_unlocked())]
        return jsonify({'contacts': contacts, 'count': len(contacts)})

    try:
        payload = request.get_json(force=True, silent=False)
        if not isinstance(payload, dict):
            return jsonify({'ok': False, 'error': '请求体须为 JSON 对象'}), 400
    except Exception:
        return jsonify({'ok': False, 'error': '请求体 JSON 格式无效'}), 400

    try:
        name = _parse_str_field(payload, 'name', CONTACT_NAME_MAX_LEN, default='') or '无名氏'
        gender = _normalize_gender(payload.get('gender', 'male'))
        mode = _normalize_mode(payload.get('mode', 'solar'))
        year = _parse_int_field(payload, 'year', 1900, 2100)
        month = _parse_int_field(payload, 'month', 1, 12)
        day = _parse_int_field(payload, 'day', 1, 31)
        hour = _parse_int_field(payload, 'hour', 0, 23, default=12)
        minute = _parse_int_field(payload, 'minute', 0, 59, default=0)
        hour_known = _parse_bool_flag(payload.get('hour_known', True), 'hour_known', default=True)

        raw_leap = payload.get('is_leap', False)
        if not isinstance(raw_leap, bool):
            raise ValueError('字段 is_leap 必须为布尔值')
        is_leap = raw_leap if mode == 'lunar' else False

        sect = _parse_int_field(payload, 'sect', 1, 2, default=2)
        yun_sect = _parse_int_field(payload, 'yun_sect', 1, 2, default=1)
        sizhu_text = _parse_str_field(payload, 'sizhu_text', CONTACT_TEXT_MAX_LEN, default='')
        bazi_summary = _parse_str_field(payload, 'bazi_summary', CONTACT_TEXT_MAX_LEN, default='')
        group_provided = 'group' in payload and payload.get('group') is not None
        note_provided = 'note' in payload and payload.get('note') is not None
        group = _parse_str_field(payload, 'group', CONTACT_GROUP_MAX_LEN, default='')
        note = _parse_str_field(payload, 'note', CONTACT_NOTE_MAX_LEN, default='')
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400

    now = _utc_now_iso()
    candidate = {
        'id': str(uuid.uuid4()),
        'name': name,
        'gender': gender,
        'mode': mode,
        'year': year,
        'month': month,
        'day': day,
        'hour': hour,
        'minute': minute,
        'hour_known': hour_known,
        'is_leap': is_leap,
        'sect': sect,
        'yun_sect': yun_sect,
        'sizhu_text': sizhu_text,
        'bazi_summary': bazi_summary,
        'group': group,
        'note': note,
        'notes': [],
        'created_at': now,
        'updated_at': now,
    }
    target_key = _contact_dedup_key(candidate)

    with _CONTACTS_LOCK:
        contacts = _load_contacts_unlocked()
        deduplicated = False
        saved_contact = candidate
        for existing in contacts:
            if _contact_dedup_key(existing) == target_key:
                deduplicated = True
                existing['name'] = name
                existing['hour_known'] = hour_known
                existing['sect'] = sect
                existing['yun_sect'] = yun_sect
                if sizhu_text:
                    existing['sizhu_text'] = sizhu_text
                if bazi_summary:
                    existing['bazi_summary'] = bazi_summary
                if group_provided:
                    existing['group'] = group
                if note_provided:
                    existing['note'] = note
                # 去重更新必须完整保留既有 notes 数组，绝不覆盖清空
                existing['notes'] = _normalize_notes_list(existing.get('notes'))
                existing['updated_at'] = now
                saved_contact = existing
                break
        if not deduplicated:
            contacts.append(candidate)
        contacts = _sort_contacts(contacts)
        _save_contacts_unlocked(contacts)
        total = len(contacts)
        serialized = _serialize_contact(saved_contact)

    return jsonify({
        'ok': True,
        'contact': serialized,
        'deduplicated': deduplicated,
        'count': total,
    })


@app.route('/api/contacts/<contact_id>', methods=['GET', 'PATCH', 'PUT', 'DELETE'])
def api_contact_detail(contact_id):
    cid = str(contact_id or '').strip()
    if not cid:
        return jsonify({'ok': False, 'error': '缺少联系人 ID'}), 400

    if request.method == 'GET':
        with _CONTACTS_LOCK:
            contacts = _load_contacts_unlocked()
            target = next((item for item in contacts if item.get('id') == cid), None)
            if target is None:
                return jsonify({'ok': False, 'error': '未找到该联系人记录'}), 404
            serialized = _serialize_contact(target)
        return jsonify({'ok': True, 'contact': serialized})

    if request.method == 'DELETE':
        with _CONTACTS_LOCK:
            contacts = _load_contacts_unlocked()
            new_contacts = [c for c in contacts if c.get('id') != cid]
            if len(new_contacts) == len(contacts):
                return jsonify({'ok': False, 'error': '未找到该联系人记录'}), 404
            new_contacts = _sort_contacts(new_contacts)
            _save_contacts_unlocked(new_contacts)
            total = len(new_contacts)
        return jsonify({'ok': True, 'count': total})

    # PATCH / PUT: 编辑 name / group / note / hour_known / hour / minute
    try:
        payload = request.get_json(force=True, silent=False)
        if not isinstance(payload, dict):
            return jsonify({'ok': False, 'error': '请求体须为 JSON 对象'}), 400
    except Exception:
        return jsonify({'ok': False, 'error': '请求体 JSON 格式无效'}), 400

    updates = {}
    try:
        if 'name' in payload:
            new_name = _parse_str_field(payload, 'name', CONTACT_NAME_MAX_LEN, default='')
            if not new_name:
                raise ValueError('称呼不能为空')
            updates['name'] = new_name
        if 'group' in payload:
            updates['group'] = _parse_str_field(payload, 'group', CONTACT_GROUP_MAX_LEN, default='')
        if 'note' in payload:
            updates['note'] = _parse_str_field(payload, 'note', CONTACT_NOTE_MAX_LEN, default='')
        if 'hour_known' in payload:
            updates['hour_known'] = _parse_bool_flag(payload.get('hour_known'), 'hour_known', default=True)
        if 'hour' in payload and payload.get('hour') is not None:
            updates['hour'] = _parse_int_field(payload, 'hour', 0, 23)
        if 'minute' in payload and payload.get('minute') is not None:
            updates['minute'] = _parse_int_field(payload, 'minute', 0, 59)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400

    with _CONTACTS_LOCK:
        contacts = _load_contacts_unlocked()
        target = None
        for item in contacts:
            if item.get('id') == cid:
                target = item
                break
        if target is None:
            return jsonify({'ok': False, 'error': '未找到该联系人记录'}), 404
        for k, v in updates.items():
            target[k] = v
        target['notes'] = _normalize_notes_list(target.get('notes'))
        target['updated_at'] = _utc_now_iso()
        contacts = _sort_contacts(contacts)
        _save_contacts_unlocked(contacts)
        total = len(contacts)
        serialized = _serialize_contact(target)

    return jsonify({'ok': True, 'contact': serialized, 'count': total})


@app.route('/api/contacts/<contact_id>/notes', methods=['GET', 'POST'])
def api_contact_notes(contact_id):
    cid = str(contact_id or '').strip()
    if not cid:
        return jsonify({'ok': False, 'error': '缺少联系人 ID'}), 400

    if request.method == 'GET':
        with _CONTACTS_LOCK:
            contacts = _load_contacts_unlocked()
            target = next((c for c in contacts if c.get('id') == cid), None)
            if target is None:
                return jsonify({'ok': False, 'error': '未找到该联系人记录'}), 404
            notes = _normalize_notes_list(target.get('notes'))
        return jsonify({'notes': notes, 'count': len(notes)})

    try:
        payload = request.get_json(force=True, silent=False)
        if not isinstance(payload, dict):
            return jsonify({'ok': False, 'error': '请求体须为 JSON 对象'}), 400
    except Exception:
        return jsonify({'ok': False, 'error': '请求体 JSON 格式无效'}), 400

    try:
        answer = _parse_str_field(payload, 'answer', CONTACT_NOTE_ANSWER_MAX_LEN, default='')
        if not answer:
            raise ValueError('AI 回答内容不能为空')
        question = _parse_str_field(payload, 'question', CONTACT_NOTE_QUESTION_MAX_LEN, default='')
        raw_title = _parse_str_field(payload, 'title', CONTACT_NOTE_TITLE_MAX_LEN, default='')
        title = raw_title or _default_note_title(question, answer)
        key_points = _parse_key_points_field(payload)
        model = _parse_str_field(payload, 'model', CONTACT_NOTE_MODEL_MAX_LEN, default='')
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400

    now = _utc_now_iso()
    new_note = {
        'id': uuid.uuid4().hex,
        'title': title,
        'question': question,
        'answer': answer,
        'key_points': key_points,
        'model': model,
        'created_at': now,
        'updated_at': now,
    }

    with _CONTACTS_LOCK:
        contacts = _load_contacts_unlocked()
        target = next((c for c in contacts if c.get('id') == cid), None)
        if target is None:
            return jsonify({'ok': False, 'error': '未找到该联系人记录'}), 404
        notes = _normalize_notes_list(target.get('notes'))
        notes.append(new_note)
        notes = _sort_contact_notes(notes)
        target['notes'] = notes
        target['updated_at'] = now
        contacts = _sort_contacts(contacts)
        _save_contacts_unlocked(contacts)
        total_notes = len(notes)

    return jsonify({'ok': True, 'note': new_note, 'count': total_notes})


@app.route('/api/contacts/<contact_id>/notes/<note_id>', methods=['DELETE'])
def api_contact_note_detail(contact_id, note_id):
    cid = str(contact_id or '').strip()
    nid = str(note_id or '').strip()
    if not cid or not nid:
        return jsonify({'ok': False, 'error': '缺少联系人 ID 或收藏 ID'}), 400

    with _CONTACTS_LOCK:
        contacts = _load_contacts_unlocked()
        target = next((c for c in contacts if c.get('id') == cid), None)
        if target is None:
            return jsonify({'ok': False, 'error': '未找到该联系人记录'}), 404
        notes = _normalize_notes_list(target.get('notes'))
        new_notes = [n for n in notes if n.get('id') != nid]
        if len(new_notes) == len(notes):
            return jsonify({'ok': False, 'error': '未找到该收藏记录'}), 404
        target['notes'] = _sort_contact_notes(new_notes)
        _save_contacts_unlocked(contacts)
        total_notes = len(new_notes)

    return jsonify({'ok': True, 'count': total_notes})


@app.route('/api/contacts/<contact_id>/notes/<note_id>/summarize', methods=['POST'])
def api_contact_note_summarize(contact_id, note_id):
    cid = str(contact_id or '').strip()
    nid = str(note_id or '').strip()
    if not cid or not nid:
        return jsonify({'ok': False, 'error': '缺少联系人 ID 或收藏 ID'}), 400

    payload = request.get_json(force=True, silent=True)
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        return jsonify({'ok': False, 'error': '请求体须为 JSON 对象'}), 400

    with _CONTACTS_LOCK:
        contacts = _load_contacts_unlocked()
        target = next((c for c in contacts if c.get('id') == cid), None)
        if target is None:
            return jsonify({'ok': False, 'error': '未找到该联系人记录'}), 404
        notes = _normalize_notes_list(target.get('notes'))
        note_obj = next((n for n in notes if n.get('id') == nid), None)
        if note_obj is None:
            return jsonify({'ok': False, 'error': '未找到该收藏记录'}), 404
        note_question = str(note_obj.get('question', '') or '')
        note_answer = str(note_obj.get('answer', '') or '')

    resolved = _resolve_ai_request(payload)
    preset = resolved['preset']
    is_token_plan = bool(preset) or (
        resolved['base_url'].rstrip('/') == _token_plan_base_url()
        and resolved['model'] == TOKEN_PLAN_MODEL
    )
    api_key = resolved['api_key']
    if not api_key:
        return jsonify({
            'ok': False,
            'error': '未检测到可用 API Key，请先在右上角「API 设置」填写，或直接展开原文查看。',
        }), 400

    chat_url = _normalize_chat_url(resolved['base_url'])
    model = resolved['model']
    user_content = (
        f'【提问】\n{note_question}\n\n【AI 解盘原文】\n{note_answer}'
        if note_question
        else f'【AI 解盘原文】\n{note_answer}'
    )

    req_body = {
        'model': model,
        'messages': [
            {'role': 'system', 'content': NOTE_SUMMARIZE_SYSTEM_PROMPT},
            {'role': 'user', 'content': user_content},
        ],
        'stream': False,
        'temperature': TOKEN_PLAN_TEMPERATURE if is_token_plan else 0.2,
        'max_tokens': TOKEN_PLAN_MAX_TOKENS if is_token_plan else 1024,
    }
    if is_token_plan:
        req_body['enable_thinking'] = False

    req = urllib.request.Request(
        chat_url,
        data=json.dumps(req_body).encode('utf-8'),
        headers={
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {api_key}',
        },
        method='POST',
    )

    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            raw_data = json.loads(resp.read().decode('utf-8', errors='replace'))
    except urllib.error.HTTPError as e:
        detail = _redact_secret(e.read().decode('utf-8', errors='replace'), api_key)
        if e.code == 401:
            return jsonify({'ok': False, 'error': 'API Key 无效或无权限（HTTP 401），请检查右上角「API 设置」。'}), 400
        if e.code == 404:
            return jsonify({'ok': False, 'error': f'模型「{model}」或接口地址不存在（HTTP 404），请检查「API 设置」。'}), 400
        return jsonify({'ok': False, 'error': f'提取要点失败（HTTP {e.code}）：{detail[:200]}'}), 502
    except Exception as exc:
        reason = _redact_secret(str(exc), api_key)
        return jsonify({'ok': False, 'error': f'提取要点请求超时或网络异常，请稍后重试（{reason[:160]}）'}), 502

    try:
        choices = raw_data.get('choices') or []
        content = ''
        if choices and isinstance(choices[0], dict):
            msg = choices[0].get('message') or {}
            content = str(msg.get('content', '') or '')
    except Exception:
        content = ''

    key_points = _parse_summarized_key_points(content)
    if not key_points:
        return jsonify({'ok': False, 'error': '模型未返回可识别的要点内容，请稍后重试或直接展开原文查看。'}), 502

    now = _utc_now_iso()
    with _CONTACTS_LOCK:
        contacts = _load_contacts_unlocked()
        target = next((c for c in contacts if c.get('id') == cid), None)
        if target is None:
            return jsonify({'ok': False, 'error': '未找到该联系人记录'}), 404
        notes = _normalize_notes_list(target.get('notes'))
        saved_note = None
        for n in notes:
            if n.get('id') == nid:
                n['key_points'] = key_points
                n['updated_at'] = now
                saved_note = n
                break
        if saved_note is None:
            return jsonify({'ok': False, 'error': '未找到该收藏记录'}), 404
        target['notes'] = _sort_contact_notes(notes)
        _save_contacts_unlocked(contacts)

    return jsonify({'ok': True, 'note': saved_note, 'key_points': key_points})


@app.route('/api/config', methods=['GET'])
@app.route('/api/ai-config-status', methods=['GET'])
def api_ai_config_status():
    has_env_key = bool(_BUNDLED_TOKEN_PLAN_KEY) or (
        False
        if DESKTOP_MODE
        else bool(
            os.environ.get('DASHSCOPE_API_KEY')
            or os.environ.get('QWEN_API_KEY')
            or os.environ.get('OPENAI_API_KEY')
        )
    )
    return jsonify({
        'has_env_key': has_env_key,
        'desktop_mode': DESKTOP_MODE,
        'default_base_url': DEFAULT_BASE_URL,
        'default_model': DEFAULT_MODEL,
        'presets': _ai_presets(),
    })


@app.route('/api/ai-test', methods=['POST'])
def api_ai_test():
    payload = request.get_json(force=True) or {}
    resolved = _resolve_ai_request(payload)
    preset = resolved['preset']
    is_token_plan = bool(preset) or (
        resolved['base_url'].rstrip('/') == _token_plan_base_url()
        and resolved['model'] == TOKEN_PLAN_MODEL
    )
    api_key = resolved['api_key']
    if not api_key:
        if preset:
            return jsonify({'ok': False, 'error': '服务端未读取到该预设的 API Key（请检查 ~/.aixiangfa_eval.env 中的 TOKEN_PLAN_API_KEY / DASHSCOPE_API_KEY）'}), 400
        return jsonify({'ok': False, 'error': '请先填写 API Key（或在环境变量中设置 DASHSCOPE_API_KEY）'}), 400

    chat_url = _normalize_chat_url(resolved['base_url'])
    model = resolved['model']

    test_body = {
        'model': model,
        'messages': [{'role': 'user', 'content': '请仅回复：连接成功'}],
        'max_tokens': TOKEN_PLAN_MAX_TOKENS if is_token_plan else 16,
        'stream': False,
    }
    if is_token_plan:
        test_body['enable_thinking'] = False
        test_body['temperature'] = TOKEN_PLAN_TEMPERATURE

    body = json.dumps(test_body).encode('utf-8')

    req = urllib.request.Request(
        chat_url,
        data=body,
        headers={
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {api_key}',
        },
        method='POST',
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = json.loads(resp.read().decode('utf-8'))
            reply = (
                raw.get('choices', [{}])[0]
                .get('message', {})
                .get('content', '')
            )
            return jsonify({'ok': True, 'model': model, 'reply': reply.strip()})
    except urllib.error.HTTPError as e:
        detail = _redact_secret(e.read().decode('utf-8', errors='replace'), api_key)
        return jsonify({'ok': False, 'error': f'HTTP {e.code}: {detail[:300]}'}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': f'网络或接口错误：{_redact_secret(str(exc), api_key)}'}), 400


@app.route('/api/ai-prompt-preview', methods=['POST'])
def api_ai_prompt_preview():
    """只读预览/盲测对照接口：不调用外部 LLM，直接返回路由、Prompt、字符观测指标、融合分数与校准信号。"""
    payload = request.get_json(force=True) or {}
    scope = str(payload.get('scope', 'both') or 'both')
    bazi_text = str(payload.get('bazi_text', '') or '')
    ziwei_context = str(payload.get('ziwei_context', '') or '')
    raw_bazi_signals = payload.get('bazi_signals')
    bazi_signals = raw_bazi_signals if isinstance(raw_bazi_signals, dict) else None
    raw_bazi_chart = payload.get('bazi_chart')
    bazi_chart = raw_bazi_chart if isinstance(raw_bazi_chart, dict) else None
    raw_ziwei_signals = payload.get('ziwei_signals')
    ziwei_signals = raw_ziwei_signals if isinstance(raw_ziwei_signals, dict) else None
    user_messages = payload.get('messages') or []
    prompt_mode = payload.get('prompt_mode')
    response_style = payload.get('response_style')
    custom_rules = str(payload.get('custom_rules', '') or '')
    query_years = payload.get('query_years')
    raw_cal_params = payload.get('calibrator_params')
    calibrator_params = raw_cal_params if isinstance(raw_cal_params, dict) else None
    raw_life_anchors = payload.get('life_anchors')
    life_anchors = raw_life_anchors if isinstance(raw_life_anchors, dict) else None

    rules_text = payload.get('rules_override')
    if rules_text is None:
        rules_text = _read_rules()

    bundle = _build_prompt_bundle(
        scope=scope,
        bazi_text=bazi_text,
        ziwei_context=ziwei_context,
        rules_text=str(rules_text),
        bazi_signals=bazi_signals,
        ziwei_signals=ziwei_signals,
        user_messages=user_messages,
        prompt_mode=prompt_mode,
        custom_rules=custom_rules,
        bazi_chart=bazi_chart,
        query_years=query_years,
        calibrator_params=calibrator_params,
        life_anchors=life_anchors,
        response_style=response_style,
    )
    return jsonify(bundle)


@app.route('/api/ai-read', methods=['POST'])
def api_ai_read():
    payload = request.get_json(force=True) or {}
    resolved = _resolve_ai_request(payload)
    preset = resolved['preset']
    is_token_plan = bool(preset) or (
        resolved['base_url'].rstrip('/') == _token_plan_base_url()
        and resolved['model'] == TOKEN_PLAN_MODEL
    )
    api_key = resolved['api_key']
    if not api_key:
        if is_token_plan:
            return jsonify({'error': '服务端未读取到该预设的 API Key（请检查 ~/.aixiangfa_eval.env 中的 TOKEN_PLAN_API_KEY / DASHSCOPE_API_KEY）。'}), 400
        return jsonify({'error': '未检测到 API Key：请点击「API 设置」填写阿里云百炼 / Qwen API Key，或配置 DASHSCOPE_API_KEY 环境变量。'}), 400

    chat_url = _normalize_chat_url(resolved['base_url'])
    model = resolved['model']
    scope = str(payload.get('scope', 'both') or 'both')
    bazi_text = str(payload.get('bazi_text', '') or '')
    ziwei_context = str(payload.get('ziwei_context', '') or '')
    raw_bazi_signals = payload.get('bazi_signals')
    bazi_signals = raw_bazi_signals if isinstance(raw_bazi_signals, dict) else None
    raw_bazi_chart = payload.get('bazi_chart')
    bazi_chart = raw_bazi_chart if isinstance(raw_bazi_chart, dict) else None
    raw_ziwei_signals = payload.get('ziwei_signals')
    ziwei_signals = raw_ziwei_signals if isinstance(raw_ziwei_signals, dict) else None
    user_messages = payload.get('messages') or []
    enable_thinking = bool(payload.get('enable_thinking', False))
    prompt_mode = payload.get('prompt_mode')
    # /api/ai-read 强制大白话极简输出（不开放 pro 切换）
    response_style = 'plain'
    custom_rules = str(payload.get('custom_rules', '') or '')
    query_years = payload.get('query_years')
    raw_cal_params = payload.get('calibrator_params')
    calibrator_params = raw_cal_params if isinstance(raw_cal_params, dict) else None
    raw_life_anchors = payload.get('life_anchors')
    life_anchors = raw_life_anchors if isinstance(raw_life_anchors, dict) else None

    if not user_messages:
        return jsonify({'error': '请先输入你想咨询的问题或选择快捷解读主题。'}), 400

    rules_text = payload.get('rules_override')
    if rules_text is None:
        rules_text = _read_rules()

    system_prompt = _build_system_prompt(
        scope,
        bazi_text,
        ziwei_context,
        str(rules_text),
        bazi_signals=bazi_signals,
        ziwei_signals=ziwei_signals,
        user_messages=user_messages,
        prompt_mode=prompt_mode,
        custom_rules=custom_rules,
        bazi_chart=bazi_chart,
        query_years=query_years,
        calibrator_params=calibrator_params,
        life_anchors=life_anchors,
        response_style=response_style,
    )

    messages = [{'role': 'system', 'content': system_prompt}]
    for m in user_messages[-12:]:
        role = m.get('role')
        content = str(m.get('content', '') or '').strip()
        if role in ('user', 'assistant') and content:
            messages.append({'role': role, 'content': content})

    req_body = {
        'model': model,
        'messages': messages,
        'stream': True,
        'temperature': float(payload.get(
            'temperature',
            TOKEN_PLAN_TEMPERATURE if is_token_plan else 0.7,
        )),
    }
    if is_token_plan:
        req_body['max_tokens'] = TOKEN_PLAN_MAX_TOKENS
    if enable_thinking:
        req_body['enable_thinking'] = True

    def _open_stream(thinking_mode):
        body = dict(req_body)
        if thinking_mode is True:
            body['enable_thinking'] = True
        elif thinking_mode is False:
            body['enable_thinking'] = False
        req = urllib.request.Request(
            chat_url,
            data=json.dumps(body).encode('utf-8'),
            headers={
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {api_key}',
                'Accept': 'text/event-stream',
            },
            method='POST',
        )
        return urllib.request.urlopen(req, timeout=180)

    def generate():
        thinking_mode = True if enable_thinking else None
        allow_inspection_retry = bool(enable_thinking) or is_token_plan
        emitted = False
        while True:
            try:
                with _open_stream(thinking_mode) as resp:
                    for raw_line in resp:
                        line = raw_line.decode('utf-8', errors='replace').strip()
                        if not line or not line.startswith('data:'):
                            continue
                        data_str = line[5:].strip()
                        if data_str == '[DONE]':
                            break
                        try:
                            chunk = json.loads(data_str)
                        except json.JSONDecodeError:
                            continue
                        choices = chunk.get('choices') or []
                        if not choices:
                            continue
                        delta = choices[0].get('delta') or {}
                        reasoning = delta.get('reasoning_content')
                        content = delta.get('content')
                        if reasoning:
                            emitted = True
                            yield f"data: {json.dumps({'reasoning': reasoning}, ensure_ascii=False)}\n\n"
                        if content:
                            emitted = True
                            yield f"data: {json.dumps({'delta': content}, ensure_ascii=False)}\n\n"
                yield f"data: {json.dumps({'done': True})}\n\n"
                return
            except urllib.error.HTTPError as e:
                detail = _redact_secret(e.read().decode('utf-8', errors='replace'), api_key)
                inspection_failed = (
                    'data_inspection_failed' in detail
                    or 'DataInspectionFailed' in detail
                    or 'data inspection' in detail.lower()
                )
                if inspection_failed and allow_inspection_retry and not emitted:
                    allow_inspection_retry = False
                    thinking_mode = False
                    req_body['enable_thinking'] = False
                    continue
                msg = f'模型接口返回 HTTP {e.code}：{detail[:400]}'
                if e.code == 401:
                    msg = 'API Key 无效或无权限（HTTP 401），请检查「API 设置」中的 Key。'
                elif e.code == 404:
                    msg = f'模型「{model}」或接口地址不存在（HTTP 404），请确认阿里云百炼控制台已开通该模型名称（如 qwen-max / qwen-plus / qwen3-max / qwen4-max）。'
                elif inspection_failed:
                    msg = f'内容审核未通过（HTTP {e.code}）：{detail[:400]}'
                yield f"data: {json.dumps({'error': msg}, ensure_ascii=False)}\n\n"
                return
            except Exception as exc:
                yield f"data: {json.dumps({'error': f'请求模型失败：{_redact_secret(str(exc), api_key)}'}, ensure_ascii=False)}\n\n"
                return

    return Response(
        stream_with_context(generate()),
        mimetype='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',
            'X-Accel-Buffering': 'no',
        },
    )


if __name__ == '__main__':
    host = (os.environ.get('JINGZHUO_HOST') or '127.0.0.1').strip() or '127.0.0.1'
    port = int(os.environ.get('JINGZHUO_PORT') or os.environ.get('PORT') or 5050)
    print()
    print('=' * 60)
    print('  精琢 V1.2.5 · 八字与紫微天地人三盘 + Qwen AI 合参解盘')
    print(f'  请用浏览器打开: http://{host}:{port}')
    print('=' * 60)
    print()
    app.run(debug=False, host=host, port=port, threaded=True, use_reloader=False)
