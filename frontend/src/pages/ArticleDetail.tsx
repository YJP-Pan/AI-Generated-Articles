import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useParams } from "react-router-dom";

import { PageHeader } from "../components/Layout";
import { QualityScoreGrid } from "../components/scores";
import {
  Card,
  Chip,
  EmptyState,
  ErrorNote,
  SectionTitle,
  Spinner,
  StatusBadge,
  formatDateTime,
  PageError,
} from "../components/ui";
import { api } from "../lib/api";
import { Markdown } from "../lib/markdown";
import type { ArticleDetail, ChannelContent } from "../lib/types";

const TABS = [
  { key: "content", label: "內容" },
  { key: "html", label: "網站 HTML" },
  { key: "seo", label: "SEO" },
  { key: "geo", label: "GEO" },
  { key: "evidence", label: "證據與查核" },
  { key: "channels", label: "渠道版本" },
] as const;

type Tab = (typeof TABS)[number]["key"];

export default function ArticleDetailPage() {
  const { id } = useParams();
  const articleId = Number(id);
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [tab, setTab] = useState<Tab>("content");
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState({ title: "", body_md: "" });

  const { data: article, isLoading, error, refetch } = useQuery({
    queryKey: ["article", articleId],
    queryFn: () => api.article(articleId),
  });

  const update = useMutation({
    mutationFn: (body: Partial<ArticleDetail>) => api.updateArticle(articleId, body),
    onSuccess: () => {
      qc.invalidateQueries();
      setEditing(false);
    },
  });
  const publish = useMutation({
    mutationFn: ({ channel, at }: { channel: string; at?: string }) =>
      api.publish(articleId, channel, at ?? null),
    onSuccess: () => qc.invalidateQueries(),
  });
  const approve = useMutation({
    mutationFn: (channel: string) => api.approveChannel(articleId, channel),
    onSuccess: () => qc.invalidateQueries(),
  });
  const remove = useMutation({
    mutationFn: () => api.deleteArticle(articleId),
    onSuccess: () => {
      qc.invalidateQueries();
      navigate("/articles");
    },
  });

  if (error) return <PageError error={error} onRetry={() => refetch()} />;
  if (isLoading) return <Spinner />;
  if (error)
    return (
      <div className="page-body">
        <ErrorNote error={error} />
      </div>
    );
  if (!article) return null;

  const seo = article.seo_pack as Record<string, any>;
  const geo = article.geo_pack as Record<string, any>;
  const isEvergreen = article.topic_id === null;

  return (
    <>
      <PageHeader
        title={article.title}
        subtitle={`${article.word_count} 字 · 更新於 ${formatDateTime(article.updated_at)}`}
        actions={
          <>
            <select
              className="select input-auto"
              value={article.status}
              onChange={(e) => update.mutate({ status: e.target.value })}
            >
              {["DRAFT", "REVIEW", "APPROVED", "SCHEDULED", "PUBLISHED"].map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
            {editing ? (
              <>
                <button className="btn" onClick={() => setEditing(false)}>
                  取消
                </button>
                <button className="btn btn-primary" onClick={() => update.mutate(draft)} disabled={update.isPending}>
                  儲存
                </button>
              </>
            ) : (
              <button
                className="btn"
                onClick={() => {
                  setDraft({ title: article.title, body_md: article.body_md });
                  setEditing(true);
                }}
              >
                編輯
              </button>
            )}
            <button
              className="btn"
              onClick={() => confirm("確定刪除這篇文章？此操作無法復原。") && remove.mutate()}
            >
              刪除
            </button>
          </>
        }
      />

      <div className="page-body stack">
        <Card>
          <SectionTitle
            title="品質分數"
            hint={
              isEvergreen
                ? "這篇沒有對應事件，不做事實查核，Evidence 與 Freshness 不適用"
                : "§19 發布門檻：SEO / GEO 低於 80 禁止自動發布；Evidence 低於 85 需人工審核"
            }
          />
          <QualityScoreGrid
            seo={article.seo_score}
            geo={article.geo_score}
            evidence={article.evidence_score}
            freshness={article.freshness_score}
          />
        </Card>

        <div className="tabs">
          {TABS.map((t) => (
            <button
              key={t.key}
              className={`tab ${tab === t.key ? "is-active" : ""}`}
              onClick={() => setTab(t.key)}
            >
              {t.label}
            </button>
          ))}
        </div>

        {tab === "content" && (
          <Card>
            {editing ? (
              <div className="stack-sm">
                <input
                  className="input"
                  value={draft.title}
                  onChange={(e) => setDraft({ ...draft, title: e.target.value })}
                />
                <textarea
                  className="textarea textarea-code"
                  value={draft.body_md}
                  onChange={(e) => setDraft({ ...draft, body_md: e.target.value })}
                />
              </div>
            ) : (
              <>
                {article.tldr && (
                  <div className="tldr">
                    <p className="eyebrow">TL;DR</p>
                    <p>{article.tldr}</p>
                  </div>
                )}
                <Markdown source={article.body_md} />
              </>
            )}
          </Card>
        )}

        {tab === "html" && <HtmlTab articleId={articleId} slug={article.slug} />}

        {tab === "seo" && (
          <div className="grid grid-2">
            <Card>
              <SectionTitle title="SEO Pack" />
              <div className="stack-sm">
                <Row label="主要關鍵字">{seo.primary_keyword ?? "—"}</Row>
                <Row label="次要關鍵字">
                  <div className="row row-wrap" style={{ gap: 5 }}>
                    {(seo.secondary_keywords ?? []).map((k: string) => (
                      <Chip key={k}>{k}</Chip>
                    ))}
                  </div>
                </Row>
                <Row label="SEO 標題">
                  {seo.seo_title}{" "}
                  <span className="muted">({(seo.seo_title ?? "").length}/60)</span>
                </Row>
                <Row label="Meta 描述">
                  {seo.meta_description}{" "}
                  <span className="muted">({(seo.meta_description ?? "").length}/155)</span>
                </Row>
                <Row label="Slug">
                  <code className="mono xs">{article.slug}</code>
                </Row>
                <Row label="搜尋意圖">{seo.search_intent ?? "—"}</Row>
              </div>
            </Card>

            <Card>
              <SectionTitle title="Structured Data" hint="§18 JSON-LD，已嵌入網站 HTML" />
              <pre className="code-block">{JSON.stringify(article.structured_data, null, 2)}</pre>
            </Card>
          </div>
        )}

        {tab === "geo" && (
          <div className="stack">
            <Card>
              <SectionTitle
                title="Direct Answer Block"
                hint="§17.1 問題 → 直接答案 → 依據 → 來源。生成式引擎靠這個結構抽取答案。"
              />
              {(geo.direct_answers ?? []).length === 0 ? (
                <EmptyState title="尚未產生" />
              ) : (
                <div className="stack-sm">
                  {(geo.direct_answers ?? []).map((a: any, i: number) => (
                    <div
                      key={i}
                      style={{ padding: "var(--s4)", border: "1px solid var(--line)", borderRadius: "var(--r-md)" }}
                    >
                      <p className="body-strong sm">Q：{a.question}</p>
                      <p className="sm" style={{ marginTop: 6 }}>
                        A：{a.answer}
                      </p>
                      <p className="xs muted" style={{ marginTop: 6 }}>
                        依據：{a.evidence}
                      </p>
                      <p className="xs muted">來源：{a.source}</p>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            <div className="grid grid-2">
              <Card>
                <SectionTitle title="Statistics Blocks" hint="§17.3 每個數字都附來源與 Evidence Type" />
                {(geo.statistics_blocks ?? []).length === 0 ? (
                  <EmptyState title="無統計數據" />
                ) : (
                  <div className="grid grid-2">
                    {(geo.statistics_blocks ?? []).map((s: any, i: number) => (
                      <div
                        key={i}
                        style={{ padding: "var(--s4)", border: "1px solid var(--line)", borderRadius: "var(--r-md)" }}
                      >
                        <p className="stat-value">{s.value}</p>
                        <p className="xs" style={{ marginTop: 6 }}>
                          {s.label}
                        </p>
                        <div className="row row-wrap" style={{ gap: 5, marginTop: 8 }}>
                          <Chip>{s.source}</Chip>
                          <Chip tone="warn">{s.evidence_type}</Chip>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </Card>

              <Card>
                <SectionTitle title="Entity Layer" hint="§17.2" />
                <div className="stack-xs">
                  {Object.entries(geo.entities ?? {}).map(([key, values]) => (
                    <div key={key}>
                      <p className="label">{key}</p>
                      <div className="row row-wrap" style={{ gap: 5 }}>
                        {(values as string[]).length === 0 ? (
                          <span className="xs muted">—</span>
                        ) : (
                          (values as string[]).map((v) => <Chip key={v}>{v}</Chip>)
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </Card>
            </div>

            <Card>
              <SectionTitle title="FAQ" hint="§17.4 每篇 3–6 題，會輸出成 FAQPage 結構化資料" />
              {(geo.faq ?? []).length === 0 ? (
                <EmptyState title="無 FAQ" />
              ) : (
                <div className="divide">
                  {(geo.faq ?? []).map((f: any, i: number) => (
                    <div key={i} style={{ padding: "var(--s3) 0" }}>
                      <p className="body-strong sm">{f.question}</p>
                      <p className="sm" style={{ marginTop: 4 }}>
                        {f.answer}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>
        )}

        {tab === "evidence" && (
          <div className="stack">
            {isEvergreen && (
              <div className="note xs muted">
                這篇沒有對應的情報事件 —— 沒有事件可查，「主張綁定 CISA 證據」就無從做起，
                所以跳過了 Research 與事實查核。
              </div>
            )}
            <Card>
              <SectionTitle
                title={`Claim Validation (${article.claims.length})`}
                hint="§12 沒有 Evidence 的主張不得寫成確定事實"
              />
              {article.claims.length === 0 ? (
                <EmptyState title="尚無查核紀錄" />
              ) : (
                <ul className="divide">
                  {article.claims.map((c) => (
                    <li key={c.id} style={{ padding: "var(--s3) 0" }}>
                      <div className="row row-wrap" style={{ gap: 8 }}>
                        <Chip mono>{c.claim_id}</Chip>
                        {c.primary_source && <Chip tone="good">一手來源</Chip>}
                        {c.evidence_keys.length === 0 && <Chip tone="danger">無證據支撐</Chip>}
                        <span className="xs muted num" style={{ marginLeft: "auto" }}>
                          可信度 {c.confidence}
                        </span>
                      </div>
                      <p className="sm" style={{ marginTop: 6 }}>
                        {c.claim}
                      </p>
                      {c.evidence_keys.length > 0 && (
                        <div className="row row-wrap" style={{ gap: 5, marginTop: 6 }}>
                          {c.evidence_keys.map((k) => (
                            <Chip key={k} mono tone="accent">
                              {k}
                            </Chip>
                          ))}
                        </div>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            <Card>
              <SectionTitle title="Evidence Pack" hint="§11 Research Agent 的完整產出" />
              <pre className="code-block">{JSON.stringify(article.evidence_pack, null, 2)}</pre>
            </Card>
          </div>
        )}

        {tab === "channels" && (
          <div className="stack">
            {article.channel_contents.length === 0 ? (
              <Card>
                <EmptyState
                  title="尚未產生渠道版本"
                  hint="到設定加入發布渠道後重新產生文章。沒加入的渠道不會花錢生成。"
                />
              </Card>
            ) : (
              article.channel_contents.map((c) => (
                <ChannelCard
                  key={c.id}
                  content={c}
                  onApprove={() => approve.mutate(c.channel)}
                  onPublish={() => publish.mutate({ channel: c.channel })}
                  onSchedule={(at) => publish.mutate({ channel: c.channel, at })}
                  busy={publish.isPending || approve.isPending}
                />
              ))
            )}
            {publish.data && (
              <p className={`note xs ${publish.data.ok ? "note-good" : "note-warn"}`}>
                {publish.data.message}
              </p>
            )}
          </div>
        )}
      </div>
    </>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <p className="label">{label}</p>
      <div className="sm">{children}</div>
    </div>
  );
}

function HtmlTab({ articleId, slug }: { articleId: number; slug: string }) {
  const [mode, setMode] = useState<"page" | "fragment">("page");
  const [copied, setCopied] = useState(false);

  const { data, isLoading, error } = useQuery({
    queryKey: ["article-html", articleId, mode],
    queryFn: () => (mode === "page" ? api.articleHtml(articleId) : api.articleHtmlFragment(articleId)),
  });

  const download = () => {
    // blob + object URL：不經過伺服器就能存檔
    const blob = new Blob([data ?? ""], { type: "text/html;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = mode === "page" ? `${slug}.html` : `${slug}-fragment.html`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const copy = async () => {
    await navigator.clipboard.writeText(data ?? "");
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="stack">
      <Card>
        <div className="row row-between row-wrap" style={{ gap: "var(--s4)", marginBottom: "var(--s3)" }}>
          <div className="row" style={{ gap: 4 }}>
            {(
              [
                ["page", "完整頁面"],
                ["fragment", "只有內文"],
              ] as [typeof mode, string][]
            ).map(([key, label]) => (
              <button
                key={key}
                className={`btn btn-sm ${mode === key ? "btn-primary" : ""}`}
                onClick={() => setMode(key)}
              >
                {label}
              </button>
            ))}
          </div>
          <div className="row" style={{ gap: 8 }}>
            <button className="btn btn-sm" onClick={copy} disabled={!data}>
              {copied ? "已複製" : "複製"}
            </button>
            <button className="btn btn-sm btn-primary" onClick={download} disabled={!data}>
              下載 .html
            </button>
          </div>
        </div>

        <p className="xs muted">
          {mode === "page"
            ? "可直接上架的獨立頁面：含 head meta、Open Graph、Article 與 FAQPage 的 JSON-LD，內嵌樣式比照 lionic.com 文章頁。"
            : "只有文章本體，貼進既有 CMS 用。結構化資料需要你自己在版型加上。"}
        </p>
      </Card>

      {error && <ErrorNote error={error} />}
      {isLoading && <Spinner />}

      {data && (
        <>
          <Card>
            <SectionTitle title="預覽" hint="沙箱中渲染，與實際發布結果一致" />
            <iframe
              title="HTML 預覽"
              srcDoc={
                mode === "page"
                  ? data
                  : `<style>body{font-family:system-ui;padding:28px;line-height:1.8;max-width:720px;margin:0 auto}</style>${data}`
              }
              sandbox=""
              className="preview-frame"
            />
          </Card>

          <Card>
            <SectionTitle title="原始碼" hint={`${data.length.toLocaleString()} 字元`} />
            <pre className="code-block">{data}</pre>
          </Card>
        </>
      )}
    </div>
  );
}

const CHANNEL_LABEL: Record<string, string> = {
  blog: "網站",
  facebook: "Facebook",
  instagram: "Instagram",
};

function ChannelCard({
  content,
  onApprove,
  onPublish,
  onSchedule,
  busy,
}: {
  content: ChannelContent;
  onApprove: () => void;
  onPublish: () => void;
  onSchedule: (at: string) => void;
  busy: boolean;
}) {
  const [when, setWhen] = useState("");

  return (
    <Card>
      <div className="row row-between row-wrap" style={{ gap: "var(--s3)", marginBottom: "var(--s4)" }}>
        <div className="row" style={{ gap: 8 }}>
          <h3 className="h2">{CHANNEL_LABEL[content.channel] ?? content.channel}</h3>
          <StatusBadge status={content.status} />
          {content.scheduled_at && <Chip tone="accent">排定 {formatDateTime(content.scheduled_at)}</Chip>}
        </div>
        <div className="row row-wrap" style={{ gap: 8 }}>
          <input
            type="datetime-local"
            className="input input-auto"
            value={when}
            onChange={(e) => setWhen(e.target.value)}
            aria-label="排程時間"
          />
          <button
            className="btn btn-sm"
            disabled={!when || busy}
            onClick={() => onSchedule(new Date(when).toISOString())}
          >
            排程
          </button>
          <button className="btn btn-sm" onClick={onApprove} disabled={busy}>
            核准
          </button>
          <button className="btn btn-sm btn-primary" onClick={onPublish} disabled={busy}>
            立即發布
          </button>
        </div>
      </div>

      {content.channel === "instagram" ? (
        <>
          <div className="slides scroll-x">
            {content.slides.map((s) => (
              <div className="slide" key={s.index}>
                <span className="xs muted">{s.index}/8</span>
                <div>
                  <p className="xs body-strong">{s.title}</p>
                  <p className="xs clamp-2" style={{ marginTop: 4 }}>
                    {s.body}
                  </p>
                </div>
              </div>
            ))}
            {content.slides.length === 0 && <p className="xs muted">尚未產生 Carousel 投影片。</p>}
          </div>
          <p className="sm" style={{ marginTop: "var(--s4)", whiteSpace: "pre-wrap" }}>
            {content.body}
          </p>
          <div className="row row-wrap" style={{ gap: 5, marginTop: 8 }}>
            {content.hashtags.map((h) => (
              <Chip key={h} tone="accent">
                {h}
              </Chip>
            ))}
          </div>
        </>
      ) : (
        <p className="sm" style={{ whiteSpace: "pre-wrap", maxHeight: 340, overflow: "auto" }}>
          {content.body || "（尚未產生內容）"}
        </p>
      )}
    </Card>
  );
}
