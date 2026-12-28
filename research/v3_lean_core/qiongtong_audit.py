"""Read the §15 findings in the research note, compare to the actual v0.2 JSON.

No repair is applied. An unexpected source cell goes to review, never to the
confirmed count. audit() does no I/O. Only the CLI generates files.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
BOOKS = HERE.parent / "古籍经典库"
TABLE_PATH = "03_穷通宝鉴/qiongtong_120格调候表.json"
NOTE_PATH = "研习笔记/DeepSeek_穷通宝鉴.md"
STEMS = "甲乙丙丁戊己庚辛壬癸"
MONTHS = "寅卯辰巳午未申酉戌亥子丑"


def _branch(when, role, stems, **details):
    # Names are explicit inputs to a future evaluator, not inferred thresholds.
    return {"when": when, "role": role, "stems": list(stems), **details}


def _proposal(cell):
    # Only E1 has an unconditional fully specified ordering. Other rules preserve
    # unspecified source candidates and provide a partial order or guarded use.
    mapping = {
        "甲-酉": [_branch("always", "priority", "丁丙庚")],
        "甲-丑": [_branch("always", "precedence", "庚丁"),
                 _branch("always", "support", "甲", target="丁")],
        "乙-戌": [_branch("甲出现", "support", "甲", target="乙",
                         scope="提要见甲，正文例为甲申时")],
        "乙-酉": [_branch("无癸", "fallback", "壬", replaces="癸")],
        "己-酉": [_branch("用癸", "support", "辛", target="癸")],
        "庚-亥": [_branch("用丁", "support", "甲", target="丁")],
        "壬-寅": [_branch("有比劫", "only_if", "戊"),
                 _branch("无比劫", "priority", "庚丙")],
        "甲-戌": [_branch("土旺", "lead", "甲"), _branch("木旺", "lead", "庚")],
        "癸-巳": [_branch("无辛", "fallback", "庚", replaces="辛"),
                 _branch("丁破格且有壬", "rescue", "壬", target="丁")],
        "癸-丑": [_branch("支成金局", "require", "丙", condition="透且得地"),
                 _branch("支成火局", "use", "庚辛", ordered=False)],
        "辛-辰": [_branch("有丙且癸出干", "control", "癸", target="丙")],
    }
    if cell not in mapping:
        raise ValueError("笔记新增检查项，需先补充校验器：" + cell)
    return mapping[cell]


def _note_entries(note):
    section = None
    found = {}
    for line_no, line in enumerate(note.splitlines(), 1):
        if line.startswith("## 15. "):
            section = "intro"
            continue
        if section is None:
            continue
        if line.startswith("## ") or line.startswith("### C."):
            break
        if line.startswith(("### A.", "### B.")):
            section = line[4]
            continue
        if section == "A" and line.startswith("| E"):
            fields = [s.strip() for s in line.strip("|").split("|")]
            ident, key, raw, evidence, _ = fields
            cell = key.strip("*")
            expected = {"array": json.loads(raw.strip(chr(96)))}
        elif section == "B" and line.startswith("- **"):
            cell = line.split("**")[1]
            ident = "C" + str(1 + sum(r["group"] == "B" for r in found.values()))
            old, evidence = line.split(" vs ", 1)
            symbol = old.split(chr(96))[1]
            expected = {"array": json.loads(symbol)} if symbol.startswith("[") else {"lead": symbol}
        else:
            continue
        if cell in found or not re.fullmatch("[甲乙丙丁戊己庚辛壬癸]-[子丑寅卯辰巳午未申酉戌亥]", cell):
            raise ValueError(f"重复或错误的笔记格位，第 {line_no} 行")
        found[cell] = dict(id=ident, group=section, cell=cell, line=line_no,
                           evidence=evidence, expected=expected)
    if {x["id"] for x in found.values()} != ({"E" + str(i) for i in range(1, 7)} |
                                               {"C" + str(i) for i in range(1, 6)}):
        raise ValueError("笔记 §15 条目结构已变，请复核提取范围")
    return found.values()


def _validate(table):
    meta = table["meta"]
    if (meta["ganOrder"] != list(STEMS) or meta["monthBranchOrder"] != list(MONTHS)
            or meta["monthBranchToNumber"] != dict(zip(MONTHS, range(1, 13)))):
        raise ValueError("天干或月支元数据不一致")
    if set(table["data"]) != set(STEMS):
        raise ValueError("日干必须完整且唯一")
    for day, row in table["data"].items():
        if set(row) != set(MONTHS):
            raise ValueError("月支不完整：" + day)
        for month, cell in row.items():
            if (not isinstance(cell, list) or not cell or
                    not all(isinstance(x, str) and len(x) == 1 and x in STEMS for x in cell)
                    or len(set(cell)) != len(cell)):
                raise ValueError(f"期待无重复的天干数组：{day}-{month}")


def audit(table, note):
    """Compare the actual arrays to each independent finding in §15 A and B."""
    _validate(table)
    rows = []
    for finding in _note_entries(note):
        key = finding["cell"]
        day, month = key.split("-")
        before = list(table["data"][day][month])
        ref = finding["expected"]
        same = before == ref["array"] if "array" in ref else before[0] == ref["lead"]
        proposal = _proposal(key)
        missing = list(dict.fromkeys(x for r in proposal for x in r["stems"] if x not in before))
        priority_conflicts = []
        for r in proposal:
            ordered = r["stems"]
            if r["role"] in ("priority", "precedence") and all(x in before for x in ordered):
                if [x for x in before if x in ordered] != ordered:
                    priority_conflicts.append(ordered)
        # §15B comparisons apply to simple arrays. A new schema with structured
        # rules must be reviewed explicitly rather than silently counted.
        conflict = bool(missing or priority_conflicts or finding["group"] == "B")
        confirmed = same and conflict
        rows.append({
            **finding, "path": f"/data/{day}/{month}", "before": before,
            "status": "reproduced" if confirmed else "review_changed_input",
            "missing_candidates": missing, "ordering_conflicts": priority_conflicts,
            "conditional_schema_required": any(r["when"] != "always" for r in proposal),
            "proposed_rules": proposal, "half_month": None,
            "retained_pending_review": ["丙"] if key == "甲-丑" else [],
        })
    counts = {g: sum(r["group"] == g and r["status"] == "reproduced" for r in rows)
              for g in ("A", "B")}
    return {"schema": "qiongtong-review-v1", "source_version": table["meta"]["version"],
            "inputs": [NOTE_PATH, TABLE_PATH], "proposal_only": True,
            "validated_cells": sum(len(row) for row in table["data"].values()),
            "reviewed_findings": len(rows), "reproduced": counts, "rows": rows}


ROLE = {"priority": "顺序", "precedence": "先后", "support": "辅助", "fallback": "替补",
        "only_if": "限用", "lead": "首选", "rescue": "解", "require": "要求",
        "use": "宜用", "control": "制"}


def _describe(rule):
    if rule["role"] == "only_if":
        return "仅在" + rule["when"] + "时考虑" + "".join(rule["stems"])
    when = "" if rule["when"] == "always" else rule["when"] + "时"
    sep = "→" if rule["role"] in ("priority", "precedence") else "、"
    detail = rule.get("condition", "") or rule.get("scope", "")
    action = ROLE[rule["role"]] + sep.join(rule["stems"])
    if rule.get("target"):
        action = "".join(rule["stems"]) + ROLE[rule["role"]] + rule["target"]
    return when + action + ("（" + detail + "）" if detail else "")


def render(result):
    counts = result["reproduced"]
    lines = [
        "# 穷通宝鉴调候表复核",
        "",
        f"原表版本 {result['source_version']}。结构校验覆盖 {result['validated_cells']} 格。"
        f"针对 DeepSeek 研习笔记 §15 的 {result['reviewed_findings']} 条记录，"
        f"复现 A 类错漏 {counts['A']} 处、B 类条件缺失 {counts['B']} 处。",
        "",
        "A 类按原表次序和缺项复核，B 类核对数组能否表达原条件。"
        "甲戌在笔记中只记首选，表内其余候选由程序现读。"
        "此报告核对笔记与表格，未独立校勘原典。其余格只做结构检查。",
        "",
        "| 编号 | 格 | 实际数组 | 建议规则 | 笔记行号 | 结果 |",
        "|---|---|---|---|---:|---|",
    ]
    for r in result["rows"]:
        status = "复现" if r["status"] == "reproduced" else "原值有变，需复核"
        lines.append(f"| {r['id']} | {r['cell']} | {'、'.join(r['before'])} | "
                     f"{'。'.join(map(_describe, r['proposed_rules']))} | {r['line']} | {status} |")
    lines += [
        "",
        "甲丑原表第三位丙没有充分依据可删，保留待校。乙戌的甲与乙酉的壬各有适用条件。"
        "不能把辅助、承接与替补全部排成无条件的单一列表。上下半月未给出时保留空值。",
        "",
        "§15 C 的提要异序项不计入。所有变动仅供复核，见[修订提案](../data/qiongtong_patch_proposal.json)。",
        "",
        "## 复核输入",
        "",
    ]
    lines.extend(f"- {p}（SHA-256 {h}）" for p, h in result.get("sha256", {}).items())
    return "\n".join(lines) + "\n"


def _unique(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError("输入存在重复 JSON 键：" + k)
        d[k] = v
    return d


def read_report(books):
    inputs = {path: (Path(books) / path).read_bytes() for path in (TABLE_PATH, NOTE_PATH)}
    result = audit(json.loads(inputs[TABLE_PATH], object_pairs_hook=_unique),
                   inputs[NOTE_PATH].decode("utf-8"))
    result["sha256"] = {p: sha256(b).hexdigest() for p, b in inputs.items()}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--books", type=Path, default=BOOKS)
    args = parser.parse_args()
    result = read_report(args.books)
    for name, content in [
        ("data/qiongtong_patch_proposal.json", json.dumps(result, ensure_ascii=False, indent=2) + "\n"),
        ("reports/qiongtong_errata_report.md", render(result)),
    ]:
        dest = HERE / name
        if dest.resolve() != dest or dest.resolve() in {
                (args.books / p).resolve() for p in (TABLE_PATH, NOTE_PATH)}:
            raise ValueError("拒绝向原表或链接目标写入")
        dest.parent.mkdir(exist_ok=True)
        dest.write_text(content, encoding="utf-8")
    print(result["reproduced"])


if __name__ == "__main__":
    main()
