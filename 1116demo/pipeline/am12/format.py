"""赛制/席位配置。

单席分析不需要它；B6/B7 需要它来决定 side、bench、发言顺序和象限布局。

内置：
    bp8  OG1 OO1 OG2 OO2 CG1 CO1 CG2 CO2（BP 八席）
    bp4  OG1 OO1 OG2 OO2（四人、两 bench）

自定义：传 dict 或 JSON 文件路径。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Seat:
    role: str
    side: str
    bench: str
    label: str = ""


@dataclass(frozen=True)
class Format:
    name: str
    seats: tuple[Seat, ...]
    bench_order: tuple[str, ...]
    order: tuple[str, ...]

    @property
    def roles(self) -> list[str]:
        return [seat.role for seat in self.seats]

    @property
    def by_role(self) -> dict[str, Seat]:
        return {seat.role: seat for seat in self.seats}

    @property
    def benches(self) -> list[str]:
        return list(self.bench_order)

    def seat(self, role: str) -> Seat:
        try:
            return self.by_role[role]
        except KeyError as exc:
            raise ValueError(f"赛制 {self.name} 里没有席位 {role}") from exc

    def bench_rank(self, bench: str) -> int:
        try:
            return self.bench_order.index(bench)
        except ValueError as exc:
            raise ValueError(f"赛制 {self.name} 里没有 bench {bench}") from exc


BP8 = Format(
    name="bp8",
    seats=(
        Seat("OG1", "gov", "og", "Prime Minister"),
        Seat("OO1", "opp", "oo", "Leader of Opposition"),
        Seat("OG2", "gov", "og", "Deputy Prime Minister"),
        Seat("OO2", "opp", "oo", "Deputy Leader of Opposition"),
        Seat("CG1", "gov", "cg", "Government Member"),
        Seat("CO1", "opp", "co", "Opposition Member"),
        Seat("CG2", "gov", "cg", "Government Whip"),
        Seat("CO2", "opp", "co", "Opposition Whip"),
    ),
    bench_order=("og", "oo", "cg", "co"),
    order=("OG1", "OO1", "OG2", "OO2", "CG1", "CO1", "CG2", "CO2"),
)

BP4 = Format(
    name="bp4",
    seats=(
        Seat("OG1", "gov", "og", "Prime Minister"),
        Seat("OO1", "opp", "oo", "Leader of Opposition"),
        Seat("OG2", "gov", "og", "Deputy Prime Minister"),
        Seat("OO2", "opp", "oo", "Deputy Leader of Opposition"),
    ),
    bench_order=("og", "oo"),
    order=("OG1", "OO1", "OG2", "OO2"),
)

BUILTIN = {"bp8": BP8, "bp4": BP4}


def _from_dict(data: dict[str, Any]) -> Format:
    seats_raw = data.get("seats")
    if not isinstance(seats_raw, list) or not seats_raw:
        raise ValueError("format.seats 必须是非空列表")
    seats: list[Seat] = []
    for item in seats_raw:
        if not isinstance(item, dict):
            raise ValueError("format.seats 的每一项必须是对象")
        role = str(item.get("role", "")).strip()
        side = str(item.get("side", "")).strip().lower()
        bench = str(item.get("bench", "")).strip().lower()
        if not role or not bench:
            raise ValueError("format.seats 每项必须有 role 和 bench")
        if side not in ("gov", "opp"):
            raise ValueError(f"席位 {role} 的 side 必须是 gov/opp")
        seats.append(Seat(role, side, bench, str(item.get("label", ""))))

    bench_order = tuple(
        str(item).strip().lower()
        for item in (data.get("bench_order") or list(dict.fromkeys(seat.bench for seat in seats)))
    )
    if set(bench_order) != {seat.bench for seat in seats}:
        raise ValueError("bench_order 必须覆盖所有 bench，且不能多")
    order = tuple(str(item).strip() for item in (data.get("order") or [seat.role for seat in seats]))
    if sorted(order) != sorted(seat.role for seat in seats):
        raise ValueError("order 必须是所有席位的排列")
    return Format(
        name=str(data.get("name") or "custom"),
        seats=tuple(seats),
        bench_order=bench_order,
        order=order,
    )


def load_format(spec: Format | str | dict[str, Any] | None = None) -> Format:
    """None → bp8；"bp4"/"bp8" → 内置；dict → 自定义；其它字符串按 JSON 文件路径。"""
    if isinstance(spec, Format):
        return spec
    if spec is None:
        return BP8
    if isinstance(spec, dict):
        return _from_dict(spec)
    text = str(spec).strip()
    if text in BUILTIN:
        return BUILTIN[text]
    path = Path(text)
    if not path.is_file():
        raise ValueError(f"未知赛制 {spec!r}，也不是 JSON 文件")
    return _from_dict(json.loads(path.read_text(encoding="utf-8")))


__all__ = ["Seat", "Format", "BP4", "BP8", "BUILTIN", "load_format"]
