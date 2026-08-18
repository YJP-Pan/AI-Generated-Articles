"""選題庫與內容行事曆 API。"""

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import IDEA_STATUSES, Article, ChannelContent, Idea, utcnow
from ..schemas import (
    BrandOut,
    BrandUpdate,
    CalendarEntry,
    CalendarOut,
    IdeaIn,
    IdeaOut,
    IdeaUpdate,
)
from ..services import brand as brand_service
from ..services import ideas as idea_service

router = APIRouter(prefix="/api", tags=["content"])


# --------------------------------------------------------------------------- #
# 品牌
# --------------------------------------------------------------------------- #

def _brand_out(db: Session) -> dict:
    brand = brand_service.get_brand(db)
    payload = BrandOut.model_validate(brand).model_dump()
    payload["configured"] = brand_service.is_configured(brand)
    payload["missing"] = brand_service.missing_fields(brand)
    return payload


@router.get("/brand", response_model=BrandOut)
def get_brand(db: Session = Depends(get_db)):
    return _brand_out(db)


@router.put("/brand", response_model=BrandOut)
def update_brand(payload: BrandUpdate, db: Session = Depends(get_db)):
    brand = brand_service.get_brand(db)
    data = payload.model_dump(exclude_unset=True)

    for key, value in data.items():
        if key in ("audiences", "pillars") and value is not None:
            setattr(brand, key, [v.model_dump() if hasattr(v, "model_dump") else v for v in value])
        else:
            setattr(brand, key, value)

    db.commit()
    return _brand_out(db)


# --------------------------------------------------------------------------- #
# 選題庫
# --------------------------------------------------------------------------- #

def _idea_out(db: Session, idea: Idea) -> dict:
    payload = IdeaOut.model_validate(idea).model_dump()
    payload["article_ids"] = list(
        db.scalars(select(Article.id).where(Article.idea_id == idea.id)).all()
    )
    return payload


@router.get("/ideas", response_model=list[IdeaOut])
def list_ideas(
    db: Session = Depends(get_db),
    source: str | None = None,
    status: str | None = None,
    pillar: str | None = None,
    audience: str | None = None,
    limit: int = Query(100, le=300),
):
    stmt = select(Idea)
    if source:
        stmt = stmt.where(Idea.source == source)
    if status:
        stmt = stmt.where(Idea.status == status)
    if pillar:
        stmt = stmt.where(Idea.pillar == pillar)
    if audience:
        stmt = stmt.where(Idea.audience == audience)

    rows = db.scalars(stmt).all()
    rows.sort(key=lambda i: (i.planned_for is None, i.planned_for or utcnow(), -i.priority))
    return [_idea_out(db, i) for i in rows[:limit]]


@router.post("/ideas", response_model=IdeaOut)
def create_idea(payload: IdeaIn, db: Session = Depends(get_db)):
    idea = Idea(**payload.model_dump(), source="manual", priority=60)
    if idea.planned_for:
        idea.status = "PLANNED"
    db.add(idea)
    db.commit()
    return _idea_out(db, idea)


@router.patch("/ideas/{idea_id}", response_model=IdeaOut)
def update_idea(idea_id: int, payload: IdeaUpdate, db: Session = Depends(get_db)):
    idea = db.get(Idea, idea_id)
    if idea is None:
        raise HTTPException(404, "找不到此選題")

    data = payload.model_dump(exclude_unset=True)
    if "status" in data and data["status"] not in IDEA_STATUSES:
        raise HTTPException(400, f"狀態必須是 {IDEA_STATUSES} 其中之一")

    for key, value in data.items():
        setattr(idea, key, value)

    # 排進行事曆就自動從待辦轉為已規劃
    if data.get("planned_for") and idea.status == "BACKLOG":
        idea.status = "PLANNED"
    db.commit()
    return _idea_out(db, idea)


@router.delete("/ideas/{idea_id}")
def delete_idea(idea_id: int, db: Session = Depends(get_db)):
    idea = db.get(Idea, idea_id)
    if idea is None:
        raise HTTPException(404, "找不到此選題")
    db.delete(idea)
    db.commit()
    return {"ok": True}


@router.post("/ideas/refresh-news", response_model=list[IdeaOut])
def refresh_news_ideas(db: Session = Depends(get_db), limit: int = Query(8, le=20)):
    """把目前最熱門的時事轉成有角度的選題。"""
    created, _cost = idea_service.refresh_news_ideas(db, limit=limit)
    return [_idea_out(db, i) for i in created]


@router.post("/ideas/auto-schedule", response_model=list[IdeaOut])
def auto_schedule(db: Session = Depends(get_db), weeks: int = Query(4, le=12)):
    """把待辦選題排進未來幾週，優先級高的排前面。"""
    scheduled = idea_service.suggest_schedule(db, weeks=weeks)
    return [_idea_out(db, i) for i in scheduled]


# --------------------------------------------------------------------------- #
# 內容行事曆
# --------------------------------------------------------------------------- #

@router.get("/calendar", response_model=CalendarOut)
def get_calendar(
    db: Session = Depends(get_db),
    days_back: int = Query(14, le=90),
    days_ahead: int = Query(45, le=180),
):
    """行事曆同時顯示三種東西：排定要寫的選題、已排程的渠道發布、已發布的文章。"""
    start = utcnow() - timedelta(days=days_back)
    end = utcnow() + timedelta(days=days_ahead)
    entries: list[CalendarEntry] = []

    for idea in db.scalars(select(Idea).where(Idea.planned_for.isnot(None))):
        if idea.planned_for and start <= idea.planned_for <= end:
            entries.append(
                CalendarEntry(
                    kind="idea",
                    id=idea.id,
                    date=idea.planned_for,
                    title=idea.title,
                    status=idea.status,
                    source=idea.source,
                    content_type=idea.content_type,
                    pillar=idea.pillar,
                    audience=idea.audience,
                )
            )

    for content in db.scalars(
        select(ChannelContent).where(ChannelContent.scheduled_at.isnot(None))
    ):
        when = content.scheduled_at
        if when and start <= when <= end:
            article = db.get(Article, content.article_id)
            entries.append(
                CalendarEntry(
                    kind="article",
                    id=content.id,
                    date=when,
                    title=article.title if article else "",
                    status=content.status,
                    channel=content.channel,
                    article_id=content.article_id,
                    audience=article.audience if article else None,
                    pillar=article.pillar if article else None,
                )
            )

    for article in db.scalars(select(Article).where(Article.published_at.isnot(None))):
        if article.published_at and start <= article.published_at <= end:
            entries.append(
                CalendarEntry(
                    kind="article",
                    id=article.id,
                    date=article.published_at,
                    title=article.title,
                    status="PUBLISHED",
                    channel="blog",
                    article_id=article.id,
                    audience=article.audience,
                    pillar=article.pillar,
                )
            )

    entries.sort(key=lambda e: e.date)
    brand = brand_service.get_brand(db)
    backlog = db.scalars(select(Idea).where(Idea.status == "BACKLOG")).all()

    return CalendarOut(
        entries=entries,
        weekly_target=brand.weekly_target,
        backlog_count=len(backlog),
        unplanned_count=len([i for i in backlog if i.planned_for is None]),
    )
