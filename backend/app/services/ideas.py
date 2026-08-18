"""選題庫 —— 內容經營的規劃單位。

兩種來源合流：
  news      由 Trend Engine 發現的時事，轉成有角度的選題
  manual    使用者自己想到的題目

行事曆排的是 Idea 而不是 Topic —— 「事件」不等於「選題」，
中間那層角度才是品牌文章與新聞複述的差別。
"""

from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai import AIProvider, AIResult, get_provider
from ..models import BrandProfile, Idea, Topic, utcnow
from . import trend
from .brand import brand_brief, get_brand

log = logging.getLogger(__name__)


# --------------------------------------------------------------------------- #
# 時事選題：Topic → Idea
# --------------------------------------------------------------------------- #

ANGLE_SYSTEM = """你是內容策略編輯。把資安事件轉成「值得寫的選題」。

重點不是複述新聞，而是找出這個品牌可以提供、而其他人不會寫的角度。

規則：
- angle 要具體。「分析 XX 漏洞」不算角度，「為什麼補了還是會中，因為多數人漏掉設定檔」才算。
- rationale 說明為什麼這題對這群讀者重要，一兩句話。
- content_type 從清單挑最合適的。
- 如果這則事件對這個品牌的讀者其實不重要，priority 給低分，不要硬掰。
- 繁體中文、台灣用語。只輸出 JSON。"""

ANGLE_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "angle": {"type": "string"},
        "rationale": {"type": "string"},
        "content_type": {"type": "string"},
        "audience": {"type": "string"},
        "pillar": {"type": "string"},
        "priority": {"type": "integer"},
        "keywords": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "title", "angle", "rationale", "content_type",
        "audience", "pillar", "priority", "keywords",
    ],
    "additionalProperties": False,
}


def idea_from_topic(
    db: Session, topic: Topic, brand: BrandProfile, provider: AIProvider, model: str
) -> tuple[Idea | None, AIResult | None]:
    """把一個時事 Topic 轉成有角度的選題。已經有選題就不重複建立。"""
    existing = db.scalar(select(Idea).where(Idea.topic_id == topic.id))
    if existing:
        return existing, None

    audiences = ", ".join(f"{a['key']}（{a['label']}）" for a in brand.audiences)
    pillars = ", ".join(f"{p['key']}（{p['label']}）" for p in brand.pillars)

    result = provider.generate(
        task="idea",
        model=model,
        system=ANGLE_SYSTEM,
        prompt=f"""{brand_brief(brand)}

## 可選受眾
{audiences}

## 可選內容支柱
{pillars}

## content_type 可選值
news（快訊）、analysis（深度分析）、howto（教學）、opinion（觀點）、case-study（案例）、comparison（比較）、checklist（檢查清單）

## 事件
標題：{topic.title}
摘要：{topic.summary or ""}
CVE：{topic.cves}
廠商／產品：{topic.vendors} / {topic.products}
已列入 CISA KEV：{topic.in_kev}
EPSS：{topic.epss}
分類：{topic.category}
報導家數：{topic.editorial_source_count}

請輸出一個選題 JSON。""",
        max_tokens=3000,
        effort="medium",
        json_schema=ANGLE_SCHEMA,
    )

    if result.refused:
        return None, result
    try:
        data = result.json()
    except (ValueError, KeyError):
        # AI 失敗時仍建立基本選題，讓事件不會憑空消失
        data = {
            "title": topic.title[:200],
            "angle": "",
            "rationale": f"{topic.editorial_source_count} 家媒體報導",
            "content_type": "analysis",
            "audience": "decision-maker",
            "pillar": "threat-landscape",
            "priority": int(topic.trend_score),
            "keywords": topic.keywords,
        }

    idea = Idea(
        topic_id=topic.id,
        title=data.get("title", topic.title)[:500],
        angle=data.get("angle"),
        rationale=data.get("rationale"),
        source="news",
        content_type=data.get("content_type", "analysis"),
        pillar=data.get("pillar"),
        audience=data.get("audience"),
        priority=int(data.get("priority", topic.trend_score)),
        keywords=data.get("keywords", []),
    )
    db.add(idea)
    db.commit()
    return idea, result


def refresh_news_ideas(
    db: Session, limit: int = 8, model: str | None = None
) -> tuple[list[Idea], float]:
    """把目前最熱門的時事轉成選題。回傳 (新增選題, AI 成本)。"""
    from . import ai_settings

    brand = get_brand(db)
    provider = get_provider()
    model = model or ai_settings.resolve_models(db)["writer"]

    topics = trend.rank_topics(db, limit=limit * 2, newsworthy_only=True)
    have = {i.topic_id for i in db.scalars(select(Idea).where(Idea.topic_id.isnot(None)))}

    created: list[Idea] = []
    cost = 0.0
    for topic in topics:
        if topic.id in have:
            continue
        idea, result = idea_from_topic(db, topic, brand, provider, model)
        if result:
            cost += result.cost
        if idea:
            created.append(idea)
        if len(created) >= limit:
            break
    return created, cost


def suggest_schedule(db: Session, weeks: int = 4) -> list[Idea]:
    """把待辦選題排進未來幾週，優先級高的排前面。

    時事有時效性，越晚寫越沒價值，所以一律照 priority 由高到低排，
    不做任何類型配額 —— 現在選題來源只有時事與手動兩種。
    """
    brand = get_brand(db)
    per_week = max(1, brand.weekly_target)

    backlog = sorted(
        db.scalars(select(Idea).where(Idea.status == "BACKLOG", Idea.planned_for.is_(None))).all(),
        key=lambda i: -i.priority,
    )[: weeks * per_week]

    # 從下一個整點日開始排
    cursor = (utcnow() + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    scheduled: list[Idea] = []

    for index, idea in enumerate(backlog):
        week_start = cursor + timedelta(weeks=index // per_week)
        idea.planned_for = week_start + timedelta(days=min((index % per_week) * 2, 6))
        idea.status = "PLANNED"
        scheduled.append(idea)

    db.commit()
    return scheduled
