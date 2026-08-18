"""§20 Channel Transformer + §21 Channel Adapter Architecture。

同一份研究內容轉成各平台版本。發布走統一 Adapter 介面，
不把平台 API 寫死在業務邏輯裡，未來新增 Threads / X / Medium 只要加一個 Adapter。
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai import AIProvider, AIResult
from ..models import Article, ChannelContent, PublishingChannel, utcnow
from .publish_html import strip_evidence_markers

log = logging.getLogger(__name__)

CHANNEL_SYSTEM = """你是資安內容的社群編輯，把一篇完整的研究文章改寫成指定平台的版本。

規則：
- 繁體中文、台灣用語。
- 不得加入原文沒有的事實。
- 不要用聳動標題騙點擊。
- 只產出被要求的平台版本，只輸出 JSON。"""

# 每個渠道的具體要求。prompt 只會帶入實際需要的那幾個。
CHANNEL_BRIEFS = {
    "linkedin": "linkedin（600–1,200 字）：專業觀點、事件摘要、研究數據、企業影響、CTA、文章連結。",
    "facebook": "facebook（400–800 字）：容易閱讀、事件摘要、風險重點、建議、文章連結。",
    "instagram": (
        "instagram：Carousel 8 張投影片 + Caption + Hashtags。投影片依序為："
        "1 標題／2 發生什麼事／3 攻擊方式／4 影響誰／5 研究數據／6 風險評估／"
        "7 建議／8 完整分析導流。每張只放一個重點，文字精簡到手機上一眼看完。"
    ),
    "threads": "threads（300–600 字）：口語、重點先行、附文章連結。",
    "x": "x（280 字內）：一則貼文講清楚最重要的一件事，附文章連結。",
}


def transform_channels(
    db: Session, provider: AIProvider, article: Article, model: str
) -> tuple[list[ChannelContent], AIResult | None]:
    """§20 Master Article → 各渠道版本。

    只處理**使用者實際加入的渠道**。寫死四個渠道等於每篇文章都花錢生出
    根本不會用的版本 —— 社群改寫是整條 pipeline 裡最貴的步驟之一。
    """
    configured = {c.channel for c in db.scalars(select(PublishingChannel)).all()}
    if not configured:
        log.info("沒有設定任何發布渠道，略過渠道轉換。")
        return [], None

    contents: list[ChannelContent] = []

    # 網站版本就是 Master Article 本身（§20：Blog 為 Canonical Content），
    # 不需要呼叫 AI 改寫。HTML 在 publish_html 產生。
    if "blog" in configured:
        # blog 版本會被直接複製貼上，內部的 [EVIDENCE:] 標記不能留著。
        contents.append(_upsert(db, article, "blog", body=strip_evidence_markers(article.body_md)))

    social = [c for c in configured if c != "blog"]
    if not social:
        db.commit()
        return contents, None

    # 只把需要的渠道放進 schema，模型就不會生出多餘的內容
    properties: dict = {}
    for channel in social:
        if channel == "instagram":
            properties["instagram"] = {
                "type": "object",
                "properties": {
                    "caption": {"type": "string"},
                    "hashtags": {"type": "array", "items": {"type": "string"}},
                    "slides": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "index": {"type": "integer"},
                                "title": {"type": "string"},
                                "body": {"type": "string"},
                            },
                            "required": ["index", "title", "body"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["caption", "hashtags", "slides"],
                "additionalProperties": False,
            }
        else:
            properties[channel] = {"type": "string"}

    schema = {
        "type": "object",
        "properties": properties,
        "required": sorted(properties),
        "additionalProperties": False,
    }

    wanted = "\n".join(f"- {CHANNEL_BRIEFS[c]}" for c in sorted(social) if c in CHANNEL_BRIEFS)
    blog_url = f"/blog/{article.slug}"

    result = provider.generate(
        task="channel",
        model=model,
        system=CHANNEL_SYSTEM,
        prompt=f"""## 需要產出的平台版本
{wanted}

## 標題
{article.title}

## TL;DR
{article.tldr}

## 網站文章連結
{blog_url}

## 研究數據（可引用）
{article.geo_pack.get("statistics_blocks", [])}

## 完整內文
{article.body_md[:12000]}""",
        max_tokens=12000,
        effort="medium",
        json_schema=schema,
    )

    try:
        data = {} if result.refused else result.json()
    except (ValueError, KeyError):
        data = {}

    for channel in social:
        if channel == "instagram":
            ig = data.get("instagram", {}) or {}
            contents.append(
                _upsert(
                    db,
                    article,
                    "instagram",
                    body=ig.get("caption", ""),
                    hashtags=ig.get("hashtags", []),
                    slides=ig.get("slides", []),
                )
            )
        else:
            contents.append(_upsert(db, article, channel, body=data.get(channel, "")))

    db.commit()
    return contents, result


def _upsert(
    db: Session,
    article: Article,
    channel: str,
    *,
    body: str,
    hashtags: list | None = None,
    slides: list | None = None,
) -> ChannelContent:
    existing = db.scalar(
        select(ChannelContent).where(
            ChannelContent.article_id == article.id, ChannelContent.channel == channel
        )
    )
    if existing is None:
        existing = ChannelContent(article_id=article.id, channel=channel)
        db.add(existing)

    existing.body = body
    if hashtags is not None:
        existing.hashtags = hashtags
    if slides is not None:
        existing.slides = slides
    return existing


# --------------------------------------------------------------------------- #
# §21 Channel Adapter Architecture
# --------------------------------------------------------------------------- #


class ChannelAdapter(ABC):
    """統一介面：publisher.publish(channel=..., content=..., schedule_at=...)。"""

    channel: str

    @abstractmethod
    def publish(self, content: ChannelContent, schedule_at: datetime | None = None) -> dict:
        """回傳 {"ok": bool, "external_id": str | None, "message": str}。"""


class LocalBlogAdapter(ChannelAdapter):
    """Blog 由本系統自己託管，直接標記為已發布。"""

    channel = "blog"

    def publish(self, content: ChannelContent, schedule_at: datetime | None = None) -> dict:
        return {"ok": True, "external_id": f"blog-{content.id}", "message": "已發布至站內 Blog"}


class UnconfiguredAdapter(ChannelAdapter):
    """尚未接上平台 API 時的預設 Adapter。

    刻意回傳失敗而不是假裝成功——否則使用者會以為文章已經發出去了。
    要真正發布，需在此實作各平台 OAuth 與貼文 API。
    """

    def __init__(self, channel: str) -> None:
        self.channel = channel

    def publish(self, content: ChannelContent, schedule_at: datetime | None = None) -> dict:
        return {
            "ok": False,
            "external_id": None,
            "message": f"{self.channel} 尚未串接 API，內容已備妥待手動發布",
        }


class PublishingService:
    """§21 對外唯一入口。"""

    def __init__(self) -> None:
        self._adapters: dict[str, ChannelAdapter] = {"blog": LocalBlogAdapter()}

    def register(self, adapter: ChannelAdapter) -> None:
        self._adapters[adapter.channel] = adapter

    def publish(
        self, db: Session, content: ChannelContent, schedule_at: datetime | None = None
    ) -> dict:
        channel_cfg = db.scalar(
            select(PublishingChannel).where(PublishingChannel.channel == content.channel)
        )
        if channel_cfg and channel_cfg.require_approval and content.status != "APPROVED":
            return {"ok": False, "external_id": None, "message": "此渠道需先經人工核准"}

        if schedule_at:
            content.status = "SCHEDULED"
            content.scheduled_at = schedule_at
            db.commit()
            return {"ok": True, "external_id": None, "message": f"已排定於 {schedule_at:%Y-%m-%d %H:%M} 發布"}

        adapter = self._adapters.get(content.channel) or UnconfiguredAdapter(content.channel)
        result = adapter.publish(content, schedule_at)
        if result["ok"]:
            content.status = "PUBLISHED"
            content.published_at = utcnow()
            db.commit()
        return result


publisher = PublishingService()
