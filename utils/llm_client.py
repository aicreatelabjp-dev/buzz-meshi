"""
Anthropic Claude API ラッパー。
threads_agent/utils/llm_client.py のパターンを踏襲しつつ、
BUZZ MESHI 専用のモデル設定（MODELS dict）に対応。
"""

import json
import re
from typing import Any


class LLMClient:
    def __init__(self, model: str):
        self.model = model
        self._client = None

    def _get_client(self):
        if self._client:
            return self._client
        import anthropic
        from config.settings import ANTHROPIC_API_KEY
        self._client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        return self._client

    def complete(
        self,
        system: str,
        user: str,
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> str:
        client = self._get_client()
        response = client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            temperature=temperature,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return response.content[0].text

    def complete_json(
        self,
        system: str,
        user: str,
        temperature: float = 0.3,
        max_tokens: int = 4096,
    ) -> Any:
        """JSON出力を期待する呼び出し。マークダウンコードフェンスを除去して parse する。"""
        raw = self.complete(system, user, temperature=temperature, max_tokens=max_tokens)
        return _parse_json(raw)


def _parse_json(text: str) -> Any:
    text = text.strip()
    # まず直接パースを試みる
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # コードフェンス除去して再試行
    cleaned = re.sub(r"^```(?:json)?\s*", "", text)
    cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    # テキスト中の最初の {...} ブロックを抽出
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if m:
        return json.loads(m.group())
    raise json.JSONDecodeError("JSON object not found in LLM response", text, 0)


def make_client(agent_name: str) -> LLMClient:
    """settings.MODELS からエージェント名に対応するクライアントを生成。"""
    from config.settings import MODELS
    cfg = MODELS[agent_name]
    return LLMClient(model=cfg["model"])
