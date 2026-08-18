"""各 provider 可選的模型清單。

前端不該硬寫模型名 —— 換 provider 之後下拉選單還列著上一家的型號，
存下去就是一次 404。這份清單由後端供給，跟著 active provider 走。
"""

from __future__ import annotations

MODEL_CATALOGUE: dict[str, list[dict[str, str]]] = {
    "anthropic": [
        {"id": "claude-opus-5", "label": "Claude Opus 5 — 最高品質（$5 / $25 每百萬 token）"},
        {"id": "claude-sonnet-5", "label": "Claude Sonnet 5 — 平衡（$3 / $15）"},
        {"id": "claude-haiku-4-5", "label": "Claude Haiku 4.5 — 最快最省（$1 / $5）"},
    ],
    "deepseek": [
        {"id": "deepseek-v4-pro", "label": "DeepSeek V4 Pro — 品質優先（$1.32 / $3.96 每百萬 token）"},
        {"id": "deepseek-v4-flash", "label": "DeepSeek V4 Flash — 省錢（$0.44 / $1.32）"},
    ],
    "mock": [
        {"id": "mock", "label": "Mock — 不呼叫 API，產出樣板內容"},
    ],
}

# 前端顯示用的 provider 名稱。
PROVIDER_LABELS = {
    "anthropic": "Anthropic Claude",
    "deepseek": "DeepSeek",
    "mock": "Mock（未接真實模型）",
}


def models_for(provider: str) -> list[dict[str, str]]:
    return MODEL_CATALOGUE.get(provider, MODEL_CATALOGUE["mock"])
