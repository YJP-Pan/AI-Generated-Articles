"""AI 設定的單一真相來源。

原本 AI 設定存在 AppSetting 這張表，但 pipeline 產文時是直接讀 env 的
settings.writer_model —— 在 UI 改了模型其實沒生效。換 provider 之後這個落差
更嚴重：DB 裡留著上一家的模型名，送出去就是 404。

這裡統一成一條路徑：DB 有值且該值對現行 provider 有效才採用，否則回到 env 預設。
金鑰不在此列 —— 金鑰只從環境變數讀，永遠不進資料庫。
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from ..ai.catalogue import models_for
from ..config import get_settings
from ..models import AppSetting

AI_SETTINGS_KEY = "ai_settings"

_MODEL_FIELDS = ("research_model", "writer_model", "fact_check_model")


def stored_settings(db: Session) -> dict:
    row = db.get(AppSetting, AI_SETTINGS_KEY)
    return dict(row.value) if row else {}


def resolve_models(db: Session, provider: str | None = None) -> dict[str, str]:
    """回傳 {"research": ..., "writer": ..., "fact_check": ...}。

    DB 存的模型名必須屬於現行 provider 才算數，否則忽略。
    """
    settings = get_settings()
    provider = provider or settings.ai_provider
    allowed = {m["id"] for m in models_for(provider)}
    data = stored_settings(db)

    resolved = {}
    for field in _MODEL_FIELDS:
        stage = field.removesuffix("_model")
        candidate = data.get(field) or ""
        resolved[stage] = candidate if candidate in allowed else getattr(settings, field)
    return resolved


def sanitize_models(data: dict, provider: str) -> dict:
    """把不屬於此 provider 的模型名換成該 provider 的預設，供 API 回傳用。"""
    settings = get_settings()
    allowed = {m["id"] for m in models_for(provider)}
    out = dict(data)
    for field in _MODEL_FIELDS:
        if out.get(field) not in allowed:
            out[field] = getattr(settings, field)
    return out
