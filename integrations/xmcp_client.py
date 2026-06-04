"""
X投稿用 xmcp クライアント。
HTTP JSON-RPC で initialize の後に tools/call(createPosts) を送る。
レスポンスは SSE 形式を許容し、message イベントの data を拾って JSON を復元する。
"""

from __future__ import annotations

import json
import re
from itertools import count

import httpx

from config.settings import XMCP_URL

_RPC_IDS = count(1)


class XmcpClient:
    def __init__(self, endpoint: str | None = None, timeout: float = 30.0):
        self.endpoint = endpoint or XMCP_URL
        self.timeout = timeout
        self.session_id: str | None = None
        self.headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }

    def initialize(self) -> dict:
        payload = {
            "jsonrpc": "2.0",
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {
                    "name": "buzz-meshi",
                    "version": "1.0.0",
                },
            },
            "id": next(_RPC_IDS),
        }
        return self._post_rpc(payload)

    def create_post(self, text: str) -> dict:
        if not text.strip():
            raise ValueError("X投稿本文が空です。")

        self.initialize()
        payload = {
            "jsonrpc": "2.0",
            "method": "tools/call",
            "params": {
                "name": "createPosts",
                "arguments": {
                    "text": text,
                },
            },
            "id": next(_RPC_IDS),
        }
        return self._post_rpc(payload)

    def _post_rpc(self, payload: dict) -> dict:
        headers = dict(self.headers)
        if self.session_id:
            headers["mcp-session-id"] = self.session_id

        with httpx.Client(timeout=self.timeout, trust_env=False) as client:
            response = client.post(self.endpoint, headers=headers, json=payload)
            response.raise_for_status()

        if response.headers.get("mcp-session-id"):
            self.session_id = response.headers["mcp-session-id"]

        content_type = response.headers.get("content-type", "")
        body = response.text
        if "text/event-stream" in content_type or body.lstrip().startswith("event:"):
            return self._parse_sse_response(body)
        return response.json()

    @staticmethod
    def _parse_sse_response(body: str) -> dict:
        data_lines: list[str] = []
        capture = False

        for raw_line in body.splitlines():
            line = raw_line.strip()
            if not line:
                if capture and data_lines:
                    break
                continue
            if line == "event: message":
                capture = True
                continue
            if capture and line.startswith("data:"):
                data_lines.append(line[5:].strip())

        if not data_lines:
            raise ValueError("xmcp SSE レスポンスから data 行を取得できませんでした。")

        payload = "\n".join(data_lines)
        try:
            return json.loads(payload)
        except json.JSONDecodeError:
            normalized = payload.replace("\\:", ":").replace("\\,", ",")
            try:
                return json.loads(normalized)
            except json.JSONDecodeError:
                return json.loads(normalized.replace("\\", "\\\\"))


def _extract_result_text(response: dict) -> str:
    content = response.get("result", {}).get("content", [])
    for item in content:
        if item.get("type") == "text" and item.get("text"):
            return str(item["text"])
    return ""


def _decode_nested_json(text: str) -> dict:
    candidate = text.strip()
    if not candidate:
        return {}

    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        normalized = candidate.replace("\\", "")
        try:
            return json.loads(normalized)
        except json.JSONDecodeError:
            compact = re.sub(r"\s+", "", normalized)
            match = re.search(r"\{data:\{id:(?P<id>\d+),text:(?P<text>[^}]+)\}\}", compact)
            if match:
                return {
                    "data": {
                        "id": match.group("id"),
                        "text": match.group("text"),
                    }
                }
            return {"raw_text": text}


def create_x_post(text: str) -> dict:
    client = XmcpClient()
    response = client.create_post(text)
    result_text = _extract_result_text(response)
    parsed = _decode_nested_json(result_text)
    return {
        "rpc_response": response,
        "parsed_result": parsed,
    }


def _x_weighted_len(text: str) -> int:
    """X weighted character count: full-width = 2, half-width = 1."""
    count = 0
    for ch in text:
        cp = ord(ch)
        # CJK Unified Ideographs, Hiragana, Katakana, full-width forms, etc.
        if (
            0x1100 <= cp <= 0x115F   # Hangul Jamo
            or 0x2E80 <= cp <= 0x303E  # CJK Radicals / Kangxi
            or 0x3041 <= cp <= 0x33BF  # Hiragana, Katakana, CJK compatibility
            or 0x3400 <= cp <= 0x4DBF  # CJK Extension A
            or 0x4E00 <= cp <= 0x9FFF  # CJK Unified Ideographs
            or 0xA000 <= cp <= 0xA4CF  # Yi
            or 0xAC00 <= cp <= 0xD7AF  # Hangul Syllables
            or 0xF900 <= cp <= 0xFAFF  # CJK Compatibility Ideographs
            or 0xFE10 <= cp <= 0xFE1F  # Vertical forms
            or 0xFE30 <= cp <= 0xFE6F  # CJK Compatibility Forms / Small Forms
            or 0xFF01 <= cp <= 0xFF60  # Full-width ASCII / Halfwidth Katakana
            or 0xFFE0 <= cp <= 0xFFE6  # Full-width signs
            or 0x1B000 <= cp <= 0x1B0FF  # Kana Supplement
            or 0x20000 <= cp <= 0x2A6DF  # CJK Extension B
        ):
            count += 2
        else:
            count += 1
    return count


def _x_truncate_to_limit(text: str, limit: int) -> str:
    """Truncate text so its X weighted length does not exceed limit."""
    count = 0
    for i, ch in enumerate(text):
        w = 2 if _x_weighted_len(ch) == 2 else 1
        if count + w > limit:
            return text[:i].rstrip()
        count += w
    return text


# X shortens all URLs to ~23 weighted chars via t.co
_X_URL_WEIGHT = 23
_X_LIMIT = 280


def build_x_post_text(article: dict, public_url: str) -> str:
    title = (article.get("title_ja") or article.get("title", "")).strip()
    meta = (article.get("meta_description") or "").strip()
    tags_raw = article.get("tags")
    if isinstance(tags_raw, list):
        tags = tags_raw
    else:
        try:
            tags = json.loads(tags_raw or "[]")
        except json.JSONDecodeError:
            tags = []

    hashtags = ""
    if tags:
        hashtags = " ".join(
            f"#{str(tag).replace(' ', '').replace('#', '')}"
            for tag in tags[:3]
            if str(tag).strip()
        )

    # Fixed-weight suffixes (URL + hashtags + separators)
    url_suffix = f"\n\n{public_url}" if public_url else ""
    hashtag_suffix = f"\n\n{hashtags}" if hashtags else ""
    # URL is always counted as _X_URL_WEIGHT by X regardless of actual length
    url_weight = (_X_URL_WEIGHT + 2) if public_url else 0  # +2 for "\n\n"
    hashtag_weight = _x_weighted_len(hashtag_suffix) if hashtags else 0
    fixed_weight = url_weight + hashtag_weight

    # Budget remaining for title + meta
    body_limit = _X_LIMIT - fixed_weight

    body_parts = [title]
    if meta:
        body_parts.append(meta)
    body = "\n\n".join(body_parts).strip()
    body = _x_truncate_to_limit(body, body_limit)

    return (body + url_suffix + hashtag_suffix).strip()
