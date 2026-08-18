import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";

import { PageHeader } from "../components/Layout";
import {
  CONTENT_TYPES,
  IDEA_STATUS,
  SourceTag,
  audienceLabel,
  pillarLabel,
} from "../components/content";
import {
  Card,
  Chip,
  EmptyState,
  ErrorNote,
  Field,
  Segmented,
  Spinner,
  formatDateTime,
} from "../components/ui";
import { api } from "../lib/api";
import type { Brand, Idea } from "../lib/types";

const SOURCE_FILTERS = [
  { key: "", label: "全部" },
  { key: "news", label: "時事" },
  { key: "manual", label: "自訂" },
];

const STATUS_FILTERS = [
  { key: "", label: "全部" },
  { key: "BACKLOG", label: "待辦" },
  { key: "PLANNED", label: "已排程" },
  { key: "DONE", label: "已成稿" },
];

export default function IdeasPage() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [source, setSource] = useState("");
  const [status, setStatus] = useState("");
  const [adding, setAdding] = useState(false);
  const [generatingId, setGeneratingId] = useState<number | null>(null);

  const { data: brand } = useQuery({ queryKey: ["brand"], queryFn: api.brand });
  const { data, isLoading, error } = useQuery({
    queryKey: ["ideas", source, status],
    queryFn: () => api.ideas({ source: source || undefined, status: status || undefined }),
  });

  const invalidate = () => qc.invalidateQueries();
  const refreshNews = useMutation({ mutationFn: api.refreshNewsIdeas, onSuccess: invalidate });
  const create = useMutation({
    mutationFn: (body: Partial<Idea>) => api.createIdea(body),
    onSuccess: () => {
      invalidate();
      setAdding(false);
    },
  });
  const update = useMutation({
    mutationFn: ({ id, body }: { id: number; body: Partial<Idea> }) => api.updateIdea(id, body),
    onSuccess: invalidate,
  });
  const remove = useMutation({ mutationFn: (id: number) => api.deleteIdea(id), onSuccess: invalidate });
  const generate = useMutation({
    mutationFn: (idea: Idea) => api.generateArticle({ idea_id: idea.id, audience: idea.audience }),
    onSuccess: (article) => {
      invalidate();
      navigate(`/articles/${article.id}`);
    },
    onSettled: () => setGeneratingId(null),
  });

  return (
    <>
      <PageHeader
        title="選題庫"
        subtitle="從熱門時事找題，或自己出題。行事曆排的是選題，不是情報事件。"
        actions={
          <>
            <button className="btn" onClick={() => setAdding(true)}>
              + 自己出題
            </button>
            <button
              className="btn btn-primary"
              onClick={() => refreshNews.mutate()}
              disabled={refreshNews.isPending}
            >
              {refreshNews.isPending ? "分析中…" : "從熱門時事找題"}
            </button>
          </>
        }
      />

      <div className="page-body stack">
        {error && <ErrorNote error={error} />}
        {generate.isError && <ErrorNote error={generate.error} />}

        {brand && !brand.configured && (
          <div className="note note-warn xs">
還沒設定品牌。AI 不知道你是誰、寫給誰看，找出來的角度會像通用新聞轉述，
            而不是只有你們寫得出來的觀點。
            <Link to="/brand" style={{ marginLeft: 4 }}>
              前往設定品牌 →
            </Link>
          </div>
        )}

        <div className="row row-wrap" style={{ gap: "var(--s6)" }}>
          <div className="row" style={{ gap: 8 }}>
            <span className="xs muted">來源</span>
            <Segmented value={source} options={SOURCE_FILTERS} onChange={setSource} />
          </div>
          <div className="row" style={{ gap: 8 }}>
            <span className="xs muted">狀態</span>
            <Segmented value={status} options={STATUS_FILTERS} onChange={setStatus} />
          </div>
        </div>

        {isLoading && <Spinner />}

        {data && data.length === 0 && (
          <Card>
            <EmptyState
              title="選題庫是空的"
              hint="按「從熱門時事找題」把目前最熱的事件轉成有角度的選題，或自己出題。"
            />
          </Card>
        )}

        {data && data.length > 0 && (
          <div className="stack-sm">
            {data.map((idea) => (
              <Card key={idea.id}>
                <div className="row row-top row-wrap" style={{ gap: "var(--s4)" }}>
                  <div className="grow">
                    <div className="row row-wrap" style={{ gap: 8, marginBottom: 8 }}>
                      <SourceTag source={idea.source} />
                      <Chip>{CONTENT_TYPES[idea.content_type] ?? idea.content_type}</Chip>
                      {idea.pillar && <Chip>{pillarLabel(brand, idea.pillar)}</Chip>}
                      {idea.audience && <Chip tone="accent">給{audienceLabel(brand, idea.audience)}</Chip>}
                      <span className="xs muted">{IDEA_STATUS[idea.status] ?? idea.status}</span>
                      {idea.planned_for && (
                        <Chip tone="accent">排定 {formatDateTime(idea.planned_for)}</Chip>
                      )}
                    </div>

                    <p className="body-strong">{idea.title}</p>
                    {idea.angle && (
                      <p className="xs" style={{ marginTop: 5 }}>
                        <span className="muted">角度：</span>
                        {idea.angle}
                      </p>
                    )}
                    {idea.rationale && (
                      <p className="xs muted" style={{ marginTop: 3 }}>
                        {idea.rationale}
                      </p>
                    )}

                    <div className="row row-wrap" style={{ gap: 6, marginTop: 10 }}>
                      {idea.keywords.slice(0, 5).map((k) => (
                        <Chip key={k}>{k}</Chip>
                      ))}
                      {idea.topic_id && (
                        <Link to={`/topics/${idea.topic_id}`} className="xs">
                          查看情報來源 →
                        </Link>
                      )}
                      {idea.article_ids.map((aid) => (
                        <Link key={aid} to={`/articles/${aid}`} className="xs">
                          文章 #{aid} →
                        </Link>
                      ))}
                    </div>
                  </div>

                  <div className="row row-wrap shrink-0" style={{ gap: 8 }}>
                    <input
                      type="date"
                      className="input input-auto"
                      aria-label="排入行事曆"
                      value={idea.planned_for ? idea.planned_for.slice(0, 10) : ""}
                      onChange={(e) =>
                        update.mutate({
                          id: idea.id,
                          body: {
                            planned_for: e.target.value
                              ? new Date(`${e.target.value}T09:00:00`).toISOString()
                              : null,
                          },
                        })
                      }
                    />
                    <button className="btn btn-sm" onClick={() => remove.mutate(idea.id)}>
                      刪除
                    </button>
                    <button
                      className="btn btn-sm btn-primary"
                      disabled={generate.isPending}
                      onClick={() => {
                        setGeneratingId(idea.id);
                        generate.mutate(idea);
                      }}
                    >
                      {generatingId === idea.id ? "生成中…" : "產生文章"}
                    </button>
                  </div>
                </div>
              </Card>
            ))}
          </div>
        )}
      </div>

      {adding && (
        <IdeaEditor
          brand={brand}
          onClose={() => setAdding(false)}
          onSave={(body) => create.mutate(body)}
          saving={create.isPending}
        />
      )}
    </>
  );
}

function IdeaEditor({
  brand,
  onClose,
  onSave,
  saving,
}: {
  brand?: Brand;
  onClose: () => void;
  onSave: (body: Partial<Idea>) => void;
  saving: boolean;
}) {
  const [form, setForm] = useState<Partial<Idea>>({
    title: "",
    angle: "",
    content_type: "howto",
    pillar: brand?.pillars[0]?.key ?? null,
    audience: brand?.audiences[0]?.key ?? null,
  });
  const [keywordText, setKeywordText] = useState("");

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <h2 className="h1" style={{ marginBottom: "var(--s5)" }}>
          自己出題
        </h2>

        <Field label="題目">
          <input
            className="input"
            placeholder="例：勒索軟體備份策略：為什麼你的備份可能救不了你"
            value={form.title ?? ""}
            onChange={(e) => setForm({ ...form, title: e.target.value })}
          />
        </Field>

        <Field label="切入角度" hint="這篇跟網路上既有文章差在哪。寫清楚，AI 才寫得出不一樣的東西。">
          <textarea
            className="textarea"
            placeholder="例：多數企業的備份會跟正式環境一起被加密，重點在隔離而不是頻率"
            value={form.angle ?? ""}
            onChange={(e) => setForm({ ...form, angle: e.target.value })}
          />
        </Field>

        <div className="grid grid-3" style={{ marginTop: "var(--s4)" }}>
          <Field label="文章類型">
            <select
              className="select"
              value={form.content_type}
              onChange={(e) => setForm({ ...form, content_type: e.target.value })}
            >
              {Object.entries(CONTENT_TYPES).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </Field>
          <Field label="內容支柱">
            <select
              className="select"
              value={form.pillar ?? ""}
              onChange={(e) => setForm({ ...form, pillar: e.target.value || null })}
            >
              <option value="">未分類</option>
              {brand?.pillars.map((p) => (
                <option key={p.key} value={p.key}>
                  {p.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="寫給誰">
            <select
              className="select"
              value={form.audience ?? ""}
              onChange={(e) => setForm({ ...form, audience: e.target.value || null })}
            >
              <option value="">未指定</option>
              {brand?.audiences.map((a) => (
                <option key={a.key} value={a.key}>
                  {a.label}
                </option>
              ))}
            </select>
          </Field>
        </div>

        <Field label="目標關鍵字" hint="以逗號分隔，會用在 SEO">
          <input
            className="input"
            placeholder="勒索軟體, 備份, 3-2-1"
            value={keywordText}
            onChange={(e) => setKeywordText(e.target.value)}
          />
        </Field>

        <div className="row row-end" style={{ gap: 8, marginTop: "var(--s6)" }}>
          <button className="btn" onClick={onClose}>
            取消
          </button>
          <button
            className="btn btn-primary"
            disabled={saving || !form.title?.trim()}
            onClick={() =>
              onSave({
                ...form,
                keywords: keywordText
                  .split(/[,，]/)
                  .map((k) => k.trim())
                  .filter(Boolean),
              })
            }
          >
            {saving ? "儲存中…" : "加入選題庫"}
          </button>
        </div>
      </div>
    </div>
  );
}
