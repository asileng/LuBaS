"""真实八席素材：把 ABP 2023 总决赛转写切成 8 段。

来源：report-writing/experiments/transcription-result.txt
（Whisper base，653 段，159,661 字符；不是构造数据）

切分依据是主席的过渡语，例如
    "I would now like to invite the deputy prime minister."
发言人映射：
    Prime Minister -> OG1      Leader of Opposition -> OO1
    Deputy Prime Minister -> OG2   Deputy Leader of Opposition -> OO2
    Government Member -> CG1   Opposition Member -> CO1
    Government Whip -> CG2     Opposition Whip -> CO2

用法：
    python -m pipeline.am12.fixtures --write /tmp/debate8.json
    python -m pipeline.am12.fixtures --list
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

_SOURCES = (
    Path(__file__).resolve().parents[3] / "report-writing" / "experiments" / "transcription-result.txt",
    Path(__file__).resolve().parents[2] / "data" / "transcription-result.txt",
    Path("/opt/1116demo-am12/data/transcription-result.txt"),
)
SOURCE = next((path for path in _SOURCES if path.is_file()), _SOURCES[0])

MOTION = (
    "This house regrets the emphasis on sacrificing when determining the moral "
    "value of actions."
)

_SEGMENT = re.compile(r"^\[([0-9.]+) -> ([0-9.]+)\]\s+(.*)$")

# 顺序即发言顺序。pattern 命中主席过渡语所在段。
SEATS = [
    ("OG1", "Prime Minister", "gov", "立论", r"invite the prime minister"),
    ("OO1", "Leader of Opposition", "opp", "立论", r"invite the leader of the opposition"),
    ("OG2", "Deputy Prime Minister", "gov", "反驳", r"invite the deputy prime minister"),
    ("OO2", "Deputy Leader of Opposition", "opp", "反驳", r"invite the deputy leader of the opposition"),
    ("CG1", "Government Member", "gov", "extension", r"invite government member"),
    ("CO1", "Opposition Member", "opp", "extension", r"invite opposition member"),
    ("CG2", "Government Whip", "gov", "extension", r"invite government whip"),
    ("CO2", "Opposition Whip", "opp", "总结", r"invite opposition whip"),
]


def parse_segments(path: Path = SOURCE) -> list[dict]:
    segments: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        match = _SEGMENT.match(line.strip())
        if not match:
            continue
        segments.append(
            {
                "start": float(match.group(1)),
                "end": float(match.group(2)),
                "text": match.group(3).strip(),
            }
        )
    if not segments:
        raise ValueError(f"没有解析到任何段落：{path}")
    return segments


def _find_start(segments: list[dict], pattern: str, after: int) -> int:
    """返回该席位第一段的下标；过渡语可能跨两段。"""
    regex = re.compile(pattern, re.I)
    for index in range(after, len(segments)):
        text = segments[index]["text"]
        if regex.search(text):
            return index + 1
        # 过渡语被切到下一段：本段以 invite 结尾，拼上下一段再匹配
        if re.search(r"invite\s*$", text, re.I) and index + 1 < len(segments):
            joined = text + " " + segments[index + 1]["text"]
            if regex.search(joined):
                return index + 2
    raise ValueError(f"找不到席位过渡语：{pattern}")


def load(path: Path = SOURCE) -> dict:
    segments = parse_segments(path)
    speakers: list[dict] = []
    cursor = 0
    for role, label, side, speech_type, pattern in SEATS:
        start = _find_start(segments, pattern, cursor)
        speakers.append(
            {
                "role": role,
                "label": label,
                "side": side,
                "speech_type": speech_type,
                "start_index": start,
                "_pattern": pattern,
            }
        )
        cursor = start

    for index, speaker in enumerate(speakers):
        end = speakers[index + 1]["start_index"] - 1 if index + 1 < len(speakers) else len(segments) - 1
        # 下一段的过渡语不属于当前发言人
        chunk = segments[speaker["start_index"] : end + 1]
        # 去掉尾部的主席过渡语（例如 "thank you government member ... I now invite"）
        while chunk and re.search(r"thank you .*invite|i now invite|i invite", chunk[-1]["text"], re.I):
            chunk = chunk[:-1]
        speaker["text"] = " ".join(item["text"] for item in chunk).strip()
        speaker["segment_count"] = len(chunk)
        speaker["start_sec"] = chunk[0]["start"] if chunk else None
        speaker["end_sec"] = chunk[-1]["end"] if chunk else None
        speaker.pop("_pattern", None)

    return {
        "motion": MOTION,
        "source": str(path),
        "asr_model": "base",
        "synthetic": False,
        "segments_total": len(segments),
        "speakers": speakers,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ABP 八席转写切分")
    parser.add_argument("--write", help="输出 fixture JSON 路径")
    parser.add_argument("--list", action="store_true", help="只打印席位概览")
    parser.add_argument("--source", default=str(SOURCE))
    args = parser.parse_args(argv)

    data = load(Path(args.source))

    if args.write:
        Path(args.write).write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"已写入 {args.write}")

    if args.list or not args.write:
        for speaker in data["speakers"]:
            print(
                f"{speaker['role']:<4} {speaker['label']:<28} "
                f"{speaker['speech_type']:<10} "
                f"segments={speaker['segment_count']:<4} "
                f"words={len(speaker['text'].split()):<5} "
                f"start={speaker['start_sec']}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
