import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { PageHeader } from "../components/Layout";
import { CONTENT_TYPES, audienceLabel, pillarLabel } from "../components/content";
import { QualityScore } from "../components/scores";
import {
  Card,
  Chip,
  EmptyState,
  ErrorNote,
  Segmented,
  Spinner,
  StatusBadge,
  relativeTime,
} from "../components/ui";
import { api } from "../lib/api";

const FILTERS = [
  { key: "", label: "全部" },
  { key: "DRAFT", label: "草稿" },
  { key: "REVIEW", label: "待審核" },
  { key: "APPROVED", label: "已核准" },
  { key: "SCHEDULED", label: "已排程" },
  { key: "PUBLISHED", label: "已發布" },
];

export default function ArticlesPage() {
  const [status, setStatus] = useState("");
  const { data: brand } = useQuery({ queryKey: ["brand"], queryFn: api.brand });
  const { data, isLoading, error } = useQuery({
    queryKey: ["articles", status],
    queryFn: () => api.articles(status || undefined),
  });

  return (
    <>
      <PageHeader title="文章" subtitle="Master Article 與各渠道版本，依 §35 狀態流轉" />

      <div className="page-body stack">
        <Segmented value={status} options={FILTERS} onChange={setStatus} />

        {error && <ErrorNote error={error} />}
        {isLoading && <Spinner />}

        {data && data.length === 0 && (
          <Card>
            <EmptyState
              title="沒有文章"
              hint="從選題庫挑一題按下「產生文章」，或在自動化執行每日產文排程。"
              action={
                <Link to="/ideas" className="btn btn-primary">
                  前往選題庫
                </Link>
              }
            />
          </Card>
        )}

        {data && data.length > 0 && (
          <div className="stack-sm">
            {data.map((a) => (
              <Link key={a.id} to={`/articles/${a.id}`} className="card card-pad">
                <div className="row row-top row-wrap" style={{ gap: "var(--s5)" }}>
                  <div className="grow">
                    <div className="row row-wrap" style={{ gap: 8 }}>
                      <StatusBadge status={a.status} />
                      <Chip>{CONTENT_TYPES[a.article_type] ?? a.article_type}</Chip>
                      {a.pillar && <Chip>{pillarLabel(brand, a.pillar)}</Chip>}
                      {a.audience && <Chip tone="accent">給{audienceLabel(brand, a.audience)}</Chip>}
                      <span className="xs muted">{a.word_count} 字</span>
                    </div>

                    <p className="body-strong clamp-2" style={{ marginTop: 8 }}>
                      {a.title}
                    </p>
                    {a.tldr && (
                      <p className="xs muted clamp-2" style={{ marginTop: 4 }}>
                        {a.tldr}
                      </p>
                    )}
                    <p className="xs muted" style={{ marginTop: 8 }}>
                      建立 {relativeTime(a.created_at)}
                      {a.published_at && ` · 發布 ${relativeTime(a.published_at)}`}
                    </p>
                  </div>

                  <div className="grid grid-4 shrink-0" style={{ width: 320, gap: "var(--s4)" }}>
                    <QualityScore kind="seo" value={a.seo_score} />
                    <QualityScore kind="geo" value={a.geo_score} />
                    <QualityScore kind="evidence" value={a.evidence_score} />
                    <QualityScore kind="freshness" value={a.freshness_score} />
                  </div>
                </div>
              </Link>
            ))}
          </div>
        )}
      </div>
    </>
  );
}
