"""Small three-valued dependency graphs for the two §15 examples.

A blocker is an explicit interpretive premise. No implicit cancellation, event
forecast or chart completion is performed. Disabling an edge leaves all nodes.
"""
from dataclasses import asdict, dataclass
from typing import Optional, Tuple
from pathlib import Path
import json

if __package__:
    from .config_versions import STEMS, BRANCHES, DEFAULT_VERSION, get_hidden_stems
else:
    from config_versions import STEMS, BRANCHES, DEFAULT_VERSION, get_hidden_stems


@dataclass(frozen=True)
class Node:
    id: str
    glyph: str
    pillar: str
    mode: str
    layer: str = "原局"
    parent: Optional[str] = None

    def __post_init__(self):
        if self.pillar not in ("年", "月", "日", "时", "未载"):
            raise ValueError("无效柱位")
        if self.mode not in ("透", "藏", "支") or self.layer not in ("原局", "运", "年"):
            raise ValueError("须注明透藏或支以及层级")
        if len(self.glyph) != 1 or self.glyph not in (BRANCHES if self.mode == "支" else STEMS):
            raise ValueError("须明确区分天干和地支")
        if (self.mode == "藏") != bool(self.parent):
            raise ValueError("藏干须指定来源支")


@dataclass(frozen=True)
class Action:
    id: str
    relation: str
    source: str
    target: str
    blockers: Tuple[str, ...] = ()
    enabled: Optional[bool] = True  # None = 候选关系成立，但有效性尚未确定


@dataclass(frozen=True)
class Model:
    nodes: Tuple[Node, ...]
    actions: Tuple[Action, ...]
    name: str
    day: str              # node id
    objective: str        # action id
    desired: bool         # desired status of the objective
    explanation: str


def ten_god(day, stem):
    """Ten-god role of a stem, using the given day stem."""
    if day not in tuple(STEMS) or stem not in tuple(STEMS):
        raise ValueError("须传入两个天干")
    a, b = STEMS.index(day), STEMS.index(stem)
    roles = (("比肩", "劫财"), ("食神", "伤官"), ("偏财", "正财"),
             ("七煞", "正官"), ("偏印", "正印"))
    return roles[(b // 2 - a // 2) % 5][(a - b) % 2]


def _by_id(entries):
    lookup = {item.id: item for item in entries}
    if len(lookup) != len(entries) or not all(lookup):
        raise ValueError("编号须唯一且非空")
    return lookup


def _valid_relation(a, source, target):
    if (source.mode == "支") != (target.mode == "支"):
        return False
    x, y = source.glyph, target.glyph
    if source.mode == "支":
        i, j = BRANCHES.index(x), BRANCHES.index(y)
        return {"合": (i + j) % 12 == 1, "冲": (i - j) % 12 == 6}.get(a.relation, False)
    i, j = STEMS.index(x), STEMS.index(y)
    return {"合": abs(i - j) == 5, "克": (j // 2 - i // 2) % 5 == 2}.get(a.relation, False)


def evaluate(model, suspend=None):
    """Return a JSON-friendly, topologically ordered chain of localized effects."""
    nodes, actions = _by_id(model.nodes), _by_id(model.actions)
    if model.day not in nodes or nodes[model.day].mode != "透" or nodes[model.day].pillar != "日":
        raise ValueError("缺少日干")
    if model.objective not in actions or type(model.desired) is not bool:
        raise ValueError("须给出目标作用与所需状态")
    if suspend is not None and suspend not in actions:
        raise ValueError("被暂停的作用不存在")
    day = nodes[model.day].glyph
    for n in nodes.values():
        if n.mode == "藏":
            p = nodes.get(n.parent)
            if (p is None or p.mode != "支" or (p.pillar, p.layer) != (n.pillar, n.layer)
                    or n.glyph not in get_hidden_stems(p.glyph, DEFAULT_VERSION)):
                raise ValueError("藏干与所指支不符")
    for a in actions.values():
        if (a.source not in nodes or a.target not in nodes or
                not _valid_relation(a, nodes[a.source], nodes[a.target])):
            raise ValueError("作用两端或关系不合法 " + a.id)
        if not set(a.blockers) <= actions.keys() or (a.enabled is not None and type(a.enabled) is not bool):
            raise ValueError("未定义的阻断作用或启用状态 " + a.id)
    active = {}
    visiting = set()
    chain = []

    def resolve(key):
        if key in visiting:
            raise ValueError("有循环依赖 " + key)
        if key in active:
            return active[key]
        visiting.add(key)
        a = actions[key]
        deps = {k: resolve(k) for k in a.blockers}
        if key == suspend:
            state, reason = False, "暂停"
        elif a.enabled is False:
            state, reason = False, "前提不满足"
        elif True in deps.values():
            state, reason = False, "被阻断"
        elif a.enabled is None or None in deps.values():
            state, reason = None, "待定"
        else:
            state, reason = True, "有效"
        active[key] = state
        visiting.remove(key)
        chain.append({**asdict(a), "active": state, "reason": reason,
                      "blocked_by": [k for k, v in deps.items() if v is True],
                      "pending": [k for k, v in deps.items() if v is None]})
        return state

    for key in actions:
        resolve(key)
    status = active[model.objective]
    goal = actions[model.objective]
    return {
        "goal": model.name, "objective": goal.id, "target": goal.target, "desired": model.desired,
        "reached": status == model.desired if status is not None else None, "suspended": suspend,
        "source": model.explanation, "hidden_stems": DEFAULT_VERSION.value,
        "nodes": [{**asdict(n), "role": ("日主" if n.id == model.day else ten_god(day, n.glyph))
                   if n.mode != "支" else None} for n in model.nodes],
        "chain": chain,
    }


def ablate(model, action_id):
    """Test an action relative to an explicit objective, conditional on the model."""
    if action_id is None:
        raise ValueError("请指明被暂停的作用")
    before, after = evaluate(model), evaluate(model, action_id)
    effects = {(True, False): "必要", (False, True): "妨碍",
               (True, True): "仍可达", (False, False): "仍不可达"}
    effect = effects.get((before["reached"], after["reached"]), "待定")
    return {"action": action_id, "effect": effect, "before": before, "after": after}


def wu_gui_model(day, effective=True):
    """§15 assumes 戊合癸 blocks 癸克丁. Preserve unknown pillar positions."""
    if day not in ("甲", "乙"):
        raise ValueError("此例只讨论甲日与乙日")
    nodes = (
        Node("day", day, "日", "透"), Node("you", "酉", "月", "支"),
        Node("xin", "辛", "月", "藏", parent="you"), Node("ding", "丁", "未载", "透"),
        Node("gui", "癸", "未载", "透"), Node("wu", "戊", "时" if day == "乙" else "未载", "透"),
    )
    actions = (
        Action("wu_gui", "合", "wu", "gui", enabled=effective),
        Action("gui_ding", "克", "gui", "ding", ("wu_gui",)),
        Action("ding_xin", "克", "ding", "xin", ("gui_ding",)),
    )
    control = ten_god(day, "辛") == "七煞"
    return Model(nodes, actions, "食神制煞" if control else "印制伤而护官", "day", "ding_xin",
                 control, "子平真诠研习笔记第 10 条及第 15 章例式，合若有效会阻止癸制丁，未设其他救应")


def clash_model(second=False):
    """A controlled alternative-path test for §7, not a completed chart."""
    nodes = (
        Node("day", "甲", "日", "透"), Node("you", "酉", "月", "支"),
        Node("mao", "卯", "未载", "支"), Node("xu", "戌", "未载", "支"),
        Node("chen", "辰", "未载", "支"),
    )
    actions = (
        Action("xu_mao", "合", "xu", "mao"),
        Action("chen_you", "合", "chen", "you", enabled=second),
        Action("mao_you", "冲", "mao", "you", ("xu_mao", "chen_you")),
    )
    return Model(nodes, actions, "酉免受卯冲", "day", "mao_you", False,
                 "参考第 7 章解冲，合能解冲为显式假设。辰酉合为另设的替代路径开关")


def examples():
    return {
        "乙日制煞": ablate(wu_gui_model("乙"), "wu_gui"),
        "甲日护官": ablate(wu_gui_model("甲"), "wu_gui"),
        "单路解冲": ablate(clash_model(), "xu_mao"),
        "另路解冲": ablate(clash_model(True), "xu_mao"),
        "另路待定": ablate(clash_model(None), "xu_mao"),
    }


if __name__ == "__main__":
    dest = Path(__file__).resolve().parent / "reports" / "xiang_shen_examples.json"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(json.dumps(examples(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print({name: item["effect"] for name, item in examples().items()})
