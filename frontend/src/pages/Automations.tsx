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
  StatusBadge,
  Toggle,
  formatDateTime,
  relativeTime,
} from "../components/ui";
import { api } from "../lib/api";
import type { JobRun, ScheduledJob } from "../lib/types";

const EMPTY: Partial<ScheduledJob> = {
  name: "",
  job_type: "article",
  enabled: false,
  schedule_type: "daily",
  interval_value: 1,
  interval_unit: "hours",
  time_of_day: "09:00",
  weekdays: [],
  cron_expression: "0 9 * * *",
  timezone: "Asia/Taipei",
  lookback_hours: 24,
  topics: [],
  minimum_trend_score: 75,
  minimum_evidence_score: 80,
  article_count: 3,
  language: "zh-TW",
  article_type: "analysis",
  auto_publish: false,
  trigger_enabled: false,
  trigger_rules: { trend_score: 90, security_impact: 85, primary_sources: 3 },
};

const WEEKDAYS = ["一", "二", "三", "四", "五", "六", "日"];

function scheduleLabel(job: ScheduledJob): string {
  if (job.schedule_type === "interval") {
    const unit = job.interval_unit === "minutes" ? "分鐘" : job.interval_unit === "days" ? "天" : "小時";
    return `每 ${job.interval_value} ${unit}`;
  }
  if (job.schedule_type === "daily") {
    const days = job.weekdays.length ? job.weekdays.map((d) => `週${WEEKDAYS[d]}`).join("、") : "每天";
    return `${days} ${job.time_of_day}`;
  }
  return `Cron: ${job.cron_expression}`;
}

export default function AutomationsPage() {
  const qc = useQueryClient();
  const [editing, setEditing] = useState<Partial<ScheduledJob> | null>(null);
  const [openRun, setOpenRun] = useState<number | null>(null);

  const { data: jobs, isLoading, error } = useQuery({ queryKey: ["jobs"], queryFn: api.jobs });
  const { data: runs } = useQuery({ queryKey: ["runs"], queryFn: api.runs, refetchInterval: 10_000 });
  const { data: brand } = useQuery({ queryKey: ["brand"], queryFn: api.brand });

  const invalidate = () => qc.invalidateQueries();
  const save = useMutation({
    mutationFn: (job: Partial<ScheduledJob>) => (job.id ? api.updateJob(job.id, job) : api.createJob(job)),
    onSuccess: () => {
      invalidate();
      setEditing(null);
    },
  });
  const toggle = useMutation({
    mutationFn: (job: ScheduledJob) => api.updateJob(job.id, { ...job, enabled: !job.enabled }),
    onSuccess: invalidate,
  });
  const runNow = useMutation({ mutationFn: (id: number) => api.runJob(id), onSuccess: invalidate });
  const remove = useMutation({ mutationFn: (id: number) => api.deleteJob(id), onSuccess: invalidate });

  return (
    <>
      <PageHeader
        title="自動化"
        subtitle="監控任務不呼叫 AI，成本極低；產文任務才會產生費用"
        actions={
          <button className="btn btn-primary" onClick={() => setEditing({ ...EMPTY })}>
            + 新增排程
          </button>
        }
      />

      <div className="page-body stack">
        {error && <ErrorNote error={error} />}
        {save.isError && <ErrorNote error={save.error} />}
        {isLoading && <Spinner />}

        <section>
          <SectionTitle title="排程" />
          <div className="stack-sm">
            {jobs?.map((job) => (
              <Card key={job.id}>
                <div className="row row-top row-wrap" style={{ gap: "var(--s4)" }}>
                  <div className="grow">
                    <div className="row row-wrap" style={{ gap: 8 }}>
                      <span className={`dot ${job.enabled ? "dot-good" : "dot-off"}`} aria-hidden />
                      <h3 className="h2">{job.name}</h3>
                      <Chip tone={job.job_type === "monitor" ? "neutral" : "accent"}>
                        {job.job_type === "monitor" ? "監控（免 AI）" : "文章生成"}
                      </Chip>
                      {job.trigger_enabled && <Chip tone="warn">事件觸發</Chip>}
                      {!job.enabled && <Chip>已停用</Chip>}
                    </div>
                    <p className="xs muted" style={{ marginTop: 7 }}>
                      {scheduleLabel(job)} · 回看 {job.lookback_hours}h
                      {job.job_type === "article" &&
                        ` · 每次 ${job.article_count} 篇 · 門檻 ${job.minimum_trend_score}`}
                    </p>
                    <p className="xs muted" style={{ marginTop: 2 }}>
                      上次執行 {relativeTime(job.last_run_at)} · 預計下次 {formatDateTime(job.next_run_at)}
                    </p>
                  </div>

                  <div className="row row-wrap shrink-0" style={{ gap: 8 }}>
                    <button className="btn btn-sm" onClick={() => toggle.mutate(job)}>
                      {job.enabled ? "停用" : "啟用"}
                    </button>
                    <button className="btn btn-sm" onClick={() => setEditing(job)}>
                      編輯
                    </button>
                    <button className="btn btn-sm" onClick={() => remove.mutate(job.id)}>
                      刪除
                    </button>
                    <button
                      className="btn btn-sm btn-primary"
                      onClick={() => runNow.mutate(job.id)}
                      disabled={runNow.isPending}
                    >
                      立即執行
                    </button>
                  </div>
                </div>
              </Card>
            ))}
            {jobs?.length === 0 && (
              <Card>
                <EmptyState
                  title="尚無排程"
                  hint="可以完全手動操作，不建任何排程。要自動化的話，設定頁可以建立。"
                  action={
                    <Link to="/setup" className="btn">
                      前往設定
                    </Link>
                  }
                />
              </Card>
            )}
          </div>
        </section>

        <section>
          <SectionTitle title="執行紀錄" hint="§33 Run History — 每個階段的進度與成本" />
          <Card padded={false}>
            {!runs || runs.length === 0 ? (
              <EmptyState title="尚無執行紀錄" />
            ) : (
              <ul className="divide">
                {runs.map((run) => (
                  <li key={run.id}>
                    <button
                      className="list-row"
                      onClick={() => setOpenRun(openRun === run.id ? null : run.id)}
                    >
                      <StatusBadge status={run.status} />
                      <div className="grow">
                        <p className="sm truncate" style={{ color: "var(--fg)" }}>
                          Run #{run.id} · {run.job_name}
                        </p>
                        <p className="xs muted" style={{ marginTop: 2 }}>
                          {formatDateTime(run.started_at)} · 發現 {run.topics_found} → 選出{" "}
                          {run.topics_selected} → 生成 {run.articles_generated} ·{" "}
                          {run.ai_tokens.toLocaleString()} tokens · ${run.ai_cost.toFixed(4)}
                        </p>
                      </div>
                      {run.errors.length > 0 && <Chip tone="danger">{run.errors.length} 錯誤</Chip>}
                      <span className="muted" aria-hidden>
                        {openRun === run.id ? "▴" : "▾"}
                      </span>
                    </button>
                    {openRun === run.id && <RunDetail run={run} />}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </section>
      </div>

      {editing && (
        <JobEditor
          job={editing}
          pillars={brand?.pillars ?? []}
          onClose={() => setEditing(null)}
          onSave={(j) => save.mutate(j)}
          saving={save.isPending}
        />
      )}
    </>
  );
}

function RunDetail({ run }: { run: JobRun }) {
  return (
    <div style={{ padding: "var(--s4) var(--s5)", background: "var(--surface-2)", borderTop: "1px solid var(--line)" }}>
      <div className="grid grid-4">
        {(
          [
            ["Discovery", run.topics_found],
            ["Filtered", run.topics_selected],
            ["Generated", run.articles_generated],
            ["Draft", run.draft_count],
          ] as [string, number][]
        ).map(([label, value]) => (
          <div key={label}>
            <p className="stat-label">{label}</p>
            <p className="h1 num" style={{ marginTop: 4 }}>
              {value}
            </p>
          </div>
        ))}
      </div>

      {run.errors.length > 0 && (
        <div className="stack-xs" style={{ marginTop: "var(--s4)" }}>
          {run.errors.map((e, i) => (
            <p key={i} className="xs" style={{ color: "var(--danger)" }}>
              [{e.stage}] {e.message}
            </p>
          ))}
        </div>
      )}

      {run.log.length > 0 && (
        <ol
          style={{
            marginTop: "var(--s4)",
            paddingTop: "var(--s4)",
            borderTop: "1px solid var(--line)",
            maxHeight: 240,
            overflow: "auto",
          }}
        >
          {run.log.map((l, i) => (
            <li key={i} className="row xs" style={{ gap: 10, alignItems: "flex-start" }}>
              <span className="muted num shrink-0" style={{ width: 58 }}>
                {new Date(l.at).toLocaleTimeString("zh-TW", {
                  hour: "2-digit",
                  minute: "2-digit",
                  second: "2-digit",
                })}
              </span>
              <span className="mono shrink-0" style={{ width: 76, color: "var(--accent)" }}>
                {l.stage}
              </span>
              <span>{l.message}</span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

function JobEditor({
  job,
  pillars,
  onClose,
  onSave,
  saving,
}: {
  job: Partial<ScheduledJob>;
  pillars: { key: string; label: string }[];
  onClose: () => void;
  onSave: (job: Partial<ScheduledJob>) => void;
  saving: boolean;
}) {
  const [form, setForm] = useState(job);
  const set = (patch: Partial<ScheduledJob>) => setForm({ ...form, ...patch });

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal modal-wide" onClick={(e) => e.stopPropagation()}>
        <h2 className="h1" style={{ marginBottom: "var(--s5)" }}>
          {form.id ? "編輯排程" : "新增排程"}
        </h2>

        <div className="grid grid-2">
          <Field label="名稱">
            <input className="input" value={form.name ?? ""} onChange={(e) => set({ name: e.target.value })} />
          </Field>
          <Field label="類型" hint="監控任務不呼叫 AI，成本極低">
            <select className="select" value={form.job_type} onChange={(e) => set({ job_type: e.target.value })}>
              <option value="monitor">監控（收集 + 計分）</option>
              <option value="article">文章生成</option>
            </select>
          </Field>
        </div>

        <Field label="排程方式">
          <div className="row" style={{ gap: 4, marginBottom: 10 }}>
            {(
              [
                ["interval", "間隔"],
                ["daily", "每日 / 每週"],
                ["cron", "Cron"],
              ] as [string, string][]
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                className={`btn btn-sm ${form.schedule_type === key ? "btn-primary" : ""}`}
                onClick={() => set({ schedule_type: key })}
              >
                {label}
              </button>
            ))}
          </div>

          {form.schedule_type === "interval" && (
            <div className="row" style={{ gap: 8 }}>
              <span className="sm muted">每</span>
              <input
                type="number"
                min={1}
                className="input input-auto"
                style={{ width: 78 }}
                value={form.interval_value ?? 1}
                onChange={(e) => set({ interval_value: Number(e.target.value) })}
              />
              <select
                className="select input-auto"
                style={{ width: 110 }}
                value={form.interval_unit ?? "hours"}
                onChange={(e) => set({ interval_unit: e.target.value })}
              >
                <option value="minutes">分鐘</option>
                <option value="hours">小時</option>
                <option value="days">天</option>
              </select>
            </div>
          )}

          {form.schedule_type === "daily" && (
            <div className="stack-xs">
              <input
                type="time"
                className="input input-auto"
                style={{ width: 130 }}
                value={form.time_of_day ?? "09:00"}
                onChange={(e) => set({ time_of_day: e.target.value })}
              />
              <div className="row row-wrap" style={{ gap: 4 }}>
                {WEEKDAYS.map((d, i) => {
                  const on = (form.weekdays ?? []).includes(i);
                  return (
                    <button
                      key={i}
                      type="button"
                      className={`btn btn-sm ${on ? "btn-primary" : ""}`}
                      style={{ width: 34, padding: "4px 0" }}
                      onClick={() =>
                        set({
                          weekdays: on
                            ? (form.weekdays ?? []).filter((w) => w !== i)
                            : [...(form.weekdays ?? []), i],
                        })
                      }
                    >
                      {d}
                    </button>
                  );
                })}
              </div>
              <p className="xs muted">不選任何一天＝每天執行</p>
            </div>
          )}

          {form.schedule_type === "cron" && (
            <input
              className="input mono"
              placeholder="0 9 * * *"
              value={form.cron_expression ?? ""}
              onChange={(e) => set({ cron_expression: e.target.value })}
            />
          )}
        </Field>

        {pillars.length > 0 && (
          <Field label="限定內容支柱" hint="不選＝全部都可以入選">
            <div className="row row-wrap" style={{ gap: 4 }}>
              {pillars.map((p) => {
                const on = (form.topics ?? []).includes(p.key);
                return (
                  <button
                    key={p.key}
                    type="button"
                    className={`btn btn-sm ${on ? "btn-primary" : ""}`}
                    onClick={() =>
                      set({
                        topics: on
                          ? (form.topics ?? []).filter((t) => t !== p.key)
                          : [...(form.topics ?? []), p.key],
                      })
                    }
                  >
                    {p.label}
                  </button>
                );
              })}
            </div>
          </Field>
        )}

        <div className="grid grid-3" style={{ marginTop: "var(--s4)" }}>
          <Field label="回看時數">
            <input
              type="number"
              className="input"
              value={form.lookback_hours ?? 24}
              onChange={(e) => set({ lookback_hours: Number(e.target.value) })}
            />
          </Field>
          <Field label="每次文章數">
            <input
              type="number"
              className="input"
              value={form.article_count ?? 3}
              onChange={(e) => set({ article_count: Number(e.target.value) })}
            />
          </Field>
          <Field label="Trend 分數門檻">
            <input
              type="number"
              className="input"
              value={form.minimum_trend_score ?? 75}
              onChange={(e) => set({ minimum_trend_score: Number(e.target.value) })}
            />
          </Field>
        </div>

        <div className="divide" style={{ marginTop: "var(--s4)" }}>
          <Toggle checked={form.enabled ?? false} onChange={(v) => set({ enabled: v })} label="啟用排程" />
          <Toggle
            checked={form.auto_publish ?? false}
            onChange={(v) => set({ auto_publish: v })}
            label="自動發布"
            hint="關閉時一律停在草稿，需人工核准後才發布"
          />
          <Toggle
            checked={form.trigger_enabled ?? false}
            onChange={(v) => set({ trigger_enabled: v })}
            label="事件觸發（突發新聞）"
            hint="Trend > 90 且資安影響 > 85 且來源 ≥ 3 時立即生成"
          />
        </div>

        <div className="row row-end" style={{ gap: 8, marginTop: "var(--s6)" }}>
          <button className="btn" onClick={onClose}>
            取消
          </button>
          <button className="btn btn-primary" onClick={() => onSave(form)} disabled={saving || !form.name}>
            {saving ? "儲存中…" : "儲存"}
          </button>
        </div>
      </div>
    </div>
  );
}
