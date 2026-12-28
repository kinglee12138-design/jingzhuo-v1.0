"""Explicit, immutable symbol tables. Never import a live chart or a production engine."""
from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Optional, Tuple

STEMS = "甲乙丙丁戊己庚辛壬癸"
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"


class HiddenStemVersion(str, Enum):
    CANGDUN = "yuanhai_cangdun"       # 渊海子平 87，成员与项目现用相同
    YUANHAI = "yuanhai_fenye"        # 渊海子平 61–83，原文能辨认的具名干
    SANMING = "sanming_fenye"        # 三命通会卷二 352–364，按司事顺序


DEFAULT_VERSION = HiddenStemVersion.CANGDUN


def _by_branch(*values):
    if len(values) != 12:
        raise ValueError("十二支表不完整")
    return MappingProxyType(dict(zip(BRANCHES, values)))


# Do not use order in a poem as an assumed hierarchy of strength.
_CANGDUN = _by_branch("癸", "癸辛己", "甲丙戊", "乙", "乙戊癸", "庚丙戊",
                      "丁己", "乙己丁", "庚壬戊", "辛", "辛丁戊", "壬甲")
_YUANHAI = _by_branch("壬癸", "癸辛己", "丙甲", "乙", "乙癸戊", "戊丙",
                      "己丙丁", "丁乙己", "壬庚", "庚辛", "辛丁己", "癸壬甲")
# Preserve the two unnamed earth phases. Render 已土 as 己土 only in the two
# passages explicitly naming soil. Construction text 四月建已 reads 巳.
SANMING_PHASES = _by_branch(
    (("壬", 7), ("癸", 23)), (("癸", 7), ("庚", 5), ("己", 18)),
    (("艮土", 5), ("丙", 5), ("甲", 20)), (("甲", 7), ("乙", 23)),
    (("乙", 7), ("壬", 5), ("戊", 18)), (("戊", 7), ("庚", 5), ("丙", 18)),
    (("丙", 7), ("丁", 23)), (("丁", 7), ("甲", 5), ("己", 18)),
    (("坤土", 5), ("壬", 5), ("庚", 20)), (("庚", 7), ("辛", 23)),
    (("辛", 7), ("丙", 5), ("戊", 18)), (("戊", 5), ("甲", 5), ("壬", 20)),
)
HIDDEN_STEMS = MappingProxyType({
    HiddenStemVersion.CANGDUN: _by_branch(*(tuple(_CANGDUN[b]) for b in BRANCHES)),
    HiddenStemVersion.YUANHAI: _by_branch(*(tuple(_YUANHAI[b]) for b in BRANCHES)),
    HiddenStemVersion.SANMING: _by_branch(*(
        tuple(x if x in STEMS else None for x, _ in SANMING_PHASES[b]) for b in BRANCHES
    )),
})


def get_hidden_stems(branch: str, version=DEFAULT_VERSION) -> Tuple[Optional[str], ...]:
    """Return members, in source order. None denotes unresolved yin/yang of soil."""
    if not isinstance(branch, str) or len(branch) != 1 or branch not in BRANCHES:
        raise ValueError(f"非法地支 {branch!r}")
    return HIDDEN_STEMS[HiddenStemVersion(version)][branch]


def sanming_commander(branch: str, day: int) -> str:
    """Return the raw phase name using the source's 30-day index, starting at 1."""
    if type(day) is not int or not 1 <= day <= 30 or branch not in SANMING_PHASES:
        raise ValueError("需要合法月支和第 1 至 30 日")
    for name, span in SANMING_PHASES[branch]:
        if day <= span:
            return name
        day -= span
    raise ValueError("司事表不足三十日")


# 紫微斗数全书卷二 88–94. Ordered as 禄、权、科、忌.
SIHUA_BOOK = MappingProxyType({
    "甲": ("廉贞", "破军", "武曲", "太阳"), "乙": ("天机", "天梁", "紫微", "太阴"),
    "丙": ("天同", "天机", "文昌", "廉贞"), "丁": ("太阴", "天同", "天机", "巨门"),
    "戊": ("贪狼", "太阴", "右弼", "天机"), "己": ("武曲", "贪狼", "天梁", "文曲"),
    "庚": ("太阳", "武曲", "太阴", "天同"), "辛": ("巨门", "太阳", "文曲", "文昌"),
    "壬": ("天梁", "紫微", "天府", "武曲"), "癸": ("破军", "巨门", "太阴", "贪狼"),
})


@dataclass(frozen=True)
class ZwConfig:
    """Two orthogonal switches. The other fields are held equal to the book."""
    ren_ke: str = "天府"
    huoling_by_hour: bool = False

    def __post_init__(self):
        if self.ren_ke not in ("天府", "左辅") or type(self.huoling_by_hour) is not bool:
            raise ValueError("仅支持壬科天府/左辅和布尔型火铃开关")

    @property
    def version(self):
        return "壬科" + self.ren_ke + ("·年支顺数时支" if self.huoling_by_hour else "·只按年支")

    @property
    def sihua_table(self):
        return MappingProxyType({**SIHUA_BOOK, "壬": ("天梁", "紫微", self.ren_ke, "武曲")})

    def sihua(self, stem):
        if stem not in SIHUA_BOOK:
            raise ValueError("四化需要一个年干")
        return self.sihua_table[stem]


ZW_BOOK = ZwConfig()
# Isolate only the two differences documented by the project notes.
ZW_PROJECT = ZwConfig(ren_ke="左辅", huoling_by_hour=True)

# 紫微斗数全书卷二 84. Year-branch index mod 4 -> 火, 铃.
_FIRE_BELL = (("寅", "戌"), ("卯", "戌"), ("丑", "卯"), ("酉", "戌"))


def fire_bell(year_branch: str, hour: Optional[str], config: ZwConfig) -> Tuple[str, str]:
    """Hour edition uses 子 as offset zero and advances both stars clockwise."""
    if year_branch not in tuple(BRANCHES) or (hour is not None and hour not in tuple(BRANCHES)):
        raise ValueError("火铃按年支和时支计算")
    if config.huoling_by_hour and hour is None:
        raise ValueError("此版本的火铃安法需要时支")
    fire, bell = _FIRE_BELL[BRANCHES.index(year_branch) % 4]
    step = BRANCHES.index(hour) if config.huoling_by_hour else 0
    return BRANCHES[(BRANCHES.index(fire) + step) % 12], BRANCHES[(BRANCHES.index(bell) + step) % 12]
