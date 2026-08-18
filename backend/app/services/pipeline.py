"""Pipeline 編排 — 規格書 §13 的分段呼叫 + §40 的 V1 使用流程。

Monitor Job 與 Article Job 分離（§24）：
- run_monitor()：只做收集 / 分群 / 計分，不呼叫 AI，成本極低，可每小時跑。
- run_article_job()：只對 Top N 主題做研究與生成，成本集中在這裡。
"""

from __future__ import annotations

import logging
from datetime import datetime

from slugify import slugify
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai import AIProvider, AIResult, get_provider
from ..models import AIUsage, Article, Claim, Idea, JobRun, ScheduledJob, Topic, utcnow
from . import brand as brand_service
from . import channels as channel_service
from . import cluster, collector, geo, ideas as idea_service, research, seo, trend, writer

log = logging.getLogger(__name__)


class RunLogger:
    """把每個階段的進度寫進 JobRun，讓 §33 Run History 有東西可顯示。"""

    def __init__(self, db: Session, run: JobRun) -> None:
        self.db = db
        self.run = run

    def step(self, stage: str, message: str) -> None:
        log.info("[run %s] %s — %s", self.run.id, stage, message)
        self.run.log = [*self.run.log, {"at": utcnow().isoformat(), "stage": stage, "message": message}]
        self.db.commit()

    def error(self, stage: str, message: str) -> None:
        log.warning("[run %s] %s 失敗 — %s", self.run.id, stage, message)
        self.run.errors = [*self.run.errors, {"stage": stage, "message": message}]
        self.db.commit()

    def bill(self, task: str, result: AIResult | None) -> None:
        # 有些階段不一定會呼叫 AI（例如只設定網站渠道時，blog 版本直接沿用
        # 文章 markdown，沒有 AI 呼叫），這時沒有東西可以記帳。
        if result is None:
            return
        self.db.add(
            AIUsage(
                run_id=self.run.id,
                task=task,
                provider=result.provider,
                model=result.model,
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
                cost=result.cost,
            )
        )
        self.run.ai_tokens += result.input_tokens + result.output_tokens
        self.run.ai_cost = round(self.run.ai_cost + result.cost, 6)
        self.db.commit()


def _start_run(db: Session, job: ScheduledJob | None, name: str) -> JobRun:
    run = JobRun(job_id=job.id if job else None, job_name=job.name if job else name)
    db.add(run)
    db.commit()
    return run


def _finish_run(db: Session, run: JobRun, status: str = "SUCCESS") -> JobRun:
    run.finished_at = utcnow()
    run.status = "FAILED" if run.errors and status == "SUCCESS" else status
    db.commit()
    return run


# --------------------------------------------------------------------------- #
# §24 Monitor Job — 不呼叫 AI
# --------------------------------------------------------------------------- #

def run_monitor(db: Session, job: ScheduledJob | None = None, lookback_hours: int = 24) -> JobRun:
    run = _start_run(db, job, "monitor")
    logger = RunLogger(db, run)
    try:
        logger.step("collect", f"開始收集近 {lookback_hours} 小時情報")
        items = collector.collect(db, lookback_hours)
        logger.step("collect", f"新增 {len(items)} 筆情報")

        logger.step("cluster", "進行去重與主題分群")
        topics = cluster.cluster_items(db, items)
        logger.step("cluster", f"影響 {len(topics)} 個主題")

        logger.step("trend", "計算 Trend Score")
        trend.score_topics(db, topics)

        run.topics_found = len(topics)
        db.commit()
        logger.step("done", "監控任務完成")
    except Exception as exc:  # noqa: BLE001 — 排程任務不能讓例外逃逸
        logger.error("monitor", str(exc))
        return _finish_run(db, run, "FAILED")

    if job:
        job.last_run_at = utcnow()
        db.commit()
    return _finish_run(db, run)


# --------------------------------------------------------------------------- #
# §13 Article Pipeline
# --------------------------------------------------------------------------- #

def generate_article(
    db: Session,
    idea: Idea,
    *,
    provider: AIProvider | None = None,
    logger: RunLogger | None = None,
    language: str = "zh-TW",
    audience: str | None = None,
    models: dict[str, str] | None = None,
) -> Article:
    """依選題產出文章。

    時事選題（有 topic）走完整 Research → Evidence → 查核；
    手動選題沒有對應事件，跳過 Research 直接寫，也不做 Evidence 查核 ——
    沒有事件可查，「主張綁定 CISA 證據」就無從做起。
    """
    from . import ai_settings

    provider = provider or get_provider()
    models = models or ai_settings.resolve_models(db)
    brand = brand_service.get_brand(db)
    audience = audience or idea.audience
    topic = db.get(Topic, idea.topic_id) if idea.topic_id else None
    is_news = topic is not None

    def step(stage: str, message: str) -> None:
        if logger:
            logger.step(stage, message)

    def bill(task: str, result: AIResult) -> None:
        if logger:
            logger.bill(task, result)

    article = Article(
        topic_id=idea.topic_id,
        idea_id=idea.id,
        title=idea.title[:500],
        slug=slugify(idea.title, max_length=80) or f"idea-{idea.id}",
        status="RESEARCHING" if is_news else "GENERATING",
        language=language,
        article_type=idea.content_type,
        audience=audience,
        pillar=idea.pillar,
    )
    db.add(article)
    idea.status = "WRITING"
    db.commit()

    # 任何一段炸掉都要把狀態收乾淨。不收的話文章會永遠停在 GENERATING、
    # 選題永遠停在 WRITING —— 使用者看到的是「一直在生成中」，而且沒有任何線索。
    # 收尾放在 service 而不是 API：排程任務與腳本也會直接呼叫這裡。
    try:
        # ── Research（只有時事需要）───────────────────────────────────────────────
        evidence_pack = None
        if is_news:
            step("research", f"研究事件：{topic.title[:60]}")
            evidence_pack, r = research.build_evidence_pack(db, provider, topic, models["research"])
            bill("research", r)
            article.evidence_pack = evidence_pack
            article.status = "RESEARCHED"
            db.commit()

        # ── Writer ───────────────────────────────────────────────────────────────
        step("writer", f"撰寫{'時事' if is_news else '手動'}文章（{idea.content_type}／{audience or '未指定受眾'}）")
        article.status = "GENERATING"
        db.commit()
        draft, r = writer.write_master_article(
            provider,
            brand,
            idea=idea,
            topic=topic,
            evidence_pack=evidence_pack,
            model=models["writer"],
            language=language,
            content_type=idea.content_type,
            audience=audience,
        )
        bill("writer", r)
        article.title = draft.get("title", idea.title)[:500]
        article.tldr = draft.get("tldr")
        article.body_md = draft.get("body_md", "")
        article.word_count = writer.count_words(article.body_md)
        db.commit()

        # ── Claim Validation（只有時事需要）──────────────────────────────────────
        claims: list[dict] = []
        if is_news:
            step("fact_check", "查核主張與 Evidence 綁定")
            claims, r = research.validate_claims(
                db, provider, topic, article.body_md, models["fact_check"]
            )
            bill("fact_check", r)
            for c in claims:
                db.add(
                    Claim(
                        article_id=article.id,
                        claim_id=c.get("claim_id", "")[:32],
                        claim=c.get("claim", ""),
                        evidence_keys=c.get("evidence_keys", []),
                        confidence=int(c.get("confidence", 0)),
                        primary_source=bool(c.get("primary_source")),
                    )
                )
            db.commit()

        # ── SEO / GEO ────────────────────────────────────────────────────────────
        step("seo", "產生 SEO Pack")
        seo_pack, r = seo.build_seo_pack(
            provider, topic, article.title, article.body_md, models["writer"],
            keywords=idea.keywords, brand=brand
        )
        bill("seo", r)
        article.seo_pack = seo_pack
        article.slug = seo_pack.get("slug") or article.slug
        db.commit()

        step("geo", "產生 GEO Pack")
        geo_pack, r = geo.build_geo_pack(
            provider, topic, article.title, article.body_md, evidence_pack or {}, models["writer"]
        )
        bill("geo", r)
        article.geo_pack = geo_pack
        db.commit()

        # ── §18/§19 Structured Data 與分數 ───────────────────────────────────────
        article.structured_data = seo.build_structured_data(article, seo_pack)
        article.seo_score = seo.score_seo(article, seo_pack)
        article.geo_score = geo.score_geo(geo_pack)
        if is_news:
            article.evidence_score = geo.score_evidence(evidence_pack or {}, claims)
            article.freshness_score = geo.score_freshness(article, topic)
        else:
            # 沒有事件的文章不做事實查核，也不該被時效性評分。給滿分並在 UI 標示不適用，
            # 比給 0 分讓它永遠卡在待審核合理。
            article.evidence_score = 100
            article.freshness_score = 100
        db.commit()

        # ── Channel Transformation ───────────────────────────────────────────────
        step("channel", "轉換為各平台版本")
        _, r = channel_service.transform_channels(db, provider, article, models["writer"])
        bill("channel", r)

        # §19 分數門檻決定進 DRAFT 還是 REVIEW
        article.status = "REVIEW" if article.evidence_score < 85 else "DRAFT"
        idea.status = "DONE"
        db.commit()
    except Exception:
        article.status = "FAILED"
        idea.status = "PLANNED" if idea.planned_for else "BACKLOG"
        db.commit()
        raise

    step("done", f"完成：{article.title[:60]}")
    return article


def run_article_job(db: Session, job: ScheduledJob | None = None, **overrides) -> JobRun:
    """§40 V1 使用流程：收集 → 排序 → 取 Top N → 研究 → 生成。"""
    cfg = {
        "lookback_hours": 24,
        "article_count": 3,
        "minimum_trend_score": 75,
        "language": "zh-TW",
        "article_type": "analysis",
        "auto_publish": False,
        "topics": [],
    }
    if job:
        cfg.update(
            {
                "lookback_hours": job.lookback_hours,
                "article_count": job.article_count,
                "minimum_trend_score": job.minimum_trend_score,
                "language": job.language,
                "article_type": job.article_type,
                "auto_publish": job.auto_publish,
                "topics": job.topics or [],
            }
        )
    cfg.update({k: v for k, v in overrides.items() if v is not None})

    run = _start_run(db, job, "article")
    logger = RunLogger(db, run)
    provider = get_provider()
    brand = brand_service.get_brand(db)

    try:
        logger.step("collect", f"收集近 {cfg['lookback_hours']} 小時情報")
        items = collector.collect(db, cfg["lookback_hours"])
        topics = cluster.cluster_items(db, items)
        trend.score_topics(db, topics)
        run.topics_found = len(topics)
        db.commit()
        logger.step("trend", f"共 {len(topics)} 個主題完成計分")

        # 時事轉成有角度的選題
        logger.step("ideas", "將熱門事件轉成選題")
        created, cost = idea_service.refresh_news_ideas(db, limit=cfg["article_count"] * 2)
        run.ai_cost = round(run.ai_cost + cost, 6)
        db.commit()
        logger.step("ideas", f"新增 {len(created)} 個時事選題")

        selected = _pick_ideas(db, brand, cfg)
        run.topics_selected = len(selected)
        db.commit()
        scope = "、".join(cfg["topics"]) if cfg["topics"] else "全部支柱"
        logger.step(
            "select",
            f"從選題庫取出 {len(selected)} 題（{scope}）",
        )

        for idea in selected:
            try:
                article = generate_article(
                    db,
                    idea,
                    provider=provider,
                    logger=logger,
                    language=cfg["language"],
                )
                run.articles_generated += 1
                if article.status in ("DRAFT", "REVIEW"):
                    run.draft_count += 1
                db.commit()
            except Exception as exc:  # noqa: BLE001 — 單篇失敗不該中斷整批
                logger.error("generate", f"idea={idea.id}: {exc}")

        logger.step("done", f"共生成 {run.articles_generated} 篇文章")
    except Exception as exc:  # noqa: BLE001
        logger.error("article_job", str(exc))
        return _finish_run(db, run, "FAILED")

    if job:
        job.last_run_at = utcnow()
        db.commit()
    return _finish_run(db, run)


def generate_for_topic(db: Session, topic: Topic, **kwargs) -> Article:
    """從情報事件直接產文：先轉成有角度的選題，再走一般流程。

    「事件」不等於「選題」—— 中間那層角度是品牌文章跟新聞複述的差別，
    所以即使是突發事件也要先過一次選題。
    """
    from . import ai_settings

    brand = brand_service.get_brand(db)
    provider = get_provider()
    idea, _ = idea_service.idea_from_topic(
        db, topic, brand, provider, ai_settings.resolve_models(db)["writer"]
    )
    if idea is None:
        raise RuntimeError("無法為此事件建立選題（可能被內容政策拒絕）")
    return generate_article(db, idea, provider=provider, **kwargs)


def _pick_ideas(db: Session, brand, cfg: dict) -> list[Idea]:
    """從選題庫取題。

    已排進行事曆且到期的最優先，不足的再照優先度從待辦補上。
    """
    count = cfg["article_count"]
    now = utcnow()

    rows = db.scalars(select(Idea).where(Idea.status.in_(["BACKLOG", "PLANNED"]))).all()
    if cfg["topics"]:
        rows = [i for i in rows if i.pillar in cfg["topics"]]

    due = sorted(
        [i for i in rows if i.planned_for and i.planned_for <= now],
        key=lambda i: (i.planned_for, -i.priority),
    )
    picked: list[Idea] = due[:count]

    if len(picked) < count:
        picked_ids = {i.id for i in picked}
        spare = sorted((i for i in rows if i.id not in picked_ids), key=lambda i: -i.priority)
        picked += spare[: count - len(picked)]

    return picked[:count]


# --------------------------------------------------------------------------- #
# §25 Trigger Automation
# --------------------------------------------------------------------------- #

def check_triggers(db: Session, job: ScheduledJob) -> list[Topic]:
    """檢查是否有主題滿足突發新聞條件。"""
    rules = job.trigger_rules or {}
    min_trend = rules.get("trend_score", 90)
    min_impact = rules.get("security_impact", 85)
    min_sources = rules.get("primary_sources", 3)

    written = set(db.scalars(select(Article.topic_id)).all())
    hits = []
    for topic in db.scalars(select(Topic)).all():
        if topic.id in written:
            continue
        if (
            topic.trend_score >= min_trend
            and topic.security_impact_score >= min_impact
            and topic.source_count >= min_sources
        ):
            hits.append(topic)
    return hits


def run_publish_due(db: Session) -> int:
    """§27 發布排程：把到期的 SCHEDULED 內容實際送出。"""
    from ..models import ChannelContent

    now = utcnow()
    due = db.scalars(
        select(ChannelContent).where(
            ChannelContent.status == "SCHEDULED", ChannelContent.scheduled_at <= now
        )
    ).all()

    published = 0
    for content in due:
        result = channel_service.publisher.publish(db, content)
        if result["ok"]:
            published += 1
    return published


def parse_time(value: str | None) -> tuple[int, int]:
    """把 "09:00" 轉成 (9, 0)。"""
    if not value:
        return 9, 0
    try:
        hour, minute = value.split(":")
        return int(hour), int(minute)
    except ValueError:
        return 9, 0


def next_run_estimate(job: ScheduledJob, now: datetime | None = None) -> datetime | None:
    """給 UI 顯示用的下次執行時間估算（實際排程由 APScheduler 決定）。"""
    from datetime import timedelta

    now = now or utcnow()
    if not job.enabled:
        return None
    if job.schedule_type == "interval" and job.interval_value:
        unit = job.interval_unit or "hours"
        delta = timedelta(**{unit: job.interval_value})
        return now + delta
    if job.schedule_type == "daily":
        hour, minute = parse_time(job.time_of_day)
        candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        return candidate if candidate > now else candidate + timedelta(days=1)
    return None
