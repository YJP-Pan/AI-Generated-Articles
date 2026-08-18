import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { PageHeader } from "../components/Layout";
import { Card, Chip, ErrorNote, Field, SectionTitle, Spinner , PageError} from "../components/ui";
import { api } from "../lib/api";
import type { Audience, Brand, Pillar } from "../lib/types";

export default function BrandPage() {
  const qc = useQueryClient();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["brand"], queryFn: api.brand });
  const { data: tpl } = useQuery({ queryKey: ["suggestions"], queryFn: api.suggestions });
  const [form, setForm] = useState<Brand | null>(null);

  useEffect(() => {
    if (data) setForm(data);
  }, [data]);

  const save = useMutation({
    mutationFn: (body: Brand) => api.updateBrand(body),
    onSuccess: () => qc.invalidateQueries(),
  });

  if (error && !form) return <PageError error={error} onRetry={() => refetch()} />;
  if (isLoading || !form) return <Spinner />;
  const set = (patch: Partial<Brand>) => setForm({ ...form, ...patch });
  const setAudience = (i: number, patch: Partial<Audience>) =>
    set({ audiences: form.audiences.map((a, idx) => (idx === i ? { ...a, ...patch } : a)) });
  const setPillar = (i: number, patch: Partial<Pillar>) =>
    set({ pillars: form.pillars.map((p, idx) => (idx === i ? { ...p, ...patch } : p)) });

  return (
    <>
      <PageHeader
        title="品牌"
        subtitle="AI 寫出來的東西有沒有品牌人格，全看這一頁"
        actions={
          <button className="btn btn-primary" onClick={() => save.mutate(form)} disabled={save.isPending}>
            {save.isPending ? "儲存中…" : "儲存"}
          </button>
        }
      />

      <div className="page-body narrow stack">
        {error && <ErrorNote error={error} />}
        {save.isSuccess && <p className="note note-good xs">已儲存。之後產出的文章都會套用這份設定。</p>}

        {!form.configured && (
          <div className="note note-warn xs">
            還缺：{form.missing.join("、")}。
            這些是你的品牌判斷，系統刻意不給預設值 —— 先填好會讓人直接沿用，
            最後產出的是範本的口吻而不是你的品牌。下面每一區都有建議範本，套用之後可以直接改。
          </div>
        )}

        <Card>
          <SectionTitle title="我們是誰" />
          <div className="grid grid-2">
            <Field label="品牌名稱">
              <input className="input" value={form.name} onChange={(e) => set({ name: e.target.value })} />
            </Field>
            <Field label="網站">
              <input
                className="input"
                placeholder="https://"
                value={form.website}
                onChange={(e) => set({ website: e.target.value })}
              />
            </Field>
          </div>

          <Field label="一句話定位">
            <input
              className="input"
              placeholder="例：把資安講成人話"
              value={form.tagline}
              onChange={(e) => set({ tagline: e.target.value })}
            />
          </Field>

          <Field label="品牌定位" hint="你們做什麼、服務誰、跟同業的差別在哪">
            <textarea
              className="textarea"
              value={form.positioning}
              onChange={(e) => set({ positioning: e.target.value })}
            />
          </Field>

          <Field
            label="專業背景"
            hint="憑什麼由你們來講這件事。有自家數據就寫進來，那是別人寫不出來的東西。"
          >
            <textarea
              className="textarea"
              style={{ minHeight: 130 }}
              value={form.expertise}
              onChange={(e) => set({ expertise: e.target.value })}
            />
          </Field>
        </Card>

        <Card>
          <SectionTitle
            title="語氣與行文規則"
            hint="這幾欄會原樣進到 Writer 的 system prompt，寫得越具體效果越明顯"
            action={
              <div className="row row-wrap" style={{ gap: 4 }}>
                <span className="xs muted">套用範本：</span>
                {tpl?.tones.map((t) => (
                  <button
                    key={t.key}
                    className="btn btn-sm"
                    onClick={() =>
                      set({ tone: t.tone, writing_dos: t.writing_dos, writing_donts: t.writing_donts })
                    }
                  >
                    {t.label}
                  </button>
                ))}
              </div>
            }
          />
          <Field label="語氣">
            <textarea className="textarea" value={form.tone} onChange={(e) => set({ tone: e.target.value })} />
          </Field>
          <Field label="一定要做">
            <textarea
              className="textarea"
              style={{ minHeight: 170 }}
              value={form.writing_dos}
              onChange={(e) => set({ writing_dos: e.target.value })}
            />
          </Field>
          <Field label="絕對不要">
            <textarea
              className="textarea"
              style={{ minHeight: 170 }}
              value={form.writing_donts}
              onChange={(e) => set({ writing_donts: e.target.value })}
            />
          </Field>
          <Field label="文末行動呼籲" hint="留空就不會加。不要寫成業配。">
            <textarea className="textarea" value={form.cta} onChange={(e) => set({ cta: e.target.value })} />
          </Field>
        </Card>

        <Card>
          <SectionTitle
            title="目標讀者"
            hint="同一個題目寫給不同人是完全不同的文章。每篇文章會指定其中一種。"
          />
          {form.audiences.length === 0 && (
            <p className="xs muted" style={{ marginBottom: "var(--s3)" }}>
              還沒有設定讀者。可以從下面的建議挑，或按「自訂讀者」從空白開始。
            </p>
          )}
          <div className="row row-wrap" style={{ gap: 4, marginBottom: "var(--s4)" }}>
            <span className="xs muted">加入：</span>
            {tpl?.audiences
              .filter((a) => !form.audiences.some((x) => x.key === a.key))
              .map((a) => (
                <button
                  key={a.key}
                  className="btn btn-sm"
                  onClick={() => set({ audiences: [...form.audiences, a] })}
                >
                  + {a.label}
                </button>
              ))}
            <button
              className="btn btn-sm"
              onClick={() =>
                set({
                  audiences: [
                    ...form.audiences,
                    { key: `audience-${Date.now()}`, label: "新讀者", description: "", depth: "", channels: [] },
                  ],
                })
              }
            >
              + 自訂讀者
            </button>
          </div>

          <div className="stack-sm">
            {form.audiences.map((a, i) => (
              <div
                key={a.key}
                style={{ padding: "var(--s4)", border: "1px solid var(--line)", borderRadius: "var(--r-md)" }}
              >
                <div className="row" style={{ gap: 8, marginBottom: "var(--s3)" }}>
                  <input
                    className="input"
                    value={a.label}
                    onChange={(e) => setAudience(i, { label: e.target.value })}
                  />
                  <Chip mono>{a.key}</Chip>
                  <button
                    className="btn btn-sm shrink-0"
                    onClick={() => set({ audiences: form.audiences.filter((_, idx) => idx !== i) })}
                  >
                    移除
                  </button>
                </div>
                <Field label="他們是誰、在意什麼">
                  <textarea
                    className="textarea"
                    value={a.description}
                    onChange={(e) => setAudience(i, { description: e.target.value })}
                  />
                </Field>
                <Field label="深度要求" hint="決定文章寫多深、術語能不能直接用">
                  <textarea
                    className="textarea"
                    value={a.depth}
                    onChange={(e) => setAudience(i, { depth: e.target.value })}
                  />
                </Field>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <SectionTitle title="內容支柱" hint="品牌長期想被記住的幾件事，用來替選題分類。" />
          {form.pillars.length === 0 && (
            <p className="xs muted" style={{ marginBottom: "var(--s3)" }}>
              還沒有內容支柱。支柱是選題的分類依據 —— 從下面挑幾個，或自己新增。
            </p>
          )}
          <div className="row row-wrap" style={{ gap: 4, marginBottom: "var(--s4)" }}>
            <span className="xs muted">加入：</span>
            {tpl?.pillars
              .filter((t) => !form.pillars.some((x) => x.key === t.key))
              .map((t) => (
                <button key={t.key} className="btn btn-sm" onClick={() => set({ pillars: [...form.pillars, t] })}>
                  + {t.label}
                </button>
              ))}
            <button
              className="btn btn-sm"
              onClick={() =>
                set({
                  pillars: [...form.pillars, { key: `pillar-${Date.now()}`, label: "新支柱", description: "" }],
                })
              }
            >
              + 自訂支柱
            </button>
          </div>

          <div className="stack-xs">
            {form.pillars.map((p, i) => (
              <div className="row" key={p.key} style={{ gap: 8 }}>
                <input
                  className="input shrink-0"
                  style={{ width: 170 }}
                  value={p.label}
                  onChange={(e) => setPillar(i, { label: e.target.value })}
                />
                <input
                  className="input"
                  placeholder="這個支柱涵蓋什麼"
                  value={p.description}
                  onChange={(e) => setPillar(i, { description: e.target.value })}
                />
                <button
                  className="btn btn-sm shrink-0"
                  onClick={() => set({ pillars: form.pillars.filter((_, idx) => idx !== i) })}
                >
                  移除
                </button>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <SectionTitle title="發文節奏" hint="自動排程與選題比例會照這個走" />
          <Field label={`每週目標篇數：${form.weekly_target}`}>
            <input
              type="range"
              min={1}
              max={10}
              value={form.weekly_target}
              onChange={(e) => set({ weekly_target: Number(e.target.value) })}
              style={{ width: "100%" }}
            />
          </Field>

        </Card>
      </div>
    </>
  );
}
