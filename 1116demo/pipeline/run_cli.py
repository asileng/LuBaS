"""CLI：单独测试分析管线，不碰服务器/音频。

    python -m pipeline.run_cli --role OG1 --side gov --speech-type 立论 \
        --motion "Should we privatize prisons" --file og1.txt --out og1_am12.json

默认走 am12（12 步）；`--legacy` 退回 fast-v1。
输出不含任何分数。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import llm
from .am12 import analyze_speech as analyze_speech_am12
from .am12 import prompts as am
from .am12.schema import forbidden_keys, validate_result


def _summary(result: dict) -> str:
    structure = result.get("structure", {})
    graph = structure.get("step10_argumentative_graph", {}) or {}
    lines = [
        f"speaker={result.get('speaker')} side={result.get('side')} speech_type={result.get('speech_type')}",
        f"degraded={result.get('degraded')} steps_ok={result.get('meta', {}).get('steps_ok')} "
        f"steps_failed={result.get('meta', {}).get('steps_failed')}",
        f"components={len(structure.get('step1_argumentative_components', []))} "
        f"nodes={len(graph.get('nodes', []))} edges={len(graph.get('edges', []))} "
        f"implicit={len(structure.get('step8_implicit_premises', []))} "
        f"roles={len((structure.get('roles') or {}).get('claims', []))}c/"
        f"{len((structure.get('roles') or {}).get('mechanisms', []))}m/"
        f"{len((structure.get('roles') or {}).get('impacts', []))}i",
        f"prompt_version={result.get('meta', {}).get('prompt_version')} "
        f"llm_calls={result.get('meta', {}).get('llm_calls')} "
        f"elapsed={result.get('meta', {}).get('elapsed_sec')}s "
        f"cache_hit={result.get('meta', {}).get('cache_hit')}",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="BP 论证分析管线（am12 12 步）")
    ap.add_argument("--file", required=True, help="发言全文（txt）")
    ap.add_argument("--role", default="OG1", help="OG1/OO1/OG2/OO2/CG1/CO1/CG2/CO2")
    ap.add_argument("--side", required=True, help="gov / opp（必须显式给出，不从 role 推断）")
    ap.add_argument("--speech-type", required=True, help="立论 / rebuttal / extension / 总结 …")
    ap.add_argument("--motion", required=True, help="辩题")
    ap.add_argument("--out", help="结果 JSON 输出路径")
    ap.add_argument("--model", help="覆盖模型，默认 deepseek-chat")
    ap.add_argument("--no-cache", action="store_true", help="不用磁盘缓存")
    ap.add_argument("--legacy", action="store_true", help="退回 fast-v1（旧 6 步）")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    text = Path(args.file).read_text(encoding="utf-8").strip()
    if not text:
        print("空文件", file=sys.stderr)
        return 2

    def progress(step: str, msg: str) -> None:
        if not args.quiet:
            print(f"[{step:>12}] {msg}", file=sys.stderr, flush=True)

    print(json.dumps(llm.health(), ensure_ascii=False), file=sys.stderr)

    try:
        if args.legacy:
            from . import analyze_speech as legacy

            result = legacy(
                text, args.role, args.motion, progress=progress, model=args.model
            )
        else:
            print(f"prompt_version={am.PROMPT_VERSION} source={am.SOURCE_PATH}", file=sys.stderr)
            result = analyze_speech_am12(
                text,
                args.role,
                args.side,
                args.speech_type,
                args.motion,
                progress=progress,
                model=args.model,
                use_cache=not args.no_cache,
            )
    except (llm.LLMError, ValueError) as exc:
        print(f"❌ {exc}", file=sys.stderr)
        return 1

    if args.out:
        Path(args.out).write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        if not args.quiet:
            print(f"已写入 {args.out}", file=sys.stderr)

    if args.legacy:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    print("\n" + "=" * 60)
    print(_summary(result))
    print("=" * 60)
    bad = forbidden_keys(result)
    if bad:
        print(f"⚠ 出现禁止字段：{bad}", file=sys.stderr)
    errors = validate_result(result, source_text=text)
    if errors:
        print("⚠ 契约校验：", file=sys.stderr)
        for item in errors:
            print(f"  - {item}", file=sys.stderr)
    else:
        print("契约校验：通过（无环、id 连续、无分数字段）", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
