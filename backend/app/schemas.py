"""Pydantic schemas — API 的輸入輸出契約。"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Sources ---------------------------------------------------------------- #

class SourceOut(ORMModel):
    id: int
    name: str
    kind: str
    url: str
    tier: int
    enabled: bool
    last_fetched_at: datetime | None
    last_error: str | None
    # 衍生欄位：ok | error | never | stale | empty | disabled
    health: str = "ok"
    health_message: str = ""
    item_count: int = 0


class SourceUpdate(BaseModel):
    enabled: bool | None = None


# --- Topics ----------------------------------------------------------------- #

class TopicOut(ORMModel):
    id: int
    title: str
    summary: str | None
    category: str
    cves: list[str]
    vendors: list[str]
    products: list[str]
    keywords: list[str]
    hot_score: float
    security_impact_score: float
    taiwan_relevance_score: float
    strategic_relevance_score: float
    trend_score: float
    cvss: float | None
    epss: float | None
    in_kev: bool
    exploitation_status: str
    patch_available: bool | None
    source_count: int
    editorial_source_count: int
    first_seen_at: datetime
    last_updated_at: datetime


class MentionOut(ORMModel):
    id: int
    title: str
    url: str
    summary: str | None
    published_at: datetime | None
    engagement: int
    source_name: str = ""


class EvidenceOut(ORMModel):
    id: int
    evidence_key: str
    publisher: str
    report: str | None
    metric: str
    value: float | None
    unit: str | None
    statement: str | None
    evidence_type: str
    confidence: int
    primary_source: bool
    tags: list[str]
    source_url: str | None


class TopicDetailOut(TopicOut):
    mentions: list[MentionOut] = []
    evidence: list[EvidenceOut] = []
    article_ids: list[int] = []


# --- Articles --------------------------------------------------------------- #

class ClaimOut(ORMModel):
    id: int
    claim_id: str
    claim: str
    evidence_keys: list[str]
    confidence: int
    primary_source: bool


class ChannelContentOut(ORMModel):
    id: int
    channel: str
    body: str
    hashtags: list[str]
    slides: list[dict]
    status: str
    scheduled_at: datetime | None
    published_at: datetime | None


# --- Brand ------------------------------------------------------------------ #

class Audience(BaseModel):
    key: str
    label: str
    description: str = ""
    depth: str = ""
    channels: list[str] = []


class Pillar(BaseModel):
    key: str
    label: str
    description: str = ""


class BrandOut(ORMModel):
    name: str
    tagline: str
    website: str
    positioning: str
    expertise: str
    tone: str
    writing_dos: str
    writing_donts: str
    cta: str
    audiences: list[Audience]
    pillars: list[Pillar]
    weekly_target: int
    configured: bool = False
    missing: list[str] = []


class BrandUpdate(BaseModel):
    name: str | None = None
    tagline: str | None = None
    website: str | None = None
    positioning: str | None = None
    expertise: str | None = None
    tone: str | None = None
    writing_dos: str | None = None
    writing_donts: str | None = None
    cta: str | None = None
    audiences: list[Audience] | None = None
    pillars: list[Pillar] | None = None
    weekly_target: int | None = None


# --- Ideas ------------------------------------------------------------------- #

class IdeaOut(ORMModel):
    id: int
    topic_id: int | None
    title: str
    angle: str | None
    rationale: str | None
    source: str
    content_type: str
    pillar: str | None
    audience: str | None
    status: str
    planned_for: datetime | None
    priority: int
    keywords: list[str]
    notes: str | None
    created_at: datetime
    article_ids: list[int] = []


class IdeaIn(BaseModel):
    title: str
    angle: str | None = None
    rationale: str | None = None
    content_type: str = "analysis"
    pillar: str | None = None
    audience: str | None = None
    keywords: list[str] = []
    notes: str | None = None
    planned_for: datetime | None = None


class IdeaUpdate(BaseModel):
    title: str | None = None
    angle: str | None = None
    rationale: str | None = None
    content_type: str | None = None
    pillar: str | None = None
    audience: str | None = None
    status: str | None = None
    planned_for: datetime | None = None
    priority: int | None = None
    keywords: list[str] | None = None
    notes: str | None = None


class CalendarEntry(BaseModel):
    kind: str  # "idea" | "article"
    id: int
    date: datetime
    title: str
    status: str
    source: str | None = None
    content_type: str | None = None
    pillar: str | None = None
    audience: str | None = None
    channel: str | None = None
    article_id: int | None = None


class CalendarOut(BaseModel):
    entries: list[CalendarEntry]
    weekly_target: int
    backlog_count: int
    unplanned_count: int


class ArticleListOut(ORMModel):
    id: int
    topic_id: int | None
    idea_id: int | None
    title: str
    audience: str | None
    pillar: str | None
    slug: str
    status: str
    language: str
    article_type: str
    tldr: str | None
    seo_score: int
    geo_score: int
    evidence_score: int
    freshness_score: int
    word_count: int
    scheduled_at: datetime | None
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ArticleDetailOut(ArticleListOut):
    body_md: str
    evidence_pack: dict
    seo_pack: dict
    geo_pack: dict
    structured_data: dict
    claims: list[ClaimOut] = []
    channel_contents: list[ChannelContentOut] = []


class ArticleUpdate(BaseModel):
    title: str | None = None
    body_md: str | None = None
    tldr: str | None = None
    status: str | None = None
    scheduled_at: datetime | None = None


class GenerateRequest(BaseModel):
    """從選題產文。也接受 topic_id，會先自動轉成選題。"""

    idea_id: int | None = None
    topic_id: int | None = None
    language: str = "zh-TW"
    audience: str | None = None


class PublishRequest(BaseModel):
    channel: str
    schedule_at: datetime | None = None


# --- Jobs ------------------------------------------------------------------- #

class ScheduledJobIn(BaseModel):
    name: str
    job_type: str = "article"
    enabled: bool = True
    schedule_type: str = "daily"
    interval_value: int | None = None
    interval_unit: str | None = "hours"
    time_of_day: str | None = "09:00"
    weekdays: list[int] = []
    cron_expression: str | None = None
    timezone: str = "Asia/Taipei"
    lookback_hours: int = 24
    topics: list[str] = []
    minimum_trend_score: int = 75
    minimum_evidence_score: int = 80
    article_count: int = 3
    language: str = "zh-TW"
    article_type: str = "analysis"
    auto_publish: bool = False
    trigger_enabled: bool = False
    trigger_rules: dict = Field(default_factory=dict)


class ScheduledJobOut(ORMModel, ScheduledJobIn):
    id: int
    next_run_at: datetime | None
    last_run_at: datetime | None
    created_at: datetime


class JobRunOut(ORMModel):
    id: int
    job_id: int | None
    job_name: str
    started_at: datetime
    finished_at: datetime | None
    status: str
    topics_found: int
    topics_selected: int
    articles_generated: int
    draft_count: int
    published_count: int
    ai_tokens: int
    ai_cost: float
    errors: list[dict]
    log: list[dict]


# --- Channels & Settings ---------------------------------------------------- #

class PublishingChannelOut(ORMModel):
    id: int
    channel: str
    display_name: str
    connected: bool
    auto_publish: bool
    require_approval: bool
    default_schedule: str | None
    include_link: bool
    include_research_data: bool
    include_sources: bool
    hashtags: bool
    ai_style: str


class PublishingChannelUpdate(BaseModel):
    connected: bool | None = None
    auto_publish: bool | None = None
    require_approval: bool | None = None
    default_schedule: str | None = None
    include_link: bool | None = None
    include_research_data: bool | None = None
    include_sources: bool | None = None
    hashtags: bool | None = None
    ai_style: str | None = None


class AISettings(BaseModel):
    """§28 AI Settings。"""

    provider: str = "anthropic"
    research_model: str = ""
    writer_model: str = ""
    fact_check_model: str = ""
    web_search: bool = True
    research_depth: str = "standard"  # quick | standard | deep
    maximum_sources: int = 25
    minimum_primary_sources: int = 2
    max_cost_per_job: float = 5.0
    daily_budget: float = 20.0
    monthly_budget: float = 300.0
    has_api_key: bool = False
    active_provider: str = "mock"
    # 唯讀：由後端依 active_provider 供給，前端不硬寫模型名
    active_provider_label: str = ""
    available_models: list[dict[str, str]] = Field(default_factory=list)


# --- Dashboard -------------------------------------------------------------- #

class DashboardStats(BaseModel):
    trending_topics: list[TopicOut]
    recent_articles: list[ArticleListOut]
    recent_runs: list[JobRunOut]
    topic_count: int
    article_count: int
    draft_count: int
    published_count: int
    cost_today: float
    cost_month: float
    tokens_today: int
    source_health: list[SourceOut]
