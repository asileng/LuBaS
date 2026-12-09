"""Prompt 单一来源：直接加载 argument-mining-pipeline/argument_mining.py。

不拷贝、不改写 prompt 文本。`PROMPT_VERSION` 取源文件哈希，用来判断
两次分析是否用了同一版 prompt。
"""

from __future__ import annotations

import hashlib
import importlib.util
import os
from pathlib import Path
from types import ModuleType

_CANDIDATES = (
    os.environ.get("AM12_PROMPT_FILE", ""),
    str(Path(__file__).resolve().parents[3] / "argument-mining-pipeline" / "argument_mining.py"),
    str(Path(__file__).resolve().parents[2] / "argument-mining-pipeline" / "argument_mining.py"),
    "/opt/LuBP/argument-mining-pipeline/argument_mining.py",
    "/opt/1116demo/argument-mining-pipeline/argument_mining.py",
    "/opt/1116demo-am12/argument-mining-pipeline/argument_mining.py",
)


def _resolve() -> Path:
    for candidate in _CANDIDATES:
        if not candidate:
            continue
        path = Path(candidate)
        if path.is_file():
            return path
    looked = "\n".join(f"  - {c}" for c in _CANDIDATES if c)
    raise FileNotFoundError(
        "找不到 canonical prompt 源文件 argument_mining.py。"
        "设置 AM12_PROMPT_FILE 指向它。已查找：\n" + looked
    )


def _load(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("am12_canonical_prompts", path)
    if spec is None or spec.loader is None:  # pragma: no cover
        raise ImportError(f"无法加载 prompt 源文件：{path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SOURCE_PATH = _resolve()
_SOURCE_BYTES = SOURCE_PATH.read_bytes()
PROMPT_VERSION = hashlib.sha256(_SOURCE_BYTES).hexdigest()[:8]

_prompts = _load(SOURCE_PATH)

# 12 步 + 工具函数，全部转发；调用方只依赖这里。
step1_extract_components = _prompts.step1_extract_components
step2_merge_components = _prompts.step2_merge_components
step3_rewrite_components = _prompts.step3_rewrite_components
step4_identify_conclusion = _prompts.step4_identify_conclusion
step5_identify_premises = _prompts.step5_identify_premises
step6_attach_unvisited = _prompts.step6_attach_unvisited
step7_classify_premises = _prompts.step7_classify_premises
step8_find_implicit_premises = _prompts.step8_find_implicit_premises
step9_classify_attack = _prompts.step9_classify_attack
step10_build_graph = _prompts.step10_build_graph
step11_transitive_reduction = _prompts.step11_transitive_reduction
step12_generate_diagram_description = _prompts.step12_generate_diagram_description
parse_json = _prompts.parse_json
components_to_json = _prompts.components_to_json
relations_to_json = _prompts.relations_to_json
get_prompt = _prompts.get_prompt
STEPS = _prompts.STEPS

__all__ = [
    "SOURCE_PATH",
    "PROMPT_VERSION",
    "STEPS",
    "parse_json",
    "components_to_json",
    "relations_to_json",
    "get_prompt",
    "step1_extract_components",
    "step2_merge_components",
    "step3_rewrite_components",
    "step4_identify_conclusion",
    "step5_identify_premises",
    "step6_attach_unvisited",
    "step7_classify_premises",
    "step8_find_implicit_premises",
    "step9_classify_attack",
    "step10_build_graph",
    "step11_transitive_reduction",
    "step12_generate_diagram_description",
]
