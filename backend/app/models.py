"""SQLAlchemy models — 對應規格書 §31 Database Tables。"""

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """永遠回傳帶時區的 UTC datetime。

    SQLite 不保存時區，讀回來會是 naive datetime，跟 utcnow() 相比就會炸
    「can't compare offset-naive and offset-aware datetimes」。PostgreSQL 沒這個
    問題，所以這種 bug 只會在 SQLite 開發環境出現，很容易漏掉。

    在型別層統一處理，比在每個比較的地方各自補 tzinfo 可靠。
    """

    impl = DateTime
    cache_ok = True

    def __init__(self) -> None:
        super().__init__(timezone=True)

    def process_bind_param(self, value: datetime | None, dialect) -> datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value

    def process_result_value(self, value: datetime | None, dialect) -> datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


# §35 Article Status
ARTICLE_STATUSES = [
    "DISCOVERED",
    "RESEARCHING",
    "RESEARCHED",
    "GENERATING",
    "DRAFT",
    "REVIEW",
    "APPROVED",
    "SCHEDULED",
    "PUBLISHED",
    "UPDATED",
    "FAILED",
]

# §7 Evidence Type
EVIDENCE_TYPES = [
    "FACT",
    "OBSERVATION",
    "SURVEY",
    "FORECAST",
    "MARKET_FORECAST",
    "PREDICTION_MODEL",
    "THREAT_INTELLIGENCE",
    "VENDOR_CLAIM",
    "EXPERT_OPINION",
]

CHANNELS = ["blog", "linkedin", "facebook", "instagram"]


class Source(Base):
    """§4 情報來源。tier: 1=Technical / 2=Strategic / 3=Threat Intel / 4=Social。"""

    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    kind: Mapped[str] = mapped_column(String(32))  # api | rss | social
    url: Mapped[str] = mapped_column(String(512))
    tier: Mapped[int] = mapped_column(Integer, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_fetched_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    items: Mapped[list["SourceItem"]] = relationship(back_populates="source")


class SourceItem(Base):
    """Collector → Normalize 之後的單筆情報。"""

    __tablename__ = "source_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"))
    topic_id: Mapped[int | None] = mapped_column(ForeignKey("topics.id"), index=True)

    external_id: Mapped[str] = mapped_column(String(255), index=True)
    title: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(String(1024))
    summary: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    cves: Mapped[list] = mapped_column(JSON, default=list)
    vendors: Mapped[list] = mapped_column(JSON, default=list)
    products: Mapped[list] = mapped_column(JSON, default=list)
    keywords: Mapped[list] = mapped_column(JSON, default=list)

    engagement: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    source: Mapped[Source] = relationship(back_populates="items")
    topic: Mapped["Topic | None"] = relationship(back_populates="mentions")


class Topic(Base):
    """§9 Trend Engine 的評分單位（Topic Cluster）。"""

    __tablename__ = "topics"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    cluster_key: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    summary: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(32), default="vulnerability")

    cves: Mapped[list] = mapped_column(JSON, default=list)
    vendors: Mapped[list] = mapped_column(JSON, default=list)
    products: Mapped[list] = mapped_column(JSON, default=list)
    keywords: Mapped[list] = mapped_column(JSON, default=list)

    # §9 四個獨立分數
    hot_score: Mapped[float] = mapped_column(Float, default=0)
    security_impact_score: Mapped[float] = mapped_column(Float, default=0)
    taiwan_relevance_score: Mapped[float] = mapped_column(Float, default=0)
    strategic_relevance_score: Mapped[float] = mapped_column(Float, default=0)

    # 技術事實
    cvss: Mapped[float | None] = mapped_column(Float)
    epss: Mapped[float | None] = mapped_column(Float)
    in_kev: Mapped[bool] = mapped_column(Boolean, default=False)
    exploitation_status: Mapped[str] = mapped_column(String(64), default="unknown")
    patch_available: Mapped[bool | None] = mapped_column(Boolean)

    source_count: Mapped[int] = mapped_column(Integer, default=0)
    # 有幾個「編輯型」來源報導過（新聞／研究部落格／社群，即 tier 2 以上）。
    # NVD 與 CISA KEV 是資料庫，不算有人在討論 —— 這是「漏洞登錄」和
    # 「熱門話題」的分界線。
    editorial_source_count: Mapped[int] = mapped_column(Integer, default=0)
    first_seen_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    last_updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    mentions: Mapped[list[SourceItem]] = relationship(back_populates="topic")
    evidence: Mapped[list["Evidence"]] = relationship(back_populates="topic")
    articles: Mapped[list["Article"]] = relationship(back_populates="topic")

    @property
    def trend_score(self) -> float:
        """綜合分數：熱度 35% / 資安影響 30% / 台灣關聯 20% / 戰略 15%。"""
        return round(
            self.hot_score * 0.35
            + self.security_impact_score * 0.30
            + self.taiwan_relevance_score * 0.20
            + self.strategic_relevance_score * 0.15,
            1,
        )


class Evidence(Base):
    """§8 Evidence Database — 結構化研究資料，不是只存 PDF。"""

    __tablename__ = "research_evidence"

    id: Mapped[int] = mapped_column(primary_key=True)
    topic_id: Mapped[int | None] = mapped_column(ForeignKey("topics.id"), index=True)

    evidence_key: Mapped[str] = mapped_column(String(64))  # e.g. CISA-KEV-001
    publisher: Mapped[str] = mapped_column(String(120))
    report: Mapped[str | None] = mapped_column(String(255))
    metric: Mapped[str] = mapped_column(Text)
    value: Mapped[float | None] = mapped_column(Float)
    unit: Mapped[str | None] = mapped_column(String(32))
    previous_value: Mapped[float | None] = mapped_column(Float)
    statement: Mapped[str | None] = mapped_column(Text)

    publication_date: Mapped[str | None] = mapped_column(String(32))
    data_period: Mapped[str | None] = mapped_column(String(32))
    sample_size: Mapped[int | None] = mapped_column(Integer)
    region: Mapped[str | None] = mapped_column(String(64))
    industry: Mapped[str | None] = mapped_column(String(64))
    research_method: Mapped[str | None] = mapped_column(String(64))

    evidence_type: Mapped[str] = mapped_column(String(32), default="FACT")
    confidence: Mapped[int] = mapped_column(Integer, default=80)
    primary_source: Mapped[bool] = mapped_column(Boolean, default=False)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    source_url: Mapped[str | None] = mapped_column(String(1024))

    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    topic: Mapped[Topic | None] = relationship(back_populates="evidence")


class Claim(Base):
    """§12 Claim Validation — 每個重要主張都必須綁定 Evidence。"""

    __tablename__ = "claims"

    id: Mapped[int] = mapped_column(primary_key=True)
    article_id: Mapped[int | None] = mapped_column(ForeignKey("articles.id"), index=True)
    claim_id: Mapped[str] = mapped_column(String(32))
    claim: Mapped[str] = mapped_column(Text)
    evidence_keys: Mapped[list] = mapped_column(JSON, default=list)
    confidence: Mapped[int] = mapped_column(Integer, default=0)
    primary_source: Mapped[bool] = mapped_column(Boolean, default=False)

    article: Mapped["Article | None"] = relationship(back_populates="claims")


class BrandProfile(Base):
    """品牌人格。Writer 的所有產出都要吃這份設定，否則寫出來的東西沒有品牌感。

    單列表（id 固定為 1）—— 一個安裝服務一個品牌。
    """

    __tablename__ = "brand_profile"

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    name: Mapped[str] = mapped_column(String(120), default="")
    tagline: Mapped[str] = mapped_column(String(255), default="")
    website: Mapped[str] = mapped_column(String(255), default="")

    # 我們是誰、憑什麼講這件事
    positioning: Mapped[str] = mapped_column(Text, default="")
    expertise: Mapped[str] = mapped_column(Text, default="")

    # 語氣與行文規則
    tone: Mapped[str] = mapped_column(Text, default="")
    writing_dos: Mapped[str] = mapped_column(Text, default="")
    writing_donts: Mapped[str] = mapped_column(Text, default="")
    cta: Mapped[str] = mapped_column(Text, default="")

    # [{key, label, description, depth, channels}]
    audiences: Mapped[list] = mapped_column(JSON, default=list)
    # [{key, label, description}] — 內容支柱，用來替選題分類
    pillars: Mapped[list] = mapped_column(JSON, default=list)

    weekly_target: Mapped[int] = mapped_column(Integer, default=3)

    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow
    )


IDEA_SOURCES = ["news", "manual"]
IDEA_STATUSES = ["BACKLOG", "PLANNED", "WRITING", "DONE", "DROPPED"]
CONTENT_TYPES = ["news", "analysis", "howto", "opinion", "case-study", "comparison", "checklist"]


class Idea(Base):
    """選題庫 —— 內容經營的規劃單位。

    兩種來源合流：時事（由 Topic 轉來）與手動輸入。
    行事曆排的是 Idea，不是 Topic —— 「事件」不等於「選題」。
    """

    __tablename__ = "ideas"

    id: Mapped[int] = mapped_column(primary_key=True)
    topic_id: Mapped[int | None] = mapped_column(ForeignKey("topics.id"), index=True)

    title: Mapped[str] = mapped_column(Text)
    angle: Mapped[str | None] = mapped_column(Text)  # 切入角度，決定文章跟別人有什麼不同
    rationale: Mapped[str | None] = mapped_column(Text)  # 為什麼這題值得寫

    source: Mapped[str] = mapped_column(String(16), default="manual", index=True)
    content_type: Mapped[str] = mapped_column(String(32), default="analysis")
    pillar: Mapped[str | None] = mapped_column(String(64), index=True)
    audience: Mapped[str | None] = mapped_column(String(64), index=True)

    status: Mapped[str] = mapped_column(String(16), default="BACKLOG", index=True)
    planned_for: Mapped[datetime | None] = mapped_column(UTCDateTime(), index=True)
    priority: Mapped[int] = mapped_column(Integer, default=50)

    keywords: Mapped[list] = mapped_column(JSON, default=list)
    notes: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow
    )

    topic: Mapped["Topic | None"] = relationship()
    articles: Mapped[list["Article"]] = relationship(back_populates="idea")


class Article(Base):
    """§14 Master Article + §16/§17 SEO/GEO Pack。"""

    __tablename__ = "articles"

    id: Mapped[int] = mapped_column(primary_key=True)
    topic_id: Mapped[int | None] = mapped_column(ForeignKey("topics.id"), index=True)
    idea_id: Mapped[int | None] = mapped_column(ForeignKey("ideas.id"), index=True)

    title: Mapped[str] = mapped_column(Text)
    slug: Mapped[str] = mapped_column(String(255), index=True)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", index=True)
    language: Mapped[str] = mapped_column(String(16), default="zh-TW")
    article_type: Mapped[str] = mapped_column(String(32), default="analysis")
    # 寫給誰看。三種受眾深度差很多，同一題可以各寫一篇。
    audience: Mapped[str | None] = mapped_column(String(64), index=True)
    pillar: Mapped[str | None] = mapped_column(String(64), index=True)

    body_md: Mapped[str] = mapped_column(Text, default="")
    tldr: Mapped[str | None] = mapped_column(Text)

    evidence_pack: Mapped[dict] = mapped_column(JSON, default=dict)  # §11
    seo_pack: Mapped[dict] = mapped_column(JSON, default=dict)  # §16
    geo_pack: Mapped[dict] = mapped_column(JSON, default=dict)  # §17
    structured_data: Mapped[dict] = mapped_column(JSON, default=dict)  # §18 JSON-LD

    # §19 四個分數
    seo_score: Mapped[int] = mapped_column(Integer, default=0)
    geo_score: Mapped[int] = mapped_column(Integer, default=0)
    evidence_score: Mapped[int] = mapped_column(Integer, default=0)
    freshness_score: Mapped[int] = mapped_column(Integer, default=0)

    word_count: Mapped[int] = mapped_column(Integer, default=0)
    scheduled_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow
    )

    topic: Mapped[Topic | None] = relationship(back_populates="articles")
    idea: Mapped[Idea | None] = relationship(back_populates="articles")
    claims: Mapped[list[Claim]] = relationship(back_populates="article", cascade="all, delete")
    channel_contents: Mapped[list["ChannelContent"]] = relationship(
        back_populates="article", cascade="all, delete"
    )


class ChannelContent(Base):
    """§20 Multi-channel Content — Master Article 的各平台版本。"""

    __tablename__ = "channel_contents"

    id: Mapped[int] = mapped_column(primary_key=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("articles.id"), index=True)
    channel: Mapped[str] = mapped_column(String(32))

    body: Mapped[str] = mapped_column(Text, default="")
    hashtags: Mapped[list] = mapped_column(JSON, default=list)
    slides: Mapped[list] = mapped_column(JSON, default=list)  # IG carousel
    status: Mapped[str] = mapped_column(String(32), default="DRAFT")
    scheduled_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    article: Mapped[Article] = relationship(back_populates="channel_contents")


class PublishingChannel(Base):
    """§34 Publishing Channels 設定。"""

    __tablename__ = "publishing_channels"

    id: Mapped[int] = mapped_column(primary_key=True)
    channel: Mapped[str] = mapped_column(String(32), unique=True)
    display_name: Mapped[str] = mapped_column(String(64))
    connected: Mapped[bool] = mapped_column(Boolean, default=False)
    auto_publish: Mapped[bool] = mapped_column(Boolean, default=False)
    require_approval: Mapped[bool] = mapped_column(Boolean, default=True)
    default_schedule: Mapped[str | None] = mapped_column(String(16))  # "09:00"
    include_link: Mapped[bool] = mapped_column(Boolean, default=True)
    include_research_data: Mapped[bool] = mapped_column(Boolean, default=True)
    include_sources: Mapped[bool] = mapped_column(Boolean, default=True)
    hashtags: Mapped[bool] = mapped_column(Boolean, default=True)
    ai_style: Mapped[str] = mapped_column(String(32), default="professional")


class ScheduledJob(Base):
    """§32 Scheduled Jobs Table。"""

    __tablename__ = "scheduled_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    job_type: Mapped[str] = mapped_column(String(32), default="article")  # monitor|article
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    schedule_type: Mapped[str] = mapped_column(String(16), default="daily")  # interval|daily|cron
    interval_value: Mapped[int | None] = mapped_column(Integer)
    interval_unit: Mapped[str | None] = mapped_column(String(16), default="hours")
    time_of_day: Mapped[str | None] = mapped_column(String(8))  # "09:00"
    weekdays: Mapped[list] = mapped_column(JSON, default=list)  # 0=Mon .. 6=Sun
    cron_expression: Mapped[str | None] = mapped_column(String(64))
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Taipei")

    lookback_hours: Mapped[int] = mapped_column(Integer, default=24)
    topics: Mapped[list] = mapped_column(JSON, default=list)
    minimum_trend_score: Mapped[int] = mapped_column(Integer, default=75)
    minimum_evidence_score: Mapped[int] = mapped_column(Integer, default=80)
    article_count: Mapped[int] = mapped_column(Integer, default=3)
    language: Mapped[str] = mapped_column(String(16), default="zh-TW")
    article_type: Mapped[str] = mapped_column(String(32), default="analysis")
    auto_publish: Mapped[bool] = mapped_column(Boolean, default=False)

    # §25 Trigger Automation
    trigger_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    trigger_rules: Mapped[dict] = mapped_column(JSON, default=dict)

    next_run_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_run_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow
    )

    runs: Mapped[list["JobRun"]] = relationship(back_populates="job", cascade="all, delete")


class JobRun(Base):
    """§33 Run History。"""

    __tablename__ = "job_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("scheduled_jobs.id"), index=True)
    job_name: Mapped[str] = mapped_column(String(120), default="manual")

    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    status: Mapped[str] = mapped_column(String(32), default="RUNNING")

    topics_found: Mapped[int] = mapped_column(Integer, default=0)
    topics_selected: Mapped[int] = mapped_column(Integer, default=0)
    articles_generated: Mapped[int] = mapped_column(Integer, default=0)
    draft_count: Mapped[int] = mapped_column(Integer, default=0)
    published_count: Mapped[int] = mapped_column(Integer, default=0)

    ai_tokens: Mapped[int] = mapped_column(Integer, default=0)
    ai_cost: Mapped[float] = mapped_column(Float, default=0.0)
    errors: Mapped[list] = mapped_column(JSON, default=list)
    log: Mapped[list] = mapped_column(JSON, default=list)

    job: Mapped[ScheduledJob | None] = relationship(back_populates="runs")


class AIUsage(Base):
    """§28 成本控制紀錄。"""

    __tablename__ = "ai_usage"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("job_runs.id"), index=True)
    task: Mapped[str] = mapped_column(String(32))  # research|writer|seo|geo|channel
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(64))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class AppSetting(Base):
    """§28 AI Settings — key/value 設定表。"""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON, default=dict)
