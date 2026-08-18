from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Article, Evidence, SourceItem, Topic
from ..schemas import EvidenceOut, MentionOut, TopicDetailOut, TopicOut
from ..services import cluster, collector, trend

router = APIRouter(prefix="/api/topics", tags=["topics"])


@router.get("", response_model=list[TopicOut])
def list_topics(
    db: Session = Depends(get_db),
    limit: int = Query(50, le=200),
    min_score: float = 0,
    category: str | None = None,
    newsworthy: bool = Query(True, description="只顯示有編輯報導過或已列入 KEV 的話題"),
    sort: str = Query("trend", pattern="^(trend|hot|impact|taiwan|strategic|recent)$"),
):
    topics = db.scalars(select(Topic)).all()
    if newsworthy:
        topics = [t for t in topics if trend.is_newsworthy(t)]
    if category:
        topics = [t for t in topics if t.category == category]
    topics = [t for t in topics if t.trend_score >= min_score]

    keys = {
        "trend": lambda t: t.trend_score,
        "hot": lambda t: t.hot_score,
        "impact": lambda t: t.security_impact_score,
        "taiwan": lambda t: t.taiwan_relevance_score,
        "strategic": lambda t: t.strategic_relevance_score,
        "recent": lambda t: t.last_updated_at,
    }
    return sorted(topics, key=keys[sort], reverse=True)[:limit]


@router.get("/{topic_id}", response_model=TopicDetailOut)
def get_topic(topic_id: int, db: Session = Depends(get_db)):
    topic = db.get(Topic, topic_id)
    if topic is None:
        raise HTTPException(404, "找不到此主題")

    mentions = db.scalars(
        select(SourceItem).where(SourceItem.topic_id == topic_id).order_by(SourceItem.id.desc())
    ).all()
    evidence = db.scalars(select(Evidence).where(Evidence.topic_id == topic_id)).all()
    article_ids = list(db.scalars(select(Article.id).where(Article.topic_id == topic_id)).all())

    payload = TopicDetailOut.model_validate(topic).model_dump()
    payload["mentions"] = [
        {**MentionOut.model_validate(m).model_dump(), "source_name": m.source.name if m.source else ""}
        for m in mentions
    ]
    payload["evidence"] = [EvidenceOut.model_validate(e).model_dump() for e in evidence]
    payload["article_ids"] = article_ids
    return payload


@router.post("/refresh")
def refresh_topics(db: Session = Depends(get_db), lookback_hours: int = 24):
    """手動觸發一次收集 + 分群 + 計分（不呼叫 AI）。"""
    items = collector.collect(db, lookback_hours)
    topics = cluster.cluster_items(db, items)
    trend.score_topics(db, topics)
    return {"new_items": len(items), "topics_updated": len(topics)}


@router.post("/{topic_id}/rescore", response_model=TopicOut)
def rescore_topic(topic_id: int, db: Session = Depends(get_db)):
    topic = db.get(Topic, topic_id)
    if topic is None:
        raise HTTPException(404, "找不到此主題")
    trend.score_topics(db, [topic])
    return topic
