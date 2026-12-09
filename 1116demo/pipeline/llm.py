"""DeepSeek 客户端 —— 只用标准库，零依赖。

为什么不用 openai SDK：
服务器可用内存只有 ~527MB，多一个 SDK 就多一份 import 开销和版本冲突风险。
DeepSeek 是 OpenAI 兼容接口，urllib 足够。
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
import http.client
from typing import Any

DEFAULT_BASE = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEFAULT_MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")

# 服务器上现成的 key 在这，避免再写一份 .env
FALLBACK_ENV_FILES = (
    os.environ.get("DEEPSEEK_ENV_FILE", ""),
    "/opt/ielts-coach/.env",
    os.path.expanduser("~/.config/deepseek/.env"),
)


class LLMError(RuntimeError):
    pass


def _read_key() -> str:
    key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if key:
        return key
    for path in FALLBACK_ENV_FILES:
        if not path or not os.path.exists(path):
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    if line.strip().startswith("DEEPSEEK_API_KEY="):
                        return line.split("=", 1)[1].strip().strip("'\"")
        except OSError:
            continue
    raise LLMError(
        "DEEPSEEK_API_KEY 未配置（可用环境变量，或 /opt/ielts-coach/.env）"
    )


def chat(
    prompt: str,
    *,
    system: str | None = None,
    model: str | None = None,
    temperature: float = 0.2,
    max_tokens: int = 3000,
    json_mode: bool = False,
    timeout: int = 120,
    retries: int = 2,
) -> str:
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    payload: dict[str, Any] = {
        "model": model or DEFAULT_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    url = DEFAULT_BASE.rstrip("/") + "/chat/completions"
    last_err: Exception | None = None

    for attempt in range(retries + 1):
        req = urllib.request.Request(
            url,
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {_read_key()}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return data["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "ignore")[:300]
            last_err = LLMError(f"HTTP {exc.code}: {detail}")
            if exc.code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(2 * (attempt + 1))
                continue
            raise last_err from exc
        except (
            urllib.error.URLError,
            TimeoutError,
            http.client.IncompleteRead,
            ConnectionResetError,
            KeyError,
            json.JSONDecodeError,
        ) as exc:
            last_err = LLMError(f"调用失败: {exc}")
            if attempt < retries:
                time.sleep(2 * (attempt + 1))
                continue
            raise last_err from exc

    raise last_err or LLMError("未知错误")


_FENCE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.S)


def loads_loose(text: str) -> Any:
    """从 LLM 输出里尽量抠出 JSON。

    依次尝试：整体解析 → 去 ``` 围栏 → 截取首个 {}/[] 到最后一个配对括号。
    """
    text = (text or "").strip()
    for candidate in (text, *[m.group(1) for m in _FENCE.finditer(text)]):
        try:
            return json.loads(candidate)
        except (json.JSONDecodeError, TypeError):
            pass

    for open_ch, close_ch in (("{", "}"), ("[", "]")):
        start = text.find(open_ch)
        end = text.rfind(close_ch)
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                continue

    raise LLMError(f"无法解析 JSON，原文前 200 字：{text[:200]}")


def chat_json_raw(prompt: str, **kwargs: Any) -> tuple[Any, str]:
    """和 chat_json 一样返回解析后的 JSON，但同时保留模型原始文本。

    am12 需要把每步原始响应写进 raw_steps，出问题时能回放，不靠猜。
    """
    kwargs.setdefault("json_mode", True)
    raw = chat(prompt, **kwargs)
    try:
        return loads_loose(raw), raw
    except LLMError:
        raw = chat("只输出 JSON，不要任何解释或markdown。\n\n" + prompt, **kwargs)
        return loads_loose(raw), raw


def chat_json(prompt: str, **kwargs: Any) -> Any:
    kwargs.setdefault("json_mode", True)
    raw = chat(prompt, **kwargs)
    try:
        return loads_loose(raw)
    except LLMError:
        # 有些模型在 json_mode 下仍会加解释，重试一次并要求纯 JSON
        raw = chat(
            "只输出 JSON，不要任何解释或markdown。\n\n" + prompt,
            **kwargs,
        )
        return loads_loose(raw)


def health() -> dict:
    info = {"model": DEFAULT_MODEL, "base": DEFAULT_BASE}
    try:
        _read_key()
        info["key"] = "ok"
    except LLMError as exc:
        info["key"] = str(exc)
    return info
