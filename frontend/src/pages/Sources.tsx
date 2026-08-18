import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { PageHeader } from "../components/Layout";
import {
  Card,
  Chip,
  EmptyState,
  ErrorNote,
  Field,
  SectionTitle,
  Spinner,
  Toggle,
  relativeTime,
} from "../components/ui";
import { HEALTH_META, HealthChip, SourceAlert } from "../components/sourceHealth";
import { api } from "../lib/api";
import type { CustomSourceIn, SourceTestResult } from "../lib/types";

/** §5 三層證據來源 + 社群訊號。分層決定它在 Evidence 裡的角色。 */
const TIERS = [
  { tier: 1, label: "Tier 1 — 技術證據", hint: "用於判定技術事實：CVE 是否存在、CVSS、修補、實際利用" },
  { tier: 2, label: "Tier 2 — 戰略／產業評論", hint: "用於補充產業背景與趨勢" },
  { tier: 3, label: "Tier 3 — 威脅情報與新聞", hint: "熱門話題的主力來源" },
  { tier: 4, label: "Tier 4 — 社群訊號", hint: "只用來測熱度，不當成技術事實" },
];

export default function SourcesPage() {
  const qc = useQueryClient();
  const [adding, setAdding] = useState(false);
  const { data, isLoading, error } = useQuery({ queryKey: ["sources"], queryFn: api.sources });

  const toggle = useMutation({
    mutationFn: ({ id, enabled }: { id: number; enabled: boolean }) => api.updateSource(id, enabled),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["sources"] }),
  });
  const refresh = useMutation({ mutationFn: api.refreshTopics, onSuccess: () => qc.invalidateQueries() });

  return (
    <>
      <PageHeader
        title="情報來源"
        subtitle="全部走公開端點，不需要 API 金鑰"
        actions={
          <>
            <button className="btn" onClick={() => setAdding(true)}>
              + 自訂來源
            </button>
            <button className="btn btn-primary" onClick={() => refresh.mutate()} disabled={refresh.isPending}>
              {refresh.isPending ? "收集中…" : "↻ 立即收集"}
            </button>
          </>
        }
      />

      <div className="page-body stack">
        {error && <ErrorNote error={error} />}
        {isLoading && <Spinner />}
        {data && <SourceAlert sources={data} />}

        {data && data.length === 0 && (
          <Card>
            <EmptyState
              title="還沒有情報來源"
              hint="選題需要來源才有素材。可以從設定的目錄挑，或按右上角自訂。"
              action={
                <Link to="/setup" className="btn btn-primary">
                  前往設定
                </Link>
              }
            />
          </Card>
        )}

        {TIERS.map(({ tier, label, hint }) => {
          const sources = data?.filter((s) => s.tier === tier) ?? [];
          if (sources.length === 0) return null;

          return (
            <section key={tier}>
              <SectionTitle title={label} hint={hint} />
              <Card padded={false}>
                <ul className="divide">
                  {sources.map((s) => (
                    <li className="list-row" key={s.id}>
                      <span className={`dot ${HEALTH_META[s.health]?.dot ?? "dot-good"}`} aria-hidden />
                      <div className="grow">
                        <div className="row" style={{ gap: 8 }}>
                          <span className="body-strong sm">{s.name}</span>
                          <Chip>{s.kind}</Chip>
                          <HealthChip source={s} />
                          {s.item_count > 0 && (
                            <span className="xs muted">{s.item_count} 筆情報</span>
                          )}
                        </div>
                        <a
                          href={s.url}
                          target="_blank"
                          rel="noreferrer"
                          className="xs muted truncate"
                          style={{ display: "block", marginTop: 2 }}
                        >
                          {s.url}
                        </a>
                        {s.health_message && s.health !== "disabled" && (
                          <p
                            className="xs"
                            style={{
                              color:
                                s.health === "error" || s.health === "empty"
                                  ? "var(--danger)"
                                  : "var(--warn)",
                              marginTop: 4,
                            }}
                          >
                            {s.health_message}
                          </p>
                        )}
                      </div>
                      <span className="xs muted shrink-0">{relativeTime(s.last_fetched_at)}</span>
                      <div className="shrink-0">
                        <Toggle
                          checked={s.enabled}
                          onChange={(v) => toggle.mutate({ id: s.id, enabled: v })}
                          label=""
                        />
                      </div>
                    </li>
                  ))}
                </ul>
              </Card>
            </section>
          );
        })}
      </div>

      {adding && (
        <CustomSourceDialog
          onClose={() => setAdding(false)}
          onDone={() => {
            setAdding(false);
            qc.invalidateQueries();
          }}
        />
      )}
    </>
  );
}

/** 自訂來源。加入前一律先測試 —— RSS 解析失敗不會丟例外，靜默加入會永遠 0 筆。 */
function CustomSourceDialog({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const [form, setForm] = useState<CustomSourceIn>({ name: "", url: "", kind: "rss", tier: 3 });
  const [result, setResult] = useState<SourceTestResult | null>(null);

  const test = useMutation({ mutationFn: () => api.testSource(form), onSuccess: setResult });
  const add = useMutation({ mutationFn: () => api.addCustomSource(form), onSuccess: onDone });

  const set = (patch: Partial<CustomSourceIn>) => {
    setForm({ ...form, ...patch });
    setResult(null); // 改過設定就要重測
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <h2 className="h1">新增自訂來源</h2>
        <p className="xs muted" style={{ margin: "6px 0 var(--s5)" }}>
          必須先測試通過才能加入。RSS 解析失敗時不會丟例外，直接加進去會變成一個
          永遠回 0 筆、卻在列表上顯示正常的來源。
        </p>

        <Field label="名稱" hint="顯示用，也是去重的依據">
          <input className="input" value={form.name} onChange={(e) => set({ name: e.target.value })} />
        </Field>

        <Field label="Feed 網址" hint="要填 RSS/Atom feed 本身，不是網站首頁">
          <input
            className="input"
            placeholder="https://example.com/feed/"
            value={form.url}
            onChange={(e) => set({ url: e.target.value })}
          />
        </Field>

        <div className="grid grid-3" style={{ marginTop: "var(--s4)" }}>
          <Field label="類型">
            <select className="select" value={form.kind} onChange={(e) => set({ kind: e.target.value })}>
              <option value="rss">RSS / Atom</option>
            </select>
          </Field>
          <Field label="層級" hint="決定它算不算「有人在討論」">
            <select
              className="select"
              value={form.tier}
              onChange={(e) => set({ tier: Number(e.target.value) })}
            >
              <option value={1}>Tier 1 技術證據</option>
              <option value={2}>Tier 2 戰略評論</option>
              <option value={3}>Tier 3 新聞／情報</option>
              <option value={4}>Tier 4 社群訊號</option>
            </select>
          </Field>
          <Field label="最短回看(時)" hint="月刊型來源填大一點">
            <input
              type="number"
              className="input"
              placeholder="336"
              value={form.min_lookback_hours ?? ""}
              onChange={(e) =>
                set({ min_lookback_hours: e.target.value ? Number(e.target.value) : null })
              }
            />
          </Field>
        </div>

        {test.isError && (
          <div style={{ marginTop: "var(--s4)" }}>
            <ErrorNote error={test.error} />
          </div>
        )}
        {add.isError && (
          <div style={{ marginTop: "var(--s4)" }}>
            <ErrorNote error={add.error} />
          </div>
        )}

        {result && (
          <div
            className={`note xs ${result.ok ? "note-good" : "note-danger"}`}
            style={{ marginTop: "var(--s4)" }}
          >
            <p className="body-strong" style={{ color: "inherit" }}>
              {result.ok ? "✓ " : "✗ "}
              {result.message}
            </p>
            {result.newest_hours_ago !== null && (
              <p style={{ marginTop: 4, opacity: 0.8 }}>最新一篇是 {result.newest_hours_ago} 小時前</p>
            )}
            {result.samples.length > 0 && (
              <ul style={{ marginTop: 6, opacity: 0.8 }}>
                {result.samples.map((t, i) => (
                  <li key={i}>· {t}</li>
                ))}
              </ul>
            )}
          </div>
        )}

        <div className="row row-end" style={{ gap: 8, marginTop: "var(--s6)" }}>
          <button className="btn" onClick={onClose}>
            取消
          </button>
          <button
            className="btn"
            disabled={!form.name.trim() || !form.url.trim() || test.isPending}
            onClick={() => test.mutate()}
          >
            {test.isPending ? "測試中…" : "測試"}
          </button>
          <button
            className="btn btn-primary"
            disabled={!result?.ok || add.isPending}
            title={result?.ok ? undefined : "請先測試通過"}
            onClick={() => add.mutate()}
          >
            {add.isPending ? "加入中…" : "加入"}
          </button>
        </div>
      </div>
    </div>
  );
}
