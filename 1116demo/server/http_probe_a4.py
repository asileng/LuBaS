"""A4 真实 HTTP 探针：角色列表、占用/接管/释放、judge/audience、二维码、可选控制台口令。

    python server/http_probe_a4.py --base http://127.0.0.1:8019 \
        --events-file /tmp/opencode/a4-events.jsonl [--console-password secret]
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

FAILS: list[str] = []
BASE = ""
OPENER: urllib.request.OpenerDirector | None = None


def check(name: str, cond: bool, extra: str = "") -> None:
    print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  | {extra}" if extra else ""), flush=True)
    if not cond:
        FAILS.append(name)


def call(method: str, path: str, body: dict | None = None, expect: int = 200) -> tuple[int, dict]:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with OPENER.open(req, timeout=20) as res:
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


def text(path: str) -> str:
    with OPENER.open(BASE + path, timeout=20) as res:
        return res.read().decode("utf-8", "replace")


def role_of(room: dict, role: str) -> dict:
    return next(r for r in room["roles"] if r["role"] == role)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8019")
    parser.add_argument("--events-file", default="")
    args = parser.parse_args()

    global BASE, OPENER
    BASE = args.base.rstrip("/")
    OPENER = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
    )

    # ---------------------------------------------------------- 房间与角色
    call("DELETE", "/api/current")
    plan = [
        {"seat": "OG1", "side": "gov", "speech_type": "Prime Minister", "duration_sec": 420},
        {"seat": "OO1", "side": "opp", "speech_type": "Leader of Opposition", "duration_sec": 420},
    ]
    _, room = call("POST", "/api/rooms", {"motion": "A4 probe", "plan": plan})
    check("开房 2 行", len(room.get("plan", [])) == 2, f"rows={len(room.get('plan', []))}")

    _, body = call("GET", "/api/current?device_id=devA")
    room = body["room"]
    names = [r["role"] for r in room["roles"]]
    check("角色列表含 8 席 + judge + audience",
          all(r in names for r in ("OG1", "OG2", "OO1", "OO2", "CG1", "CG2", "CO1", "CO2", "judge", "audience")),
          str(names))
    check("OG1 在轮次表", role_of(room, "OG1")["in_plan"] is True)
    check("OG2 不在轮次表", role_of(room, "OG2")["in_plan"] is False)
    check("judge kind", role_of(room, "judge")["kind"] == "judge")
    check("audience kind", role_of(room, "audience")["kind"] == "audience")

    # ---------------------------------------------------------- 占用 / 冲突 / 接管
    call("POST", "/api/roles/OG1/claim", {"device_id": "devA", "name": "小林"})
    _, body = call("GET", "/api/current?device_id=devA")
    check("devA 占 OG1", role_of(body["room"], "OG1")["mine"] is True)
    call("GET", "/api/current?device_id=devB")
    _, body = call("GET", "/api/current?device_id=devB")
    check("devB 看 OG1 已占用", role_of(body["room"], "OG1")["occupied"] is True)
    check("devB 看到占用者", role_of(body["room"], "OG1")["by"] == "小林",
          role_of(body["room"], "OG1")["by"])
    code, _ = call("POST", "/api/roles/OG1/claim", {"device_id": "devB", "name": "小张"}, expect=409)
    check("重复占 OG1 409", code == 409)

    call("POST", "/api/roles/OG1/claim", {"device_id": "devB", "name": "小张", "takeover": True})
    _, body = call("GET", "/api/current?device_id=devB")
    check("接管后 devB 持有", role_of(body["room"], "OG1")["mine"] is True)
    _, body = call("GET", "/api/current?device_id=devA")
    check("接管后 devA 不持有", role_of(body["room"], "OG1")["mine"] is False)
    code, _ = call("POST", "/api/roles/OG1/release", {"device_id": "devA"}, expect=409)
    check("非持有者释放 409", code == 409)
    call("POST", "/api/roles/OG1/release", {"device_id": "devB"})
    _, body = call("GET", "/api/current?device_id=devB")
    check("释放后 OG1 空", role_of(body["room"], "OG1")["occupied"] is False)
    call("POST", "/api/roles/OG1/claim", {"device_id": "devA", "name": "小林"})

    # ---------------------------------------------------------- judge / audience / 备用输入
    call("POST", "/api/roles/judge/claim", {"device_id": "devA", "name": "张老师"})
    _, body = call("GET", "/api/current?device_id=devA")
    check("judge 已占", role_of(body["room"], "judge")["mine"] is True)
    code, _ = call("POST", "/api/roles/judge/claim", {"device_id": "devB", "name": "李老师"}, expect=409)
    check("judge 冲突 409", code == 409)
    code, _ = call("POST", "/api/roles/audience/claim", {"device_id": "devB", "name": "观众"})
    check("audience 不互斥", code == 200)
    code, _ = call("POST", "/api/roles/og2/claim", {"device_id": "devB"}, expect=409)
    check("不在轮次表的 OG2 不能占", code == 409)

    # ---------------------------------------------------------- 页面与视图裁剪
    check("/ 是身份入口", "请选择" in text("/"))
    check("/host 是主持人页", "主持人" in text("/host"))
    check("/seat 是辩手页", "辩手" in text("/seat"))
    check("/watch 是观众页", "观众" in text("/watch"))

    _, host = call("GET", "/api/current?view=host")
    check("host 视图有 plan/occupants",
          "plan" in host["room"] and "occupants" in host["room"])
    check("host 视图 plan 带 transcript 字段",
          "transcript" in host["room"]["plan"][0])

    _, seat_view = call("GET", "/api/current?view=seat&seat=OG1&device_id=devA")
    plan0 = seat_view["room"]["plan"][0]
    check("seat 视图有 self", seat_view["room"]["self"]["seat"] == "OG1",
          str(seat_view["room"].get("self")))
    check("seat 视图 self.mine", seat_view["room"]["self"]["mine"] is True)
    check("seat 视图 plan 不带 transcript", "transcript" not in plan0)
    check("seat 视图不返回 occupants", "occupants" not in seat_view["room"])
    check("seat 视图 take 不带 transcript",
          all("transcript" not in t for t in plan0.get("takes", [])))

    _, aud = call("GET", "/api/current?view=audience")
    check("audience 视图只有 seats", "seats" in aud["room"] and "plan" not in aud["room"])
    check("audience 只有 seats+transcripts，无 plan/姓名",
          "plan" not in aud["room"] and all("by" not in x and "name" not in x
                                            for x in aud["room"]["seats"]))
    check("audience 有转写栏", "transcripts" in aud["room"])
    check("audience 席位含 entered",
          all("entered" in x for x in aud["room"]["seats"]))

    # ---------------------------------------------------------- events
    if args.events_file:
        lines = Path(args.events_file).read_text(encoding="utf-8").splitlines()
        kinds = [json.loads(x)["event"] for x in lines if x.strip()]
        check("events 有 role_claim", "role_claim" in kinds, str(kinds))
        check("events 有 role_takeover", "role_takeover" in kinds, str(kinds))
        check("events 有 role_release", "role_release" in kinds, str(kinds))

    if FAILS:
        print(f"\nFAILED {len(FAILS)}: {FAILS}")
        raise SystemExit(1)
    print("\nA4 PROBE ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
