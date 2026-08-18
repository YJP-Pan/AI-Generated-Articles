import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { PageHeader } from "../components/Layout";
import { StatTile, TrendScoreBadge, TrendScoreGrid } from "../components/scores";
import {
  Card,
  Chip,
  EmptyState,
  ErrorNote,
  SectionTitle,
  Spinner,
  StatusBadge,
  relativeTime,
} from "../components/ui";
import { api } from "../lib/api";

export default function DashboardPage() {
  const qc = useQueryClient();
  const { data, isLoading, error } = useQuery({
    queryKey: ["dashboard"],
    queryFn: api.dashboard,
    refetchInterval: 30_000,
  });

  const refresh = useMutation({ mutationFn: api.refreshTopics, onSuccess: () => qc.invalidateQueries() });

  return (
    <>
      <PageHeader
        title="情報總覽"
        subtitle="選題的素材來源。要看發文計畫請到「內容行事曆」。"
        actions={
          <button className="btn btn-primary" onClick={() => refresh.mutate()} disabled={refresh.isPending}>
            {refresh.isPending ? "收集中…" : "↻ 收集情報"}
          </button>
        }
      />

      <div className="page-body stack">
        {refresh.isSuccess && (
          <p className="note note-good xs">
            新增 {refresh.data.new_items} 筆情報，更新 {refresh.data.topics_updated} 個主題。
          </p>
        )}
        {error && <ErrorNote error={error} />}
        {isLoading && <Spinner />}

        {data && (
          <>
            <section className="grid grid-4">
              <StatTile label="追蹤中主題" value={data.topic_count} sub="已完成分群與計分" />
              <StatTile
                label="待處理草稿"
                value={data.draft_count}
                sub="Draft + Review"
                tone={data.draft_count > 0 ? "warn" : "default"}
              />
              <StatTile label="已發布" value={data.published_count} sub={`累計 ${data.article_count} 篇`} />
              <StatTile
                label="今日 AI 成本"
                value={`$${data.cost_today.toFixed(2)}`}
                sub={`本月 $${data.cost_month.toFixed(2)} · ${data.tokens_today.toLocaleString()} tokens`}
                tone="accent"
              />
            </section>

            <section>
              <SectionTitle
                title="Trending"
                hint="只顯示有媒體報導或已列入 CISA KEV 的事件"
                action={
                  <Link to="/topics" className="xs">
                    查看全部 →
                  </Link>
                }
              />
              {data.trending_topics.length === 0 ? (
                <Card>
                  <EmptyState
                    title="還沒有情報"
                    hint="先到設定加入情報來源，再按「收集情報」。"
                    action={
                      <Link to="/setup" className="btn btn-primary">
                        前往設定
                      </Link>
                    }
                  />
                </Card>
              ) : (
                <div className="grid grid-2">
                  {data.trending_topics.slice(0, 6).map((t) => (
                    <Link key={t.id} to={`/topics/${t.id}`} className="card card-pad">
                      <div className="row row-top" style={{ gap: "var(--s5)" }}>
                        <TrendScoreBadge score={t.trend_score} />
                        <div className="grow">
                          <p className="body-strong clamp-2">{t.title}</p>
                          <div className="row row-wrap" style={{ gap: 6, marginTop: 8 }}>
                            {t.in_kev && <Chip tone="danger">CISA KEV</Chip>}
                            {t.cves.slice(0, 2).map((c) => (
                              <Chip key={c} mono>
                                {c}
                              </Chip>
                            ))}
                            {t.epss !== null && <Chip tone="warn">EPSS {(t.epss * 100).toFixed(1)}%</Chip>}
                            <span className="xs muted">
                              {t.editorial_source_count > 0
                                ? `${t.editorial_source_count} 家報導`
                                : "尚無媒體報導"}
                            </span>
                          </div>
                          <div style={{ marginTop: "var(--s4)" }}>
                            <TrendScoreGrid topic={t} compact />
                          </div>
                        </div>
                      </div>
                    </Link>
                  ))}
                </div>
              )}
            </section>

            <div className="grid grid-2" style={{ gap: "var(--s6)" }}>
              <section>
                <SectionTitle
                  title="最新文章"
                  action={
                    <Link to="/articles" className="xs">
                      全部 →
                    </Link>
                  }
                />
                <Card padded={false}>
                  {data.recent_articles.length === 0 ? (
                    <EmptyState title="尚未產生文章" />
                  ) : (
                    <ul className="divide">
                      {data.recent_articles.map((a) => (
                        <li key={a.id}>
                          <Link to={`/articles/${a.id}`} className="list-row">
                            <div className="grow">
                              <p className="sm truncate" style={{ color: "var(--fg)" }}>
                                {a.title}
                              </p>
                              <p className="xs muted" style={{ marginTop: 2 }}>
                                {relativeTime(a.created_at)} · {a.word_count} 字
                              </p>
                            </div>
                            <span className="xs muted num shrink-0">
                              S{a.seo_score} G{a.geo_score} E{a.evidence_score}
                            </span>
                            <StatusBadge status={a.status} />
                          </Link>
                        </li>
                      ))}
                    </ul>
                  )}
                </Card>
              </section>

              <section>
                <SectionTitle
                  title="執行紀錄"
                  action={
                    <Link to="/automations" className="xs">
                      全部 →
                    </Link>
                  }
                />
                <Card padded={false}>
                  {data.recent_runs.length === 0 ? (
                    <EmptyState title="尚無執行紀錄" />
                  ) : (
                    <ul className="divide">
                      {data.recent_runs.map((r) => (
                        <li className="list-row" key={r.id}>
                          <div className="grow">
                            <p className="sm truncate" style={{ color: "var(--fg)" }}>
                              Run #{r.id} · {r.job_name}
                            </p>
                            <p className="xs muted" style={{ marginTop: 2 }}>
                              {relativeTime(r.started_at)} · 主題 {r.topics_found} → 選 {r.topics_selected} →
                              文章 {r.articles_generated} · ${r.ai_cost.toFixed(3)}
                            </p>
                          </div>
                          <StatusBadge status={r.status} />
                        </li>
                      ))}
                    </ul>
                  )}
                </Card>
              </section>
            </div>

            <section>
              <SectionTitle title="來源健康度" hint="任何來源失敗都不會中斷其他來源的收集" />
              <Card padded={false}>
                {data.source_health.length === 0 ? (
                  <EmptyState
                    title="還沒有情報來源"
                    action={
                      <Link to="/setup" className="btn">
                        前往設定
                      </Link>
                    }
                  />
                ) : (
                  <ul className="divide">
                    {data.source_health.map((s) => (
                      <li className="list-row" key={s.id}>
                        <span
                          className={`dot ${!s.enabled ? "dot-off" : s.last_error ? "dot-danger" : "dot-good"}`}
                          aria-hidden
                        />
                        <span className="sm shrink-0 truncate" style={{ width: 180, color: "var(--fg)" }}>
                          {s.name}
                        </span>
                        <Chip>Tier {s.tier}</Chip>
                        <span className="xs muted grow truncate">
                          {!s.enabled ? "已停用" : s.last_error ? `錯誤：${s.last_error}` : "正常"}
                        </span>
                        <span className="xs muted shrink-0">{relativeTime(s.last_fetched_at)}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            </section>
          </>
        )}
      </div>
    </>
  );
}
