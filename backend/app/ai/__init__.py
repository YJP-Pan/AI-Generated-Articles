"""AI Provider 工廠。沒有金鑰時自動退回 MockProvider。"""

from __future__ import annotations

import logging

from ..config import get_settings
from .base import AIProvider, AIResult
from .mock_provider import MockProvider

log = logging.getLogger(__name__)

_provider: AIProvider | None = None


def get_provider(force: str | None = None) -> AIProvider:
    global _provider
    if _provider is not None and force is None:
        return _provider

    settings = get_settings()
    choice = force or settings.ai_provider
    key = settings.api_key_for_provider if force is None else _key_for(force)

    provider: AIProvider
    if choice == "mock":
        provider = MockProvider()
    elif choice == "anthropic" and key:
        from .anthropic_provider import AnthropicProvider

        provider = AnthropicProvider(api_key=key)
    elif choice == "deepseek" and key:
        from .deepseek_provider import DeepSeekProvider

        provider = DeepSeekProvider(api_key=key)
    else:
        # 沒金鑰就退回 mock，但要講清楚 —— 不然會以為文章是真的 AI 寫的。
        log.warning("AI provider %r 缺少 API 金鑰，改用 MockProvider。", choice)
        provider = MockProvider()

    if force is None:
        _provider = provider
    return provider


def _key_for(choice: str) -> str:
    settings = get_settings()
    return {
        "anthropic": settings.anthropic_api_key,
        "deepseek": settings.deepseek_api_key,
    }.get(choice, "")


def reset_provider() -> None:
    """設定變更後重新建立 provider。"""
    global _provider
    _provider = None


__all__ = ["AIProvider", "AIResult", "MockProvider", "get_provider", "reset_provider"]
