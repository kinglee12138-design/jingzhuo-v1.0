"""Blind Lü confirmation features. No filesystem access at import, no outcome input."""
from __future__ import annotations

import sys
from pathlib import Path
from types import ModuleType
from typing import Iterable, Mapping, Optional

GAN = "甲乙丙丁戊己庚辛壬癸"
ZHI = "子丑寅卯辰巳午未申酉戌亥"
CYCLE = tuple(GAN[i % 10] + ZHI[i % 12] for i in range(60))
INDEX = {gz: i for i, gz in enumerate(CYCLE)}
GRAVE = {"木": "未", "火": "戌", "土": "戌", "金": "丑", "水": "辰"}
# Article 四格 uses storage membership, distinct from the A1/L16 five-element graves.
# Soil is the main element of these branches and is handled at higher priority.
ROOT_STORE = {"辰": "水木", "戌": "火金", "丑": "水金", "未": "火木"}
HARMONY = frozenset(frozenset(x) for x in
                    "子丑 寅亥 卯戌 辰酉 巳申 午未 申子 子辰 寅午 午戌 巳酉 酉丑 亥卯 卯未".split())
TIMELINE_IDS = ("S1", "S2", "K9", "B9", "M-02", "liunian_cai_branch")
DAYUN_FIELDS = ("R4", "A1_father", "A1_mother", "L16_father",
                "L16_mother", "wrong_father", "wrong_mother")
ROOT_CELLS = ("self_self", "self_state", "state_self", "state_state")


def load_engine(path: Path) -> ModuleType:
    """Load the runner's verified, local, standalone module without consulting .pyc."""
    path = Path(path).resolve(strict=True)
    if path.name != "bazi_calibration.py":
        raise ValueError("Expected bazi_calibration.py")
    engine = ModuleType("_lvshi_calibration")
    engine.__file__ = str(path)
    code = compile(path.read_bytes(), engine.__file__, "exec", dont_inherit=True)
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        exec(code, engine.__dict__)
    finally:
        sys.dont_write_bytecode = previous
    return engine


def valid_pillars(pillars) -> bool:
    """Check four ganzhi tokens. The separately supplied bazi_ok is a runner filter."""
    return (isinstance(pillars, (tuple, list)) and len(pillars) == 4
            and all(isinstance(gz, str) and gz in INDEX for gz in pillars))


def _pillars(person):
    p = person.get("bazi")
    if not valid_pillars(p):
        raise ValueError("Expected four valid ganzhi")
    return tuple(p)


def _roles(p, engine):
    day = engine.GAN_WX[p[2][0]]
    cai = engine.WX_CTRL[day]
    yin = next(w for w, child in engine.WX_GEN.items() if child == day)
    return cai, yin


def _owner(indices):
    # Year and month on the 'state' side, day and hour on the 'self' side.
    owners = {"state" if i < 2 else "self" for i in indices}
    return next(iter(owners)) if len(owners) == 1 else None


def _root(element, seat, branches, main_elements):
    for kind, locations in (
        ("main", [i for i, w in enumerate(main_elements) if w == element]),
        ("store", [i for i, z in enumerate(branches) if element in ROOT_STORE.get(z, "")]),
        ("seat", [seat]),
    ):
        if locations:
            # A tie across sides is ambiguous; never break it by a lower priority rule.
            return {"tier": kind, "indices": locations, "owner": _owner(locations)}
    raise AssertionError("unreachable after seat fallback")


def root_trace(pillars, engine) -> dict:
    """Adjacent stems or any two branch mains. Require consensus across eligible pairs."""
    if not valid_pillars(pillars):
        raise ValueError("Expected four valid ganzhi")
    cai, yin = _roles(pillars, engine)
    branches = [x[1] for x in pillars]
    mains = [engine.GAN_WX[engine.ZHI_MAIN_GAN[z]] for z in branches]
    stems = [engine.GAN_WX[x[0]] for x in pillars]
    pairs = []
    for layer, elements in (("stem", stems), ("branch_main", mains)):
        for i, w in enumerate(elements):
            if w != cai:
                continue
            for j, v in enumerate(elements):
                if v != yin or (layer == "stem" and abs(i-j) != 1):
                    continue
                a = _root(cai, i, branches, mains)
                b = _root(yin, j, branches, mains)
                cell = (a["owner"] + "_" + b["owner"]) if a["owner"] and b["owner"] else None
                pairs.append({"layer": layer, "wealth_column": i, "seal_column": j,
                              "wealth_root": a, "seal_root": b, "cell": cell})
    cells = {x["cell"] for x in pairs}
    if not pairs:
        return {"root_cell": None, "reason": "no_pair", "pairs": []}
    if None in cells or len(cells) != 1:
        return {"root_cell": None, "reason": "ambiguous", "pairs": pairs}
    return {"root_cell": cells.pop(), "reason": "unique", "pairs": pairs}


def _wx_weights(p, engine):
    """S56MAX mass, using its own 巳 order and excluding the day stem."""
    weights = {w: 0.0 for w in engine.WX_GEN}
    for i, (g, z) in enumerate(p):
        weights[engine.GAN_WX[g]] += engine.S56MAX_STEM_WEIGHTS[i]
        hidden = engine.S56MAX_HIDE_GANS[z]
        for h, frac in zip(hidden, engine.S56MAX_HIDE_WEIGHTS[len(hidden)]):
            weights[engine.GAN_WX[h]] += engine.S56MAX_BRANCH_WEIGHTS[i] * frac
    return weights


def static_features(person: Mapping, engine: ModuleType) -> dict:
    p = _pillars(person)
    dm, dz = p[2]
    mz = p[1][1]
    visible = [p[i][0] for i in (0, 1, 3)]
    main = [engine.ZHI_MAIN_GAN[x[1]] for x in p]
    ss = [engine.get_shi_shen(dm, g) for g in visible + main]
    chong = frozenset((mz, dz)) in engine.DAY_BRANCH_CHONG_PAIRS
    joined = any(frozenset((p[i][1], dz)) in HARMONY for i in (0, 3))
    mass = _wx_weights(p, engine)
    roots = root_trace(p, engine)
    return {
        "root_cell": roots["root_cell"],
        "root_reason": roots["reason"],
        "A2": (sum(s in engine.GUAN_SHA_SS for s in ss) >= 2
               and sum(s in engine.YIN_XIAO_SS for s in ss) >= 2),
        "A4": chong and joined,
        "C5a": mz in "巳午未" and dm in "甲乙丙丁" and (mass["木"] + mass["火"]) / 9.5 >= 0.45,
        "C5b": mz in "亥子丑" and dm in "庚辛壬癸" and (mass["金"] + mass["水"]) / 9.5 >= 0.45,
    }


def valid_start_age(value) -> bool:
    """Integer nominal age only. No rounding or coercion of ambiguous source values."""
    return type(value) is int and value > 0


def _dayun(p, gender, age, start):
    """The first decade is the adjacent month pillar, not the month itself."""
    if age < start:
        return None
    forward = (gender == "男") == (GAN.index(p[0][0]) % 2 == 0)
    steps = 1 + (age - start) // 10
    return CYCLE[(INDEX[p[1]] + (steps if forward else -steps)) % 60]


def _timeline(p, gender, years, birth, engine):
    steps = [{"liu_nian": [{"year": y, "age": y - birth + 1,
                            "gan_zhi": engine.year_to_gan_zhi(y)} for y in years]}]
    chart = {"pillars_list": [{"gan": g, "zhi": z} for g, z in p],
             "大运": {"steps": steps}}
    rows = engine.build_risk_timeline(chart, gender=gender, hour_known=True)
    result = {}
    for row in rows:
        y = row["year"]
        if y in result or row["age"] != y - birth + 1:
            raise ValueError("Timeline changed year/age contract")
        result[y] = {signal["id"] for signal in row["signals"]}
    if set(result) != set(years):
        raise ValueError("Timeline did not cover all supplied years")
    return result


def annual_features(person: Mapping, years: Iterable[int], engine: ModuleType) -> dict:
    """Return all flags by Gregorian year. A missing start age is not a negative."""
    p = _pillars(person)
    gender, birth = person.get("gender"), person.get("birth_year")
    if gender not in ("男", "女") or type(birth) is not int:
        raise ValueError("Expected gender and integer birth year")
    years = list(years)
    if any(type(year) is not int or year < birth for year in years):
        raise ValueError("Expected integer calendar years on or after birth")
    years = sorted(set(years))
    if not years:
        return {}
    timeline = _timeline(p, gender, years, birth, engine)
    dm = p[2][0]
    start = person.get("start_age")
    natal = {engine.get_shi_shen(dm, p[i][0]) for i in (0, 1, 3)}
    cai, yin = _roles(p, engine)
    father, mother = GRAVE[cai], GRAVE[yin]
    out = {}
    for year in years:
        g, z = engine.year_to_gan_zhi(year)
        auspices = {engine.get_shi_shen(dm, g), engine.get_zhi_main_shi_shen(dm, z)}
        officer = bool(auspices & engine.GUAN_SHA_SS)
        seal = bool(auspices & engine.YIN_XIAO_SS)
        row = {name: name in timeline[year] for name in TIMELINE_IDS}
        row.update(R2=officer, wet=z in "丑辰", dry=z in "未戌",
                   grave_father=z == father, grave_mother=z == mother)
        if not valid_start_age(start):
            row.update(dict.fromkeys(DAYUN_FIELDS))
        else:
            decade = _dayun(p, gender, year - birth + 1, start)
            repeated = decade is not None and decade[1] == z
            row.update(
                A1_father=repeated or z == father,
                A1_mother=repeated or z == mother,
                wrong_father=repeated or z == mother,
                wrong_mother=repeated or z == father,
                L16_father=decade is not None and decade[1] == father,
                L16_mother=decade is not None and decade[1] == mother,
            )
            row["R4"] = False
            if decade is not None:
                context = natal | {engine.get_shi_shen(dm, decade[0])}
                row["R4"] = ((officer and bool(context & engine.YIN_XIAO_SS)) or
                             (seal and bool(context & engine.GUAN_SHA_SS)))
        out[year] = row
    return out
