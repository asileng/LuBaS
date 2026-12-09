"""am12 离线自检：不联网，用假 LLM 验证编排不变量。

    cd 1116demo && ../.venv/bin/python -m pipeline.am12.selftest

覆盖：id 重编号、BFS 不重复、step10 去环、step11 回退、单步失败隔离、
缓存命中零调用、无分数字段。
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

from .. import llm
from . import runner, schema

TEXT = (
    "Prisons are overcrowded and prisoners cannot get the services they need. "
    "We propose a contract model where private companies run prisons under short "
    "contracts, so competition forces them to improve services. Better services "
    "give prisoners skills and reduce recidivism, which makes communities safer."
) * 3

MOTION = "Should we privatize prisons?"

FAIL_STEP8 = {"on": False}
STEP11_MODE = {"mode": "valid"}
CALLS = {"n": 0}


def _fake(prompt: str, **kwargs):
    CALLS["n"] += 1

    if "extract all argumentative components" in prompt:
        data = [
            {"id": 3, "text": "Prisons are overcrowded", "role": "premise", "explicit": True},
            {"id": 7, "text": "Short contracts create competition", "role": "premise", "explicit": True},
            {"id": 9, "text": "Prisoners gain skills", "role": "premise", "explicit": True},
            {"id": 12, "text": "Private prisons should replace public prisons", "role": "major_claim", "explicit": True},
            {"id": 15, "text": "Government can enforce standards", "role": "premise", "explicit": False},
            {"id": 18, "text": "An unrelated aside about budgets", "role": "other", "explicit": True},
        ]
        return data, json.dumps(data)

    if "should be MERGED" in prompt:
        data = []
        return data, json.dumps(data)

    if "Rewrite each component" in prompt:
        # 故意只返回一部分，测试缺失条目的回退
        data = [{"id": 1, "original": "Prisons are overcrowded", "rewritten": "Public prisons are overcrowded."}]
        return data, json.dumps(data)

    if "MAIN CONCLUSION" in prompt:
        data = {"main_conclusion_id": 4, "explanation": "id 12 → 4"}
        return data, json.dumps(data)

    if "TARGET CONCLUSION" in prompt:
        if "Target conclusion (ID 4)" in prompt:
            data = {"target_id": 4, "supports": [{"id": 1}, {"id": 2}], "attacks": [{"id": 3}]}
        else:
            data = {"target_id": 0, "supports": [], "attacks": []}
        return data, json.dumps(data)

    if "NOT connected to the argument graph" in prompt:
        data = {"attachments": [], "merges": []}
        return data, json.dumps(data)

    if "LINKED or CONVERGENT" in prompt:
        data = []
        return data, json.dumps(data)

    if "IMPLICIT (unstated) premises" in prompt:
        if FAIL_STEP8["on"]:
            raise llm.LLMError("fake step8 failure")
        data = [{"text": "Competition actually disciplines private providers", "role": "implicit_premise", "justification": "bridge"}]
        return data, json.dumps(data)

    if "REBUTTAL or an UNDERCUT" in prompt:
        data = {"type": "rebuttal", "explanation": "fake"}
        return data, json.dumps(data)

    if "argumentative graph as a DAG" in prompt:
        nodes = [
            {"id": 1, "text": "Prisons are overcrowded", "type": "premise"},
            {"id": 2, "text": "Short contracts create competition", "type": "premise"},
            {"id": 3, "text": "Prisoners gain skills", "type": "premise"},
            {"id": 4, "text": "Private prisons should replace public prisons", "type": "conclusion"},
            {"id": 5, "text": "Government can enforce standards", "type": "premise"},
            {"id": 6, "text": "An unrelated aside about budgets", "type": "premise"},
            {"id": 7, "text": "Competition actually disciplines private providers", "type": "implicit_premise"},
        ]
        edges = [
            {"from": 1, "to": 4, "relation": "support"},
            {"from": 2, "to": 4, "relation": "support"},
            {"from": 3, "to": 4, "relation": "attack"},
            {"from": 6, "to": 4, "relation": "support"},
            {"from": 7, "to": 4, "relation": "support"},
            {"from": 1, "to": 2, "relation": "support"},   # 制造冗余，供 step11 删除
            {"from": 4, "to": 1, "relation": "support"},   # 制造环，必须被丢弃
        ]
        data = {"nodes": nodes, "edges": edges}
        return data, json.dumps(data)

    if "transitive reduction" in prompt:
        if STEP11_MODE["mode"] == "invalid":
            data = {
                "reduced_edges": [
                    {"from": 1, "to": 2, "relation": "support"},
                    {"from": 3, "to": 4, "relation": "attack"},
                    {"from": 6, "to": 4, "relation": "support"},
                    {"from": 7, "to": 4, "relation": "support"},
                ],
                "removed_edges": [
                    {"from": 1, "to": 4, "reason": "fake"},
                    {"from": 2, "to": 4, "reason": "fake"},
                ],
            }
        else:
            data = {
                "reduced_edges": [
                    {"from": 1, "to": 2, "relation": "support"},
                    {"from": 2, "to": 4, "relation": "support"},
                    {"from": 3, "to": 4, "relation": "attack"},
                    {"from": 6, "to": 4, "relation": "support"},
                    {"from": 7, "to": 4, "relation": "support"},
                ],
                "removed_edges": [{"from": 1, "to": 4, "reason": "indirect path 1->2->4"}],
            }
        return data, json.dumps(data)

    if "diagram rendering" in prompt:
        data = {
            "diagram_nodes": [
                {"id": 1, "label": "a", "color": "black"},
                {"id": 2, "label": "b", "color": "black"},
                {"id": 3, "label": "c", "color": "black"},
                {"id": 4, "label": "d", "color": "blue"},
                {"id": 5, "label": "e", "color": "black"},
                {"id": 6, "label": "f", "color": "black"},
                {"id": 7, "label": "g", "color": "gray"},
            ],
            "diagram_edges": [
                {"from": 1, "to": 2, "color": "black", "style": "solid"},
                {"from": 2, "to": 4, "color": "black", "style": "solid"},
                {"from": 3, "to": 4, "color": "red", "style": "solid"},
                {"from": 6, "to": 4, "color": "black", "style": "solid"},
                {"from": 7, "to": 4, "color": "black", "style": "solid"},
            ],
            "legend": {"blue_node": "main conclusion"},
        }
        return data, json.dumps(data)

    if "论点链" in prompt:
        data = {
            "position": {"id": 4, "text": "Private prisons should replace public prisons"},
            "claims": [
                {"id": 1, "text": "Prisons are overcrowded", "claim_line": "效率", "gap_note": ""}
            ],
            "mechanisms": [
                {"id": 2, "text": "Short contracts create competition", "claim_line": "效率"}
            ],
            "impacts": [
                {
                    "id": 3,
                    "text": "Prisoners gain skills",
                    "claim_line": "效率",
                    "stakeholder": "囚犯",
                    "evidence_from_original": "prisoners gain skills",
                }
            ],
            "chains": [{"claim_line": "效率", "path": [1, 2, 3, 4], "complete": True}],
            "structural_notes": [],
        }
        return data, json.dumps(data)

    raise AssertionError(f"未归类的 prompt：{prompt[:120]}")


def _check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"  ok  {message}")


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="am12-selftest-"))
    original_cache = runner.CACHE_DIR
    original_raw = llm.chat_json_raw
    runner.CACHE_DIR = tmp
    llm.chat_json_raw = _fake  # type: ignore[assignment]
    try:
        print("1) 正常路径 + id 重编号")
        CALLS["n"] = 0
        result = runner.analyze_speech(TEXT, "OG1", "gov", "立论", MOTION, use_cache=False)
        schema.assert_valid_result(result, source_text=TEXT)
        ids = [item["id"] for item in result["structure"]["step1_argumentative_components"]]
        _check(ids == [1, 2, 3, 4, 5, 6], f"step1 id 重编号为 1..N：{ids}")
        _check(result["structure"]["step4_conclusion_identification"]["main_conclusion_id"] == 4, "旧 id 12 映射到新 id 4")
        _check(result["meta"]["prompt_version"] and len(result["meta"]["prompt_version"]) == 8, "prompt_version 是 8 位")
        _check(schema.forbidden_keys(result) == [], "无分数字段")
        _check(result["degraded"] is False, "正常路径 degraded=false")
        print(f"     llm_calls={result['meta']['llm_calls']}")

        print("2) step10 环边被丢弃")
        graph = result["structure"]["step10_argumentative_graph"]
        _check(schema.is_acyclic(graph["nodes"], graph["edges"]), "最终 step10 图无环")
        _check(not any(e["from"] == 4 and e["to"] == 1 for e in graph["edges"]), "4->1 环边未进入最终图")

        print("3) step11 合法结果被采用")
        s11 = result["structure"]["step11_transitive_reduction"]
        _check(
            any(e["from"] == 1 and e["to"] == 4 for e in s11["removed_edges"]),
            "step11 删除了冗余边 1->4",
        )

        print("4) step11 不合法时回退确定性规约")
        STEP11_MODE["mode"] = "invalid"
        bad11 = runner.analyze_speech(TEXT, "OG1", "gov", "立论", MOTION, use_cache=False)
        _check(11 in bad11["meta"]["steps_failed"], "step11 失败被记录")
        bad_edges = bad11["structure"]["step11_transitive_reduction"]["reduced_edges"]
        _check(
            any(e["from"] == 2 and e["to"] == 4 for e in bad_edges),
            "回退结果保留了 2->4（可达性不变）",
        )
        schema.assert_valid_result(bad11, source_text=TEXT)
        STEP11_MODE["mode"] = "valid"

        print("5) step8 失败隔离")
        FAIL_STEP8["on"] = True
        degraded = runner.analyze_speech(TEXT, "OG1", "gov", "立论", MOTION, use_cache=False)
        _check(degraded["degraded"] is True, "degraded=true")
        _check(8 in degraded["meta"]["steps_failed"], "steps_failed 含 8")
        _check(10 in degraded["meta"]["steps_ok"], "step10 仍然完成")
        _check(
            len(degraded["structure"]["step10_argumentative_graph"]["nodes"]) >= 5,
            "step8 挂了图仍有节点",
        )
        schema.assert_valid_result(degraded, source_text=TEXT)
        FAIL_STEP8["on"] = False

        print("6) 缓存命中零 LLM 调用")
        unique = TEXT + " cache-probe"
        first = runner.analyze_speech(unique, "OG1", "gov", "立论", MOTION)
        calls_after_first = CALLS["n"]
        _check(first["degraded"] is False, "首次结果非降级，允许写入缓存")
        second = runner.analyze_speech(unique, "OG1", "gov", "立论", MOTION)
        _check(CALLS["n"] == calls_after_first, "第二次没有新增 LLM 调用")
        _check(second["meta"]["cache_hit"] is True, "第二次 cache_hit=true")

        print("7) side / speech_type 必须显式传入")
        for kwargs in ({"side": ""}, {"speech_type": ""}):
            try:
                runner.analyze_speech(TEXT, "OG1", kwargs.get("side", "gov"), kwargs.get("speech_type", "立论"), MOTION, use_cache=False)
            except ValueError:
                pass
            else:
                raise AssertionError(f"应当拒绝：{kwargs}")
        _check(True, "空 side / speech_type 被拒绝")

        print("8) 同一份 role 不会推断 side")
        wrong = runner.analyze_speech(TEXT, "CG1", "opp", "extension", MOTION, use_cache=False)
        _check(wrong["side"] == "opp", "传入 opp 就记 opp，不从 CG1 推断")

        print("9) 确定性预合并（子句重复）")
        comps = [
            {"id": 1, "role": "claim", "text": "There are other ways war can meet the bars to justify war or intervention, and it is far worse to argue war on the basis of sacrifice."},
            {"id": 2, "role": "claim", "text": "It is far worse to argue war on the basis of sacrifice."},
            {"id": 3, "role": "premise", "text": "The current public prison system is overcrowded and prisoners cannot get services, therefore we need reform immediately."},
            {"id": 4, "role": "premise", "text": "The current public prison system is overcrowded and prisoners cannot get services."},
            {"id": 5, "role": "premise", "text": "Sacrifice changes that metric, making it a shortcut and a harder way for people to try and get that metric."},
            {"id": 6, "role": "premise", "text": "Sacrifice changes that metric."},
        ]
        merges, alias = runner._deterministic_premerge(comps)
        _check(alias == {2: 1}, f"子句 2 合并进 1；其余不动：{alias}")
        _check(merges[0]["source"] == "deterministic", "合并来源标记为 deterministic")
        _check(
            comps[0]["text"].endswith("basis of sacrifice."),
            "代表节点保留最长文本",
        )

        print("10) 赛制配置（bp8 / bp4）")
        from .format import load_format
        from . import interactions as b6

        bp4 = load_format("bp4")
        _check(bp4.roles == ["OG1", "OO1", "OG2", "OO2"], f"bp4 席位：{bp4.roles}")
        _check(bp4.bench_order == ("og", "oo"), "bp4 只有两个 bench")
        _check(b6._expand_order(["OO", "OG"], bp4) == ["OO1", "OO2", "OG1", "OG2"], "bp4 支持按 bench 排序")
        _check(b6._normalize_type("OG2", "OG1", "extension", bp4) == "extension", "bp4 同 bench 同方 = extension")
        _check(b6._normalize_type("OO1", "OG1", "clash", bp4) == "clash", "bp4 不同 side = clash")
        bp8 = load_format("bp8")
        _check(b6._normalize_type("CG1", "OG1", "extension", bp8) == "cross_extension", "bp8 CG→OG = cross_extension")
        _check(b6._normalize_type("CG2", "CG1", "extension", bp8) == "extension", "bp8 CG2→CG1 = extension")

        print("11) ASR 明显错误修正")
        from .asr_fixes import clean_text

        cleaned, fixes = clean_text("sacrifice is paid out to our Cuban history and Macavellian leadership")
        _check("our human history" in cleaned, "Cuban history → human history")
        _check("Machiavellian" in cleaned, "Macavellian → Machiavellian")
        _check(len(fixes) == 2, f"修正留痕 {len(fixes)} 条")
        _check(clean_text("nothing to fix")[1] == [], "没有命中时不产生记录")

        print("\n全部自检通过")
        return 0
    finally:
        llm.chat_json_raw = original_raw  # type: ignore[assignment]
        runner.CACHE_DIR = original_cache
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
