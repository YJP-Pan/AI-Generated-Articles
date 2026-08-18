import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { PageHeader } from "../components/Layout";
import { ScoreBar, TrendScoreBadge } from "../components/scores";
import { Card, Chip, EmptyState, ErrorNote, Segmented, Spinner, relativeTime } from "../components/ui";
import { api } from "../lib/api";

const SORTS = [
  { key: "trend", label: "綜合" },
  { key: "hot", label: "熱度" },
  { key: "impact", label: "影響" },
  { key: "taiwan", label: "台灣" },
  { key: "strategic", label: "戰略" },
  { key: "recent", label: "最新" },
];

const CATEGORIES = [
  { key: "", label: "全部" },
  { key: "vulnerability", label: "漏洞" },
  { key: "ransomware", label: "勒索" },
  { key: "ai-security", label: "AI" },
  { key: "threat-intelligence", label: "威脅情報" },
  { key: "data-breach", label: "外洩" },
  { key: "supply-chain", label: "供應鏈" },
  { key: "malware", label: "惡意程式" },
];

export default function TopicsPage() {
  const qc = useQueryClient();
  const [sort, setSort] = useState("trend");
  const [category, setCategory] = useState("");
  const [minScore, setMinScore] = useState(0);
  const [newsworthy, setNewsworthy] = useState(true);

  const { data, isLoading, error } = useQuery({
    queryKey: ["topics", sort, category, minScore, newsworthy],
    queryFn: () =>
      api.topics({ sort, category: category || undefined, min_score: minScore, limit: 100, newsworthy }),
  });

  const refresh = useMutation({ mutationFn: api.refreshTopics, onSuccess: () => qc.invalidateQueries() });

  return (
    <>
      <PageHeader
        title="情報主題"
        subtitle="去重與分群後的事件，四個分數各自獨立評估"
        actions={
          <button className="btn btn-primary" onClick={() => refresh.mutate()} disabled={refresh.isPending}>
            {refresh.isPending ? "收集中…" : "↻ 收集情報"}
          </button>
        }
      />

      <div className="page-body stack">
        {/* 篩選列固定在資料上方一列 */}
        <div className="row row-wrap" style={{ gap: "var(--s5)" }}>
          <div className="row" style={{ gap: 8 }}>
            <span className="xs muted">排序</span>
            <Segmented value={sort} options={SORTS} onChange={setSort} />
          </div>
          <div className="row" style={{ gap: 8 }}>
            <span className="xs muted">分類</span>
            <Segmented value={category} options={CATEGORIES} onChange={setCategory} />
          </div>
          <label className="row xs muted" style={{ gap: 8 }}>
            最低分數
            <input
              type="range"
              min={0}
              max={90}
              step={5}
              value={minScore}
              onChange={(e) => setMinScore(Number(e.target.value))}
              style={{ width: 110 }}
            />
            <span className="num body-strong" style={{ width: 22 }}>
              {minScore}
            </span>
          </label>
          {/* 關掉之後會看到 NVD 每天登錄的上百筆漏洞條目 —— 那是資料庫內容，不是話題 */}
          <label
            className="row xs muted"
            style={{ gap: 7, cursor: "pointer" }}
            title="只顯示有新聞或研究單位報導過、或已列入 CISA KEV 的事件"
          >
            <input
              type="checkbox"
              checked={newsworthy}
              onChange={(e) => setNewsworthy(e.target.checked)}
            />
            只看熱門話題
          </label>
        </div>

        {error && <ErrorNote error={error} />}
        {isLoading && <Spinner />}

        {data && data.length === 0 && (
          <Card>
            <EmptyState title="沒有符合條件的主題" hint="降低最低分數門檻，或先執行一次情報收集。" />
          </Card>
        )}

        {data && data.length > 0 && (
          <Card padded={false}>
            <div className="scroll-x">
              <table className="table" style={{ minWidth: 900 }}>
                <thead>
                  <tr>
                    <th style={{ width: 64, textAlign: "center" }}>Trend</th>
                    <th>主題</th>
                    <th style={{ width: 430 }}>分數組成</th>
                    <th style={{ width: 92 }}>報導</th>
                    <th style={{ width: 92 }}>更新</th>
                  </tr>
                </thead>
                <tbody>
                  {data.map((t) => (
                    <tr key={t.id}>
                      <td style={{ textAlign: "center" }}>
                        <TrendScoreBadge score={t.trend_score} size="sm" />
                      </td>
                      <td>
                        <Link to={`/topics/${t.id}`} style={{ color: "inherit" }}>
                          <p className="sm clamp-2" style={{ color: "var(--fg)" }}>
                            {t.title}
                          </p>
                          <div className="row row-wrap" style={{ gap: 5, marginTop: 7 }}>
                            {t.in_kev && <Chip tone="danger">KEV</Chip>}
                            {t.cvss !== null && <Chip tone="warn">CVSS {t.cvss}</Chip>}
                            {t.epss !== null && <Chip>EPSS {(t.epss * 100).toFixed(1)}%</Chip>}
                            {t.cves.slice(0, 2).map((c) => (
                              <Chip key={c} mono>
                                {c}
                              </Chip>
                            ))}
                            {t.vendors.slice(0, 2).map((v) => (
                              <Chip key={v}>{v}</Chip>
                            ))}
                          </div>
                        </Link>
                      </td>
                      <td>
                        <div className="grid grid-4" style={{ gap: "var(--s3)" }}>
                          <ScoreBar label="熱度" value={t.hot_score} color="var(--c-hot)" />
                          <ScoreBar label="影響" value={t.security_impact_score} color="var(--c-impact)" />
                          <ScoreBar label="台灣" value={t.taiwan_relevance_score} color="var(--c-taiwan)" />
                          <ScoreBar label="戰略" value={t.strategic_relevance_score} color="var(--c-strategic)" />
                        </div>
                      </td>
                      <td>
                        <span className="xs num" title="有幾家新聞或研究單位報導過">
                          {t.editorial_source_count} 家
                        </span>
                        {t.editorial_source_count === 0 && (
                          <span className="xs muted" style={{ display: "block", marginTop: 2 }}>
                            僅資料庫登錄
                          </span>
                        )}
                      </td>
                      <td className="xs muted">{relativeTime(t.last_updated_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        )}
      </div>
    </>
  );
}
