"""Anthropic (Claude) provider。"""

from __future__ import annotations

from dataclasses import dataclass, field

import anthropic

from .base import AIProvider, AIResult

# 每百萬 token 的 (input, output) 價格，用於 §28 成本控制
PRICING = {
    "claude-opus-5": (5.00, 25.00),
    "claude-sonnet-5": (3.00, 15.00),
    "claude-haiku-4-5": (1.00, 5.00),
}


@dataclass
class AnthropicProvider(AIProvider):
    name: str = "anthropic"
    api_key: str = ""
    pricing: dict = field(default_factory=lambda: dict(PRICING))

    def __post_init__(self) -> None:
        self._client = anthropic.Anthropic(api_key=self.api_key) if self.api_key else anthropic.Anthropic()

    def generate(
        self,
        *,
        task: str,
        model: str,
        system: str,
        prompt: str,
        max_tokens: int = 16000,
        effort: str = "high",
        json_schema: dict | None = None,
    ) -> AIResult:
        params: dict = {
            "model": model,
            "max_tokens": max_tokens,
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": prompt}],
            "output_config": {"effort": effort},
            # Claude Opus 5 預設就會思考；明確寫出來讓行為不隨模型換版而變。
            "thinking": {"type": "adaptive"},
        }
        if json_schema is not None:
            params["output_config"]["format"] = {"type": "json_schema", "schema": json_schema}

        # 資安題材偶爾會被安全分類器擋下；開啟 server-side fallback 讓請求能被接手完成。
        beta_params = dict(params)
        beta_params["betas"] = ["server-side-fallback-2026-07-01"]
        beta_params["fallbacks"] = "default"

        # 長輸出一律走 streaming，避免 HTTP timeout。
        with self._client.beta.messages.stream(**beta_params) as stream:
            message = stream.get_final_message()

        # 讀 content 之前先檢查 stop_reason —— 被拒絕時 content 可能是空的。
        refused = message.stop_reason == "refusal"
        category = None
        if refused and getattr(message, "stop_details", None):
            category = getattr(message.stop_details, "category", None)

        text = "".join(b.text for b in message.content if b.type == "text")

        usage = message.usage
        input_tokens = usage.input_tokens + (usage.cache_read_input_tokens or 0)
        output_tokens = usage.output_tokens

        return AIResult(
            text=text,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost=self.estimate_cost(model, input_tokens, output_tokens),
            model=message.model,
            provider=self.name,
            refused=refused,
            refusal_category=category,
        )
