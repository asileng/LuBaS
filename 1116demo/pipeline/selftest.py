"""离线自检：不发网络请求，验证编排 + 解析 + 字段完整性。

    python -m pipeline.selftest

用途：改 prompt/改字段后先跑这个，30 秒内知道有没有把管线改坏。
"""

from __future__ import annotations

import json

from . import analyze, llm

TEXT = (
    "Prisons are overcrowded and prisoners cannot get the services they need. "
    "We propose a contract model where private companies take over prisons but the "
    "government sets standards and checks welfare. Short contracts create competition, "
    "so companies that cut corners are replaced. This gives prisoners skills and "
    "reduces recidivism, which makes communities safer."
) * 2

COMPONENTS = [
    {"id": 1, "text": "Prisons are overcrowded", "role": "premise", "explicit": True},
    {"id": 2, "text": "Contract model", "role": "major_claim", "explicit": True},
    {"id": 3, "text": "Short contracts create competition", "role": "premise", "explicit": True},
    {"id": 4, "text": "Prisoners gain skills", "role": "premise", "explicit": False},
    {"id": 5, "text": "Communities are safer", "role": "premise", "explicit": True},
]

ROLES = {
    "position": {"id": 2, "text": "Contract model"},
    "claims": [{"id": 2, "text": "Contract model", "claim_line": "合同模型", "gap_note": ""}],
    "mechanisms": [{"id": 3, "text": "Short contracts create competition", "claim_line": "合同模型"}],
    "impacts": [{"id": 5, "text": "Communities are safer", "claim_line": "合同模型",
                 "stakeholder": "社区", "evidence_from_original": "communities safer"}],
    "chains": [{"claim_line": "合同模型", "path": [2, 3, 5], "complete": True}],
    "structural_notes": [],
}

FEEDBACK = {
    "one_liner": "合同机制说清了，但缺一条 impact 收尾。",
    "stance_check": "与席位一致",
    "strengths": ["用 short contracts 解释了竞争压力怎么落地"],
    "gaps": ["没有说明为什么竞争一定带来质量提升"],
    "suggestions": ["在 3 后面补一句 government can replace contractors"],
    "next_time": "每条链都说到谁受益",
}


def fake_chat_json(prompt: str, **kwargs):
    if "extract all argumentative components" in prompt:
        return {"arguments": COMPONENTS}
    if "MAIN CONCLUSION" in prompt:
        return {"main_conclusion_id": 2, "justification": "overarching"}
    if "TARGET CONCLUSION" in prompt:
        return {"relations": [
            {"source": 3, "target": 2, "relation": "support"},
            {"source": 4, "target": 3, "relation": "support"},
            {"source": 5, "target": 4, "relation": "support"},
        ]}
    if "IMPLICIT" in prompt:
        return {"implicit_premises": [
            {"text": "Private firms respond to contract incentives", "supports": 3, "why_needed": "bridge"},
            {"text": "Skills reduce reoffending", "supports": 5, "why_needed": "bridge"},
        ]}
    if "论证结构分析专家" in prompt:
        return ROLES
    if "BP 辩论教练" in prompt:
        return FEEDBACK
    raise AssertionError("未识别的 prompt：" + prompt[:80])


def main() -> int:
    original = llm.chat_json
    llm.chat_json = fake_chat_json  # type: ignore[assignment]
    try:
        result = analyze.analyze_speech(TEXT, "OG1", "Should we privatize prisons?")
    finally:
        llm.chat_json = original  # type: ignore[assignment]

    required = {
        "role", "stance", "motion", "stats", "components", "conclusion",
        "relations", "implicit_premises", "argument_roles", "feedback",
        "raw_steps", "meta",
    }
    missing = required - set(result)
    assert not missing, f"缺字段：{missing}"
    assert result["components"], "components 为空"
    assert len(result["relations"]) == 3, result["relations"]
    assert len(result["implicit_premises"]) == 2
    assert "scores" not in result["feedback"], "feedback 不应再包含分数"
    assert result["argument_roles"]["impact"][0]["stakeholder"] == "社区"
    json.dumps(result, ensure_ascii=False)  # 必须可序列化
    print("✅ 自检通过")
    print(json.dumps({
        "components": len(result["components"]),
        "relations": len(result["relations"]),
        "implicit": len(result["implicit_premises"]),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
