"""A6 真实 HTTP 探针：审阅（保留/修改/删除）→ 发布 → 只给本席条目（无 quote）。

前置：ROOM_STATE_FILE 指向一个已有 transcript + items 的房间（由 run_a6_probe.sh 预置）。
"""

from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.request
from pathlib import Path

FAILS: list[str] = []
BASE = ""


def check(name: str, cond: bool, extra: str = "") -> None:
    print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  | {extra}" if extra else ""), flush=True)
    if not cond:
        FAILS.append(name)


def call(method: str, path: str, body: dict | None = None, expect: int = 200) -> tuple[int, dict]:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
            raw, code = res.read(), res.status
    except urllib.error.HTTPError as exc:
        raw, code = exc.read(), exc.code
    try:
        parsed = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        parsed = {"detail": raw.decode("utf-8", "replace")}
    if code != expect:
        check(f"{method} {path} -> {expect}", False, f"got {code}: {parsed}")
    return code, parsed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8019")
    parser.add_argument("--events-file", default="")
    args = parser.parse_args()
    global BASE
    BASE = args.base.rstrip("/")

    _, body = call("GET", "/api/current?view=host")
    turn = body["room"]["plan"][0]
    check("预置房间 ready", turn["status"] == "ready", turn["status"])
    check("预置 3 条 items", len(turn["items"]) == 3, str(len(turn["items"])))
    check("host 有 quote", all("quote" in i for i in turn["items"]))

    _, seat = call("GET", "/api/current?view=seat&seat=OG1&device_id=devA")
    check("发布前 seat 没有 items", seat["room"]["plan"][0]["items"] == [],
          str(seat["room"]["plan"][0]["items"]))

    code, _ = call("POST", "/api/turns/1/publish", expect=409)
    check("未审阅发布 409", code == 409)

    call("POST", "/api/turns/1/items/g1/review", {"action": "keep"})
    call("POST", "/api/turns/1/items/g2/review",
         {"action": "edit", "fix": "保留并加一句对比"})
    call("POST", "/api/turns/1/items/g3/review", {"action": "delete"})

    _, body = call("GET", "/api/current?view=host")
    turn = body["room"]["plan"][0]
    check("审阅后 reviewed", turn["status"] == "reviewed", turn["status"])
    check("删除 g3 后剩 2 条", len(turn["items"]) == 2,
          str([i["id"] for i in turn["items"]]))
    check("g2 fix 已改",
          any(i["id"] == "g2" and i["fix"] == "保留并加一句对比" for i in turn["items"]))

    call("POST", "/api/turns/1/publish")
    _, body = call("GET", "/api/current?view=host")
    turn = body["room"]["plan"][0]
    check("发布后 published", turn["status"] == "published", turn["status"])

    _, seat = call("GET", "/api/current?view=seat&seat=OG1&device_id=devA")
    items = seat["room"]["plan"][0]["items"]
    check("seat 看到 2 条已发布", len(items) == 2, str(items))
    check("seat 条目不含 quote", all("quote" not in i for i in items), str(items))
    check("seat 条目有 issue/fix",
          all("issue" in i and "fix" in i for i in items), str(items))
    check("seat 仍无 transcript",
          all("transcript" not in t for t in seat["room"]["plan"]))

    _, other = call("GET", "/api/current?view=seat&seat=OO1&device_id=devB")
    check("别的席位看不到这条", other["room"]["plan"][0]["items"] == [],
          str(other["room"]["plan"][0]["items"]))

    if args.events_file:
        events = [json.loads(x)["event"] for x in
                  Path(args.events_file).read_text(encoding="utf-8").splitlines() if x.strip()]
        for name in ("item_review", "publish"):
            check(f"events 有 {name}", name in events, str(events))

    if FAILS:
        print(f"\nFAILED {len(FAILS)}: {FAILS}")
        raise SystemExit(1)
    print("\nA6 PROBE ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
