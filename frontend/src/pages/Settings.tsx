import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { PageHeader } from "../components/Layout";
import { Card, Chip, ErrorNote, Field, SectionTitle, Spinner, Toggle , PageError} from "../components/ui";
import { api } from "../lib/api";
import type { AISettings } from "../lib/types";

export default function SettingsPage() {
  const qc = useQueryClient();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["ai-settings"], queryFn: api.aiSettings });
  const [form, setForm] = useState<AISettings | null>(null);

  useEffect(() => {
    if (data) setForm(data);
  }, [data]);

  const save = useMutation({
    mutationFn: (body: AISettings) => api.updateAISettings(body),
    onSuccess: () => qc.invalidateQueries(),
  });

  if (error && !form) return <PageError error={error} onRetry={() => refetch()} />;
  if (isLoading || !form) return <Spinner />;
  const set = (patch: Partial<AISettings>) => setForm({ ...form, ...patch });
  // 模型清單由後端依現行 provider 供給，前端不硬寫型號
  const MODELS = form.available_models;

  return (
    <>
      <PageHeader
        title="AI 設定"
        subtitle="§28 各階段模型與成本上限"
        actions={
          <button className="btn btn-primary" onClick={() => save.mutate(form)} disabled={save.isPending}>
            {save.isPending ? "儲存中…" : "儲存設定"}
          </button>
        }
      />

      <div className="page-body narrow stack">
        {error && <ErrorNote error={error} />}
        {save.isSuccess && <p className="note note-good xs">設定已儲存。</p>}

        <Card>
          <div className="row row-between row-wrap" style={{ gap: "var(--s4)" }}>
            <div className="grow">
              <h3 className="h2">目前使用的 Provider</h3>
              <p className="xs muted" style={{ marginTop: 4 }}>
                {form.active_provider === "mock"
                  ? "Mock 模式：流程可完整跑通，但文章內容是樣板，不是真實研究結果。"
                  : `已連接真實模型，文章由 ${form.active_provider_label} 生成。`}
              </p>
              <p className="xs muted" style={{ marginTop: 4 }}>
                Provider 由 <code className="mono">backend/.env</code> 的{" "}
                <code className="mono">AI_PROVIDER</code> 決定，因為它必須跟金鑰配成一組。
              </p>
            </div>
            <Chip tone={form.active_provider === "mock" ? "warn" : "good"}>
              {form.active_provider_label || form.active_provider}
            </Chip>
          </div>

          {!form.has_api_key && (
            <div className="note note-warn xs" style={{ marginTop: "var(--s4)" }}>
              尚未偵測到 <code className="mono">{form.active_provider}</code> 的 API 金鑰。
              請在 <code className="mono">backend/.env</code> 設定對應的{" "}
              <code className="mono">
                {form.active_provider === "deepseek" ? "DEEPSEEK_API_KEY" : "ANTHROPIC_API_KEY"}
              </code>{" "}
              後重啟後端。
              金鑰只存在後端環境變數，不會經過前端，也不會寫進資料庫。
            </div>
          )}
        </Card>

        <Card>
          <SectionTitle title="模型" hint="不同階段可用不同模型控制成本" />
          <Field label="Research Model" hint="負責建立 Evidence Pack，需要較強的推理能力">
            <select
              className="select"
              value={form.research_model}
              onChange={(e) => set({ research_model: e.target.value })}
            >
              {MODELS.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Writer Model" hint="負責選題、文章、SEO、GEO 與各渠道轉換">
            <select
              className="select"
              value={form.writer_model}
              onChange={(e) => set({ writer_model: e.target.value })}
            >
              {MODELS.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Fact Check Model" hint="查核主張與 Evidence 綁定，可用較便宜的模型">
            <select
              className="select"
              value={form.fact_check_model}
              onChange={(e) => set({ fact_check_model: e.target.value })}
            >
              {MODELS.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label}
                </option>
              ))}
            </select>
          </Field>
        </Card>

        <Card>
          <SectionTitle title="研究設定" />
          <div className="grid grid-3">
            <Field label="研究深度">
              <select
                className="select"
                value={form.research_depth}
                onChange={(e) => set({ research_depth: e.target.value })}
              >
                <option value="quick">快速（成本最低）</option>
                <option value="standard">標準</option>
                <option value="deep">深度（成本最高）</option>
              </select>
            </Field>
            <Field label="最多來源數">
              <input
                type="number"
                className="input"
                value={form.maximum_sources}
                onChange={(e) => set({ maximum_sources: Number(e.target.value) })}
              />
            </Field>
            <Field label="最少一手來源數" hint="低於此數量時 Evidence 分數會被壓低">
              <input
                type="number"
                className="input"
                value={form.minimum_primary_sources}
                onChange={(e) => set({ minimum_primary_sources: Number(e.target.value) })}
              />
            </Field>
          </div>
          <div style={{ marginTop: "var(--s3)", borderTop: "1px solid var(--line)" }}>
            <Toggle
              checked={form.web_search}
              onChange={(v) => set({ web_search: v })}
              label="啟用 Web Search"
              hint="讓 Research Agent 搜尋既有情報之外的資料"
            />
          </div>
        </Card>

        <Card>
          <SectionTitle title="成本上限" hint="目前只記錄用量，超標不會中斷任務（見 README）" />
          <div className="grid grid-3">
            <Field label="單次任務上限（USD）">
              <input
                type="number"
                step="0.5"
                className="input"
                value={form.max_cost_per_job}
                onChange={(e) => set({ max_cost_per_job: Number(e.target.value) })}
              />
            </Field>
            <Field label="每日預算（USD）">
              <input
                type="number"
                step="1"
                className="input"
                value={form.daily_budget}
                onChange={(e) => set({ daily_budget: Number(e.target.value) })}
              />
            </Field>
            <Field label="每月預算（USD）">
              <input
                type="number"
                step="10"
                className="input"
                value={form.monthly_budget}
                onChange={(e) => set({ monthly_budget: Number(e.target.value) })}
              />
            </Field>
          </div>
        </Card>
      </div>
    </>
  );
}
