from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse, PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ARTICLE_STATUSES, Article, ChannelContent, Idea, Topic, utcnow
from ..schemas import (
    ArticleDetailOut,
    ArticleListOut,
    ArticleUpdate,
    GenerateRequest,
    PublishRequest,
)
from ..services import brand as brand_service
from ..services import pipeline, publish_html
from ..services.channels import publisher

router = APIRouter(prefix="/api/articles", tags=["articles"])


@router.get("", response_model=list[ArticleListOut])
def list_articles(
    db: Session = Depends(get_db),
    status: str | None = None,
    limit: int = Query(50, le=200),
):
    stmt = select(Article).order_by(Article.created_at.desc()).limit(limit)
    if status:
        stmt = stmt.where(Article.status == status)
    return db.scalars(stmt).all()


@router.get("/statuses")
def list_statuses():
    return ARTICLE_STATUSES


@router.get("/{article_id}", response_model=ArticleDetailOut)
def get_article(article_id: int, db: Session = Depends(get_db)):
    article = db.get(Article, article_id)
    if article is None:
        raise HTTPException(404, "找不到此文章")
    return article


@router.patch("/{article_id}", response_model=ArticleDetailOut)
def update_article(article_id: int, payload: ArticleUpdate, db: Session = Depends(get_db)):
    article = db.get(Article, article_id)
    if article is None:
        raise HTTPException(404, "找不到此文章")

    data = payload.model_dump(exclude_unset=True)
    if "status" in data and data["status"] not in ARTICLE_STATUSES:
        raise HTTPException(400, f"狀態必須是 {ARTICLE_STATUSES} 其中之一")

    for key, value in data.items():
        setattr(article, key, value)

    if data.get("body_md"):
        from ..services.writer import count_words

        article.word_count = count_words(article.body_md)
    if data.get("status") == "PUBLISHED" and article.published_at is None:
        article.published_at = utcnow()

    db.commit()
    return article


@router.delete("/{article_id}")
def delete_article(article_id: int, db: Session = Depends(get_db)):
    article = db.get(Article, article_id)
    if article is None:
        raise HTTPException(404, "找不到此文章")
    db.delete(article)
    db.commit()
    return {"ok": True}


@router.post("/generate", response_model=ArticleDetailOut)
def generate(payload: GenerateRequest, db: Session = Depends(get_db)):
    """從選題產文。同步執行，前端會顯示進度。"""
    if not payload.idea_id and not payload.topic_id:
        raise HTTPException(400, "必須提供 idea_id 或 topic_id")

    run = pipeline._start_run(db, None, "manual-generate")
    logger = pipeline.RunLogger(db, run)
    try:
        if payload.idea_id:
            idea = db.get(Idea, payload.idea_id)
            if idea is None:
                raise HTTPException(404, "找不到此選題")
            article = pipeline.generate_article(
                db, idea, logger=logger, language=payload.language, audience=payload.audience
            )
        else:
            topic = db.get(Topic, payload.topic_id)
            if topic is None:
                raise HTTPException(404, "找不到此主題")
            article = pipeline.generate_for_topic(
                db, topic, logger=logger, language=payload.language, audience=payload.audience
            )

        run.articles_generated = 1
        run.draft_count = 1
        pipeline._finish_run(db, run)
        return article
    except HTTPException:
        pipeline._finish_run(db, run, "FAILED")
        raise
    except Exception as exc:  # noqa: BLE001
        logger.error("generate", str(exc))
        pipeline._finish_run(db, run, "FAILED")
        raise HTTPException(500, f"生成失敗：{exc}") from exc


@router.get("/{article_id}/html", response_class=HTMLResponse)
def article_html(article_id: int, db: Session = Depends(get_db)):
    """完整獨立頁面，可直接上架。含 meta、Article 與 FAQPage JSON-LD。"""
    article = db.get(Article, article_id)
    if article is None:
        raise HTTPException(404, "找不到此文章")
    return publish_html.render_page(article, brand_service.get_brand(db))


@router.get("/{article_id}/html/fragment", response_class=PlainTextResponse)
def article_html_fragment(article_id: int, db: Session = Depends(get_db)):
    """只有文章本體，貼進既有 CMS 用。以純文字回傳方便直接複製。"""
    article = db.get(Article, article_id)
    if article is None:
        raise HTTPException(404, "找不到此文章")
    return publish_html.render_fragment(article)


@router.post("/{article_id}/publish")
def publish_article(article_id: int, payload: PublishRequest, db: Session = Depends(get_db)):
    """§21 透過統一的 PublishingService 發布。"""
    content = db.scalar(
        select(ChannelContent).where(
            ChannelContent.article_id == article_id, ChannelContent.channel == payload.channel
        )
    )
    if content is None:
        raise HTTPException(404, f"此文章沒有 {payload.channel} 版本")

    result = publisher.publish(db, content, payload.schedule_at)

    # Blog 發布成功時，同步更新 Article 主狀態
    if result["ok"] and payload.channel == "blog" and payload.schedule_at is None:
        article = db.get(Article, article_id)
        if article:
            article.status = "PUBLISHED"
            article.published_at = utcnow()
            db.commit()
    return result


@router.post("/{article_id}/channels/{channel}/approve")
def approve_channel_content(article_id: int, channel: str, db: Session = Depends(get_db)):
    content = db.scalar(
        select(ChannelContent).where(
            ChannelContent.article_id == article_id, ChannelContent.channel == channel
        )
    )
    if content is None:
        raise HTTPException(404, "找不到此渠道內容")
    content.status = "APPROVED"
    db.commit()
    return {"ok": True, "status": content.status}
