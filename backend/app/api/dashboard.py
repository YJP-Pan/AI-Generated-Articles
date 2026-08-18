"""§36 Cyber Intelligence Dashboard 的彙總資料。"""

from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AIUsage, Article, JobRun, Source, Topic, utcnow
from ..schemas import ArticleListOut, DashboardStats, JobRunOut, SourceOut, TopicOut
from ..services import trend

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardStats)
def get_dashboard(db: Session = Depends(get_db)):
    topics = db.scalars(select(Topic)).all()
    # Dashboard 只顯示「值得寫」的話題。NVD 每天上百筆漏洞登錄是資料庫內容，
    # 混進來會把真正的熱門事件淹掉。
    newsworthy = [t for t in topics if trend.is_newsworthy(t)]
    trending = sorted(newsworthy, key=lambda t: t.trend_score, reverse=True)[:8]

    recent_articles = db.scalars(
        select(Article).order_by(Article.created_at.desc()).limit(8)
    ).all()
    recent_runs = db.scalars(select(JobRun).order_by(JobRun.started_at.desc()).limit(5)).all()

    now = utcnow()
    day_ago = now - timedelta(days=1)
    month_ago = now - timedelta(days=30)

    cost_today = db.scalar(
        select(func.coalesce(func.sum(AIUsage.cost), 0.0)).where(AIUsage.created_at >= day_ago)
    )
    cost_month = db.scalar(
        select(func.coalesce(func.sum(AIUsage.cost), 0.0)).where(AIUsage.created_at >= month_ago)
    )
    tokens_today = db.scalar(
        select(
            func.coalesce(func.sum(AIUsage.input_tokens + AIUsage.output_tokens), 0)
        ).where(AIUsage.created_at >= day_ago)
    )

    def count_articles(status: str) -> int:
        return db.scalar(select(func.count(Article.id)).where(Article.status == status)) or 0

    return DashboardStats(
        trending_topics=[TopicOut.model_validate(t) for t in trending],
        recent_articles=[ArticleListOut.model_validate(a) for a in recent_articles],
        recent_runs=[JobRunOut.model_validate(r) for r in recent_runs],
        topic_count=len(topics),
        article_count=db.scalar(select(func.count(Article.id))) or 0,
        draft_count=count_articles("DRAFT") + count_articles("REVIEW"),
        published_count=count_articles("PUBLISHED"),
        cost_today=round(cost_today or 0.0, 4),
        cost_month=round(cost_month or 0.0, 4),
        tokens_today=tokens_today or 0,
        source_health=[
            SourceOut.model_validate(s)
            for s in db.scalars(select(Source).order_by(Source.tier, Source.name)).all()
        ],
    )
