export interface Topic {
  id: number;
  title: string;
  summary: string | null;
  category: string;
  cves: string[];
  vendors: string[];
  products: string[];
  keywords: string[];
  hot_score: number;
  security_impact_score: number;
  taiwan_relevance_score: number;
  strategic_relevance_score: number;
  trend_score: number;
  cvss: number | null;
  epss: number | null;
  in_kev: boolean;
  exploitation_status: string;
  patch_available: boolean | null;
  source_count: number;
  editorial_source_count: number;
  first_seen_at: string;
  last_updated_at: string;
}

export interface Mention {
  id: number;
  title: string;
  url: string;
  summary: string | null;
  published_at: string | null;
  engagement: number;
  source_name: string;
}

export interface Evidence {
  id: number;
  evidence_key: string;
  publisher: string;
  report: string | null;
  metric: string;
  value: number | null;
  unit: string | null;
  statement: string | null;
  evidence_type: string;
  confidence: number;
  primary_source: boolean;
  tags: string[];
  source_url: string | null;
}

export interface TopicDetail extends Topic {
  mentions: Mention[];
  evidence: Evidence[];
  article_ids: number[];
}

export interface Claim {
  id: number;
  claim_id: string;
  claim: string;
  evidence_keys: string[];
  confidence: number;
  primary_source: boolean;
}

export interface ChannelContent {
  id: number;
  channel: string;
  body: string;
  hashtags: string[];
  slides: { index: number; title: string; body: string }[];
  status: string;
  scheduled_at: string | null;
  published_at: string | null;
}

export interface Audience {
  key: string;
  label: string;
  description: string;
  depth: string;
  channels: string[];
}

export interface Pillar {
  key: string;
  label: string;
  description: string;
}

export interface Brand {
  name: string;
  tagline: string;
  website: string;
  positioning: string;
  expertise: string;
  tone: string;
  writing_dos: string;
  writing_donts: string;
  cta: string;
  audiences: Audience[];
  pillars: Pillar[];
  weekly_target: number;
  configured: boolean;
  missing: string[];
}

export interface SetupStatus {
  brand_configured: boolean;
  brand_missing: string[];
  source_count: number;
  channel_count: number;
  job_count: number;
  idea_count: number;
}

export interface BlockedSource {
  reason: string;
  kind: "permanent" | "transient";
  url: string;
}

export interface SourceCatalogueItem {
  name: string;
  kind: string;
  url: string;
  tier: number;
  added: boolean;
}

export interface ChannelCatalogueItem {
  channel: string;
  display_name: string;
  default_schedule: string;
  note: string;
  added: boolean;
}

export interface CustomSourceIn {
  name: string;
  url: string;
  kind: string;
  tier: number;
  min_lookback_hours?: number | null;
}

export interface SourceTestResult {
  ok: boolean;
  message: string;
  item_count: number;
  samples: string[];
  newest_hours_ago: number | null;
}

export interface Suggestions {
  audiences: Audience[];
  pillars: Pillar[];
  tones: { key: string; label: string; tone: string; writing_dos: string; writing_donts: string }[];
  jobs: { key: string; label: string; description: string }[];
}

export interface Idea {
  id: number;
  topic_id: number | null;
  title: string;
  angle: string | null;
  rationale: string | null;
  source: "news" | "manual";
  content_type: string;
  pillar: string | null;
  audience: string | null;
  status: string;
  planned_for: string | null;
  priority: number;
  keywords: string[];
  notes: string | null;
  created_at: string;
  article_ids: number[];
}

export interface CalendarEntry {
  kind: "idea" | "article";
  id: number;
  date: string;
  title: string;
  status: string;
  source: string | null;
  content_type: string | null;
  pillar: string | null;
  audience: string | null;
  channel: string | null;
  article_id: number | null;
}

export interface CalendarData {
  entries: CalendarEntry[];
  weekly_target: number;
  backlog_count: number;
  unplanned_count: number;
}

export interface Article {
  id: number;
  topic_id: number | null;
  idea_id: number | null;
  audience: string | null;
  pillar: string | null;
  title: string;
  slug: string;
  status: string;
  language: string;
  article_type: string;
  tldr: string | null;
  seo_score: number;
  geo_score: number;
  evidence_score: number;
  freshness_score: number;
  word_count: number;
  scheduled_at: string | null;
  published_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ArticleDetail extends Article {
  body_md: string;
  evidence_pack: Record<string, unknown>;
  seo_pack: Record<string, unknown>;
  geo_pack: Record<string, unknown>;
  structured_data: Record<string, unknown>;
  claims: Claim[];
  channel_contents: ChannelContent[];
}

export type SourceHealth = "ok" | "error" | "never" | "stale" | "empty" | "disabled";

export interface Source {
  id: number;
  name: string;
  kind: string;
  url: string;
  tier: number;
  enabled: boolean;
  last_fetched_at: string | null;
  last_error: string | null;
  health: SourceHealth;
  health_message: string;
  item_count: number;
}

export interface JobRun {
  id: number;
  job_id: number | null;
  job_name: string;
  started_at: string;
  finished_at: string | null;
  status: string;
  topics_found: number;
  topics_selected: number;
  articles_generated: number;
  draft_count: number;
  published_count: number;
  ai_tokens: number;
  ai_cost: number;
  errors: { stage: string; message: string }[];
  log: { at: string; stage: string; message: string }[];
}

export interface ScheduledJob {
  id: number;
  name: string;
  job_type: string;
  enabled: boolean;
  schedule_type: string;
  interval_value: number | null;
  interval_unit: string | null;
  time_of_day: string | null;
  weekdays: number[];
  cron_expression: string | null;
  timezone: string;
  lookback_hours: number;
  topics: string[];
  minimum_trend_score: number;
  minimum_evidence_score: number;
  article_count: number;
  language: string;
  article_type: string;
  auto_publish: boolean;
  trigger_enabled: boolean;
  trigger_rules: Record<string, number>;
  next_run_at: string | null;
  last_run_at: string | null;
  created_at: string;
}

export interface PublishingChannel {
  id: number;
  channel: string;
  display_name: string;
  connected: boolean;
  auto_publish: boolean;
  require_approval: boolean;
  default_schedule: string | null;
  include_link: boolean;
  include_research_data: boolean;
  include_sources: boolean;
  hashtags: boolean;
  ai_style: string;
}

export interface AISettings {
  provider: string;
  research_model: string;
  writer_model: string;
  fact_check_model: string;
  web_search: boolean;
  research_depth: string;
  maximum_sources: number;
  minimum_primary_sources: number;
  max_cost_per_job: number;
  daily_budget: number;
  monthly_budget: number;
  has_api_key: boolean;
  active_provider: string;
  active_provider_label: string;
  available_models: { id: string; label: string }[];
}

export interface Dashboard {
  trending_topics: Topic[];
  recent_articles: Article[];
  recent_runs: JobRun[];
  topic_count: number;
  article_count: number;
  draft_count: number;
  published_count: number;
  cost_today: number;
  cost_month: number;
  tokens_today: number;
  source_health: Source[];
}
