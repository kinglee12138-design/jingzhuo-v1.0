"""Regression checks on local source tables, finite geometry and synthetic graphs."""
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
import json
import os
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import config_versions as cv
import qiongtong_audit as qa
import xiang_shen_ablation as xs
import ziwei_satisfiability as zw


def data(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def test_hidden_stems_versions_are_distinct_and_complete():
    versions = list(cv.HiddenStemVersion)
    assert len(versions) == 3
    for version in versions:
        assert set(cv.HIDDEN_STEMS[version]) == set(cv.BRANCHES)
        for branch in cv.BRANCHES:
            symbols = cv.get_hidden_stems(branch, version)
            assert symbols and len(set(symbols)) == len(symbols)
            assert all(v is None or v in cv.STEMS for v in symbols)
    assert cv.get_hidden_stems("午") == ("丁", "己")
    assert cv.get_hidden_stems("午", "sanming_fenye") == ("丙", "丁")
    assert {"".join(cv.get_hidden_stems("戌", v)) for v in versions} == {"辛丁戊", "辛丁己", "辛丙戊"}


def test_phase_boundaries_and_uncertainty():
    for branch, phases in cv.SANMING_PHASES.items():
        assert sum(n for _, n in phases) == 30
        assert tuple(stem for stem, _ in phases) == tuple(dict.fromkeys(
            cv.sanming_commander(branch, d) for d in range(1, 31)))
    assert [cv.sanming_commander("午", i) for i in (1, 7, 8, 30)] == ["丙", "丙", "丁", "丁"]
    for b, phase in [("寅", "艮土"), ("申", "坤土")]:
        assert cv.sanming_commander(b, 5) == phase
        assert cv.get_hidden_stems(b, "sanming_fenye")[0] is None


def test_invalid_parameters_rejected():
    for branch in ("", "戊", "午未", None):
        with pytest.raises(ValueError):
            cv.get_hidden_stems(branch)
    with pytest.raises(ValueError):
        cv.get_hidden_stems("午", "guess")
    with pytest.raises(ValueError):
        cv.sanming_commander("午", 31)
    with pytest.raises(ValueError):
        cv.fire_bell("子", None, cv.ZW_PROJECT)
    with pytest.raises(ValueError):
        cv.ZwConfig("天梁")
    with pytest.raises(ValueError):
        cv.ZW_PROJECT.sihua("子")
    with pytest.raises(FrozenInstanceError):
        cv.ZW_PROJECT.ren_ke = "天府"
    with pytest.raises(TypeError):
        cv.ZW_BOOK.sihua_table["壬"] = ()


def test_ren_ke_switch_is_orthogonal():
    plain, hourly = cv.ZW_BOOK, cv.ZW_PROJECT
    assert plain.sihua("壬") == ("天梁", "紫微", "天府", "武曲")
    assert hourly.sihua("壬") == ("天梁", "紫微", "左辅", "武曲")
    assert all(plain.sihua(s) == hourly.sihua(s) for s in cv.STEMS if s != "壬")
    for y in cv.BRANCHES:
        assert cv.fire_bell(y, None, plain) == cv.fire_bell(y, "子", hourly)
        assert len({cv.fire_bell(y, h, plain) for h in cv.BRANCHES}) == 1
        assert len({cv.fire_bell(y, h, hourly) for h in cv.BRANCHES}) == 12
    assert cv.fire_bell("子", "申", hourly) == ("戌", "午")
    assert cv.fire_bell("子", "申", plain) == ("寅", "戌")


@pytest.fixture
def books():
    return Path(os.environ.get("V3_BOOKS", qa.BOOKS))


@pytest.fixture
def audit_inputs(books):
    table, note = books / qa.TABLE_PATH, books / qa.NOTE_PATH
    if table.is_file() or note.is_file() or "V3_BOOKS" in os.environ:
        return json.loads(table.read_bytes()), note.read_text(encoding="utf-8")
    # Portable tests for a copy without the notes. In this branch source
    # provenance is not tested. All checks still run against mutated inputs.
    ref = data("data/qiongtong_patch_proposal.json")
    table = {"meta": {"version": "synthetic", "ganOrder": list(cv.STEMS),
                      "monthBranchOrder": list(qa.MONTHS),
                      "monthBranchToNumber": dict(zip(qa.MONTHS, range(1, 13)))},
             "data": {d: {m: ["甲"] for m in qa.MONTHS} for d in cv.STEMS}}
    note = ["## 15. test", "### A."]
    for row in ref["rows"]:
        ident, key = row["id"], row["cell"]
        d, m = key.split("-")
        table["data"][d][m] = list(row["before"])
        value = row["expected"].get("lead") or json.dumps(row["expected"]["array"])
        quoted = chr(96) + value + chr(96)
        if ident == "C1":
            note.append("### B.")
        note.append(f"| {ident} | **{key}** | {quoted} | evidence | reason |"
                    if row["group"] == "A" else f"- **{key}** {quoted} vs evidence")
    return table, "\n".join(note)


def test_audit_snapshot_and_sources(books, audit_inputs):
    snapshot = data("data/qiongtong_patch_proposal.json")
    assert qa.render(snapshot) == (ROOT / "reports/qiongtong_errata_report.md").read_text(encoding="utf-8")
    table, note = audit_inputs
    if table["meta"]["version"] != "synthetic":
        assert qa.read_report(books) == snapshot
    before = deepcopy(table)
    result = qa.audit(table, note)
    assert result["proposal_only"] and table == before
    assert result["validated_cells"] == 120
    assert result["reproduced"] == {"A": 6, "B": 5}
    rows = {r["id"]: r for r in result["rows"]}
    assert len(rows) == 11
    assert rows["E1"]["ordering_conflicts"] == [["丁", "丙", "庚"]]
    assert rows["E2"]["retained_pending_review"] == ["丙"]
    assert rows["E4"]["missing_candidates"] == ["壬"]
    assert rows["E4"]["proposed_rules"][0]["when"] == "无癸"
    assert rows["C2"]["before"] == ["庚", "甲", "丁", "壬", "癸"]
    assert all(rows[f"C{i}"]["conditional_schema_required"] for i in range(1, 6))


def test_audit_reacts_to_changed_input(audit_inputs):
    table, note = audit_inputs
    table["data"]["甲"]["酉"] = ["丁", "丙", "庚"]
    table["data"]["甲"]["戌"] = ["甲", "庚"]
    result = qa.audit(table, note)
    assert result["reproduced"] == {"A": 5, "B": 4}
    changed = {r["id"] for r in result["rows"] if r["status"] == "review_changed_input"}
    assert changed == {"E1", "C2"}


def test_audit_rejects_partial_or_duplicate_sources(audit_inputs):
    table, note = audit_inputs
    with pytest.raises(ValueError):
        qa.audit(table, note.replace("## 15.", "## 16."))
    with pytest.raises(ValueError):
        qa._unique([("甲", 1), ("甲", 2)])
    table["data"]["甲"]["午"] = ["壬", "壬"]
    with pytest.raises(ValueError):
        qa.audit(table, note)
    del table["data"]["甲"]["午"]
    with pytest.raises(ValueError):
        qa.audit(table, note)


def test_known_geometry_and_control():
    p = zw.place_chart(0, 1, 1, 0)
    assert p["命宫"] == p["身宫"] == 2
    assert zw.bureau(0, 2) == 6
    assert cv.BRANCHES[p["紫微"]] == "酉"
    assert cv.BRANCHES[p["天府"]] == "未"
    assert len(zw.principal_stars(9)) == 14
    p = zw.place_chart(0, 8, 1, 8)
    assert (p["命宫"], p["文昌"], p["文曲"]) == (1, 2, 0)
    assert zw.evaluate(p)["昌曲夹命"]
    assert zw.flank(0, 11, 1)
    assert not zw.flank(0, 1, 1)


def test_invalid_nominal_charts():
    for args in ((60, 1, 1, 0), (0, 0, 1, 0), (0, 1, 31, 0), (0, 1, 1, 12)):
        with pytest.raises(ValueError):
            zw.place_chart(*args)


def test_hourly_switch_alone_changes_strict_match():
    for ren in ("天府", "左辅"):
        for hourly in (False, True):
            p = zw.place_chart(0, 5, 14, 8, cv.ZwConfig(ren, hourly))
            assert zw.evaluate(p)["贪火相逢"] is hourly
    assert {b for b, t, f in zip(cv.BRANCHES, zw.TAN_RANK, zw.FIRE_RANK)
            if t in "庙旺" and f in "庙旺"} == {"午", "戌"}


def test_replay_enumeration_and_all_witnesses():
    saved = data("reports/ziwei_sat_results.json")
    for version, config, count in (("book", cv.ZW_BOOK, 0), ("project", cv.ZW_PROJECT, 216)):
        result = zw.enumerate_patterns(config)
        assert result == saved[version]
        assert result["n"] == 60 * 12 * 30 * 12
        assert result["counts"]["贪火相逢"] == count
        assert len(result["unsat"]) == (6 if version == "book" else 5)
        assert all(result["counts"][c] > 0 for c in zw.CONTROLS)
        for rule, witness in result["witnesses"].items():
            p = zw.place_chart(*(witness[k] for k in ("year", "month", "day", "hour")), config=config)
            assert zw.evaluate(p)[rule]
            assert witness["positions"] == {s: cv.BRANCHES[i] for s, i in p.items()}
    assert zw.render(saved["book"], saved["project"]) == (ROOT / "reports/ziwei_sat_report.md").read_text(
        encoding="utf-8")


@pytest.mark.parametrize("day,role,goal,effect", [
    ("乙", "七煞", True, "必要"),
    ("甲", "正官", False, "妨碍"),
])
def test_same_combination_different_objective(day, role, goal, effect):
    model = xs.wu_gui_model(day)
    result = xs.ablate(model, "wu_gui")
    before, after = result["before"], result["after"]
    assert result["effect"] == effect
    assert before["nodes"] == after["nodes"]
    assert before["reached"] is goal and after["reached"] is not goal
    assert [a["active"] for a in before["chain"]] == [True, False, True]
    assert [a["active"] for a in after["chain"]] == [False, True, False]
    xin = next(n for n in before["nodes"] if n["id"] == "xin")
    assert (xin["mode"], xin["parent"], xin["role"]) == ("藏", "you", role)
    assert xs.ablate(xs.wu_gui_model(day, None), "wu_gui")["effect"] == "待定"


def test_alternatives_and_disabling_clash():
    assert xs.ablate(xs.clash_model(False), "xu_mao")["effect"] == "必要"
    assert xs.ablate(xs.clash_model(True), "xu_mao")["effect"] == "仍可达"
    assert xs.ablate(xs.clash_model(None), "xu_mao")["effect"] == "待定"
    g = xs.clash_model()
    g = replace(g, actions=(replace(g.actions[0], enabled=False), *g.actions[1:]))
    assert xs.ablate(g, "mao_you")["effect"] == "妨碍"


def test_same_branch_distinct_positions():
    g = xs.clash_model()
    other = xs.Node("mao2", "卯", "年", "支", "年")
    clash = xs.Action("second_clash", "冲", "mao2", "you")
    g = replace(g, nodes=g.nodes + (other,), actions=g.actions + (clash,))
    states = {a["id"]: a["active"] for a in xs.evaluate(g)["chain"]}
    assert states["mao_you"] is False and states["second_clash"] is True


def test_ablation_rejects_invalid_charts_and_cycles():
    g = xs.wu_gui_model("甲")
    with pytest.raises(ValueError):
        xs.Node("wu", "戌", "时", "透")
    with pytest.raises(ValueError):
        xs.ablate(g, "missing")
    with pytest.raises(ValueError):
        xs.evaluate(replace(g, nodes=g.nodes + (g.nodes[0],)))
    with pytest.raises(ValueError):
        xs.evaluate(replace(g, nodes=tuple(replace(n, glyph="壬") if n.id == "xin" else n for n in g.nodes)))
    with pytest.raises(ValueError):
        xs.evaluate(replace(g, actions=(replace(g.actions[0], blockers=("ding_xin",)), *g.actions[1:])))
    with pytest.raises(ValueError):
        xs.evaluate(replace(g, actions=(replace(g.actions[0], relation="冲"), *g.actions[1:])))


def test_proof_artifact_is_reproducible():
    assert json.loads(json.dumps(xs.examples())) == data("reports/xiang_shen_examples.json")
