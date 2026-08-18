import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";

import { PageHeader } from "../components/Layout";
import { StatTile, TrendScoreBadge, TrendScoreGrid } from "../components/scores";
import {
  Card,
  Chip,
  EmptyState,
  ErrorNote,
  SectionTitle,
  Spinner,
  formatDateTime,
  relativeTime,
  PageError,
} from "../components/ui";
import { api } from "../lib/api";

/** §7 Evidence Type 的顯示規則：FORECAST 一定要看起來像預測，不能被誤讀為事實。 */
const EVIDENCE_TONE: Record<string, "neutral" | "accent" | "good" | "warn" | "danger"> = {
  FACT: "good",
  OBSERVATION: "accent",
  SURVEY: "accent",
  FORECAST: "warn",
  MARKET_FORECAST: "warn",
  PREDICTION_MODEL: "warn",
  THREAT_INTELLIGENCE: "danger",
  VENDOR_CLAIM: "neutral",
  EXPERT_OPINION: "neutral",
};

export default function TopicDetailPage() {
  const { id } = useParams();
  const topicId = Number(id);
  const qc = useQueryClient();
  const navigate = useNavigate();

  const { data: topic, isLoading, error, refetch } = useQuery({
    queryKey: ["topic", topicId],
    queryFn: () => api.topic(topicId),
  });

  const generate = useMutation({
    mutationFn: () => api.generateArticle({ topic_id: topicId }),
    onSuccess: (article) => {
      qc.invalidateQueries();
      navigate(`/articles/${article.id}`);
    },
  });

  const rescore = useMutation({
    mutationFn: () => api.rescoreTopic(topicId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["topic", topicId] }),
  });

  if (error) return <PageError error={error} onRetry={() => refetch()} />;
  if (isLoading) return <Spinner />;
  if (error)
    return (
      <div className="page-body">
        <ErrorNote error={error} />
      </div>
    );
  if (!topic) return null;

  return (
    <>
      <PageHeader
        title="主題詳情"
        subtitle={topic.title}
        actions={
          <>
            <button className="btn" onClick={() => rescore.mutate()} disabled={rescore.isPending}>
              重新計分
            </button>
            <button
              className="btn btn-primary"
              onClick={() => generate.mutate()}
              disabled={generate.isPending}
            >
              {generate.isPending ? "生成中…（約 1–3 分鐘）" : "轉成選題並產文"}
            </button>
          </>
        }
      />

      <div className="page-body stack">
        {generate.isError && <ErrorNote error={generate.error} />}
        {generate.isPending && (
          <div className="note note-accent xs">
            正在執行：轉成選題 → Research → Evidence 驗證 → 撰寫 → SEO → GEO → 渠道轉換。請勿關閉頁面。
          </div>
        )}

        {topic.article_ids.length > 0 && (
          <div className="note xs row row-wrap" style={{ gap: 8 }}>
            <span className="muted">此主題已有文章：</span>
            {topic.article_ids.map((aid) => (
              <Link key={aid} to={`/articles/${aid}`}>
                #{aid}
              </Link>
            ))}
          </div>
        )}

        <section className="grid" style={{ gridTemplateColumns: "220px 1fr" }}>
          <Card>
            <div
              style={{ display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", height: "100%" }}
            >
              <TrendScoreBadge score={topic.trend_score} size="lg" />
              <p className="xs muted" style={{ marginTop: 12, textAlign: "center" }}>
                熱度 35% · 影響 30%
                <br />
                台灣 20% · 戰略 15%
              </p>
            </div>
          </Card>

          <Card>
            <SectionTitle title="Trend Engine 分數" hint="四個維度各自獨立，不合併成單一熱度指標" />
            <TrendScoreGrid topic={topic} />
          </Card>
        </section>

        <section className="grid grid-4">
          <StatTile label="CVSS" value={topic.cvss ?? "—"} sub="漏洞嚴重度" />
          <StatTile
            label="EPSS"
            value={topic.epss !== null ? `${(topic.epss * 100).toFixed(1)}%` : "—"}
            sub="30 天內遭利用機率"
            tone={topic.epss !== null && topic.epss > 0.3 ? "warn" : "default"}
          />
          <StatTile
            label="CISA KEV"
            value={topic.in_kev ? "已收錄" : "未收錄"}
            sub={topic.in_kev ? "已確認遭實際利用" : "尚未列入目錄"}
            tone={topic.in_kev ? "warn" : "default"}
          />
          <StatTile
            label="媒體報導"
            value={`${topic.editorial_source_count} 家`}
            sub={`共 ${topic.source_count} 個來源提及`}
          />
        </section>

        <section>
          <SectionTitle title="實體" hint="Normalize 階段自動抽取，供 GEO Entity Layer 使用" />
          <Card>
            <div className="grid grid-4">
              {(
                [
                  ["CVE", topic.cves, true],
                  ["廠商", topic.vendors, false],
                  ["產品", topic.products, false],
                  ["關鍵字", topic.keywords, false],
                ] as [string, string[], boolean][]
              ).map(([label, values, mono]) => (
                <div key={label}>
                  <p className="label">{label}</p>
                  <div className="row row-wrap" style={{ gap: 5 }}>
                    {values.length === 0 ? (
                      <span className="xs muted">—</span>
                    ) : (
                      values.map((v) => (
                        <Chip key={v} mono={mono}>
                          {v}
                        </Chip>
                      ))
                    )}
                  </div>
                </div>
              ))}
            </div>
          </Card>
        </section>

        <section>
          <SectionTitle
            title="Evidence"
            hint="§8 結構化證據庫。每筆都標註 Evidence Type 與可信度，FORECAST 不可被當成既成事實。"
          />
          <Card padded={false}>
            {topic.evidence.length === 0 ? (
              <EmptyState
                title="尚未建立證據"
                hint="Evidence 由 Research Agent 在產生文章時建立。技術事實（KEV / EPSS）會自動成為一手證據。"
              />
            ) : (
              <ul className="divide">
                {topic.evidence.map((e) => (
                  <li key={e.id} style={{ padding: "var(--s4) var(--s5)" }}>
                    <div className="row row-wrap" style={{ gap: 8 }}>
                      <Chip mono>{e.evidence_key}</Chip>
                      <Chip tone={EVIDENCE_TONE[e.evidence_type] ?? "neutral"}>{e.evidence_type}</Chip>
                      <span className="sm body-strong">{e.publisher}</span>
                      {e.report && <span className="xs muted">· {e.report}</span>}
                      {e.primary_source && <Chip tone="good">一手來源</Chip>}
                      <span className="xs muted num" style={{ marginLeft: "auto" }}>
                        可信度 {e.confidence}
                      </span>
                    </div>
                    <p className="sm" style={{ marginTop: 7 }}>
                      {e.metric}
                    </p>
                    {e.statement && (
                      <p className="xs muted" style={{ marginTop: 4 }}>
                        {e.statement}
                      </p>
                    )}
                    {e.source_url && (
                      <a
                        href={e.source_url}
                        target="_blank"
                        rel="noreferrer"
                        className="xs"
                        style={{ display: "inline-block", marginTop: 4, wordBreak: "break-all" }}
                      >
                        {e.source_url}
                      </a>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </section>

        <section>
          <SectionTitle
            title={`情報來源 (${topic.mentions.length})`}
            hint={`首次發現 ${formatDateTime(topic.first_seen_at)}`}
          />
          <Card padded={false}>
            <ul className="divide">
              {topic.mentions.map((m) => (
                <li key={m.id} style={{ padding: "var(--s4) var(--s5)" }}>
                  <a href={m.url} target="_blank" rel="noreferrer" className="sm clamp-2">
                    {m.title}
                  </a>
                  <div className="row row-wrap xs muted" style={{ gap: 10, marginTop: 5 }}>
                    <Chip>{m.source_name}</Chip>
                    <span>{relativeTime(m.published_at)}</span>
                    {m.engagement > 0 && <span>互動 {m.engagement}</span>}
                  </div>
                </li>
              ))}
            </ul>
          </Card>
        </section>
      </div>
    </>
  );
}
