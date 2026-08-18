import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { PageHeader } from "../components/Layout";
import { Card, Chip, ErrorNote, Field, PageError, SectionTitle, Spinner } from "../components/ui";
import { api } from "../lib/api";
import type { BlockedSource, SourceTestResult } from "../lib/types";

const UNIT_LABEL: Record<string, string> = {
  minutes: "分鐘",
  hours: "小時",
  days: "天",
};

/**
 * 引導頁。系統不會自動建立任何東西，這裡讓使用者一次挑好要用什麼。
 * 每一項都是選填 —— 只是提供目錄，不是必經流程。
 */
export default function SetupPage() {
  const qc = useQueryClient();
  const invalidate = () => qc.invalidateQueries();

  const { data: status, isLoading, error, refetch } = useQuery({ queryKey: ["setup"], queryFn: api.setupStatus });
  const { data: sources } = useQuery({ queryKey: ["source-catalogue"], queryFn: api.sourceCatalogue });
  const { data: channels } = useQuery({ queryKey: ["channel-catalogue"], queryFn: api.channelCatalogue });
  // 目錄只給名稱，要刪除得先拿到實際的 id
  const { data: addedSources } = useQuery({ queryKey: ["sources"], queryFn: api.sources });
  const { data: addedJobs } = useQuery({ queryKey: ["jobs"], queryFn: api.jobs });

  const [pickedSources, setPickedSources] = useState<string[]>([]);
  const [pickedChannels, setPickedChannels] = useState<string[]>([]);

  // 自動找熱門消息的週期，由使用者自訂
  const [every, setEvery] = useState(2);
  const [unit, setUnit] = useState("hours");
  const [lookback, setLookback] = useState(12);

  const addSources = useMutation({
    mutationFn: () => api.addSources(pickedSources),
    onSuccess: () => {
      invalidate();
      setPickedSources([]);
    },
  });
  const addChannels = useMutation({
    mutationFn: () => api.addChannels(pickedChannels),
    onSuccess: () => {
      invalidate();
      setPickedChannels([]);
    },
  });
  const removeSource = useMutation({ mutationFn: api.removeSource, onSuccess: invalidate });
  const removeChannel = useMutation({ mutationFn: api.removeChannel, onSuccess: invalidate });
  const removeJob = useMutation({ mutationFn: api.deleteJob, onSuccess: invalidate });

  const createMonitor = useMutation({
    mutationFn: () =>
      api.createJob({
        name: `自動找熱門消息（每 ${every} ${UNIT_LABEL[unit]}）`,
        job_type: "monitor",
        schedule_type: "interval",
        interval_value: every,
        interval_unit: unit,
        lookback_hours: lookback,
        enabled: false, // 一律先停用，什麼時候開始跑由使用者決定
      }),
    onSuccess: invalidate,
  });

  if (error) return <PageError error={error} onRetry={() => refetch()} />;
  if (isLoading) return <Spinner />;

  const toggle = (list: string[], set: (v: string[]) => void, key: string) =>
    set(list.includes(key) ? list.filter((k) => k !== key) : [...list, key]);

  return (
    <>
      <PageHeader
        title="設定"
        subtitle="系統不會自動幫你建立任何東西。以下都是可選的目錄，挑你要的加進來。"
      />

      <div className="page-body narrow stack">
        <Card>
          <SectionTitle title="目前狀態" />
          <div className="grid grid-4">
            {[
              ["品牌", status?.brand_configured ? "已設定" : "未設定", !status?.brand_configured],
              ["情報來源", `${status?.source_count ?? 0} 個`, (status?.source_count ?? 0) === 0],
              ["發布渠道", `${status?.channel_count ?? 0} 個`, (status?.channel_count ?? 0) === 0],
              ["排程", `${status?.job_count ?? 0} 個`, false],
            ].map(([label, value, warn]) => (
              <div key={label as string}>
                <p className="stat-label">{label as string}</p>
                <p
                  className="h1"
                  style={{ marginTop: 6, color: warn ? "var(--warn)" : "var(--fg)" }}
                >
                  {value as string}
                </p>
              </div>
            ))}
          </div>

          {status && status.brand_missing.length > 0 && (
            <div className="note note-warn xs" style={{ marginTop: "var(--s5)" }}>
              品牌還缺：{status.brand_missing.join("、")}。
              這些是你的判斷，系統不會替你填 —— 但品牌頁有建議範本可以一鍵套用再改。
              <Link to="/brand" style={{ marginLeft: 4 }}>
                前往品牌頁 →
              </Link>
            </div>
          )}
        </Card>

        <Card>
          <SectionTitle
            title="情報來源"
            hint="選題的素材。全部免金鑰，之後可隨時停用或移除。"
            action={
              <button
                className="btn btn-sm btn-primary"
                disabled={pickedSources.length === 0 || addSources.isPending}
                onClick={() => addSources.mutate()}
              >
                加入{pickedSources.length > 0 && ` (${pickedSources.length})`}
              </button>
            }
          />
          {addSources.isError && <ErrorNote error={addSources.error} />}
          {removeSource.isError && <ErrorNote error={removeSource.error} />}

          <div className="stack-xs">
            {sources?.catalogue.map((s) => (
              <label
                key={s.name}
                className="row"
                style={{
                  gap: 12,
                  padding: "9px 12px",
                  border: "1px solid var(--line)",
                  borderRadius: "var(--r-sm)",
                  cursor: s.added ? "default" : "pointer",
                  opacity: s.added ? 0.5 : 1,
                }}
              >
                <input
                  type="checkbox"
                  disabled={s.added}
                  checked={s.added || pickedSources.includes(s.name)}
                  onChange={() => toggle(pickedSources, setPickedSources, s.name)}
                />
                <span className="sm shrink-0" style={{ width: 190, color: "var(--fg)" }}>
                  {s.name}
                </span>
                <Chip>Tier {s.tier}</Chip>
                <Chip>{s.kind}</Chip>
                <span className="xs muted grow truncate">{s.url}</span>
                {s.added && (
                  <button
                    className="btn btn-sm shrink-0"
                    disabled={removeSource.isPending}
                    onClick={(e) => {
                      e.preventDefault();
                      const row = addedSources?.find((x) => x.name === s.name);
                      if (row) removeSource.mutate(row.id);
                    }}
                  >
                    移除
                  </button>
                )}
              </label>
            ))}
          </div>

          {sources && Object.keys(sources.blocked).length > 0 && (
            <BlockedSources blocked={sources.blocked} />
          )}
        </Card>

        <Card>
          <SectionTitle
            title="發布渠道"
            hint="只加你真的會經營的。加了才會產生該平台的內容版本 —— 沒加就不會花錢生。"
            action={
              <button
                className="btn btn-sm btn-primary"
                disabled={pickedChannels.length === 0 || addChannels.isPending}
                onClick={() => addChannels.mutate()}
              >
                加入{pickedChannels.length > 0 && ` (${pickedChannels.length})`}
              </button>
            }
          />
          {addChannels.isError && <ErrorNote error={addChannels.error} />}
          {removeChannel.isError && <ErrorNote error={removeChannel.error} />}

          <div className="stack-xs">
            {channels?.map((c) => (
              <label
                key={c.channel}
                className="row"
                style={{
                  gap: 12,
                  padding: "9px 12px",
                  border: "1px solid var(--line)",
                  borderRadius: "var(--r-sm)",
                  cursor: c.added ? "default" : "pointer",
                  opacity: c.added ? 0.5 : 1,
                }}
              >
                <input
                  type="checkbox"
                  disabled={c.added}
                  checked={c.added || pickedChannels.includes(c.channel)}
                  onChange={() => toggle(pickedChannels, setPickedChannels, c.channel)}
                />
                <span className="sm shrink-0" style={{ width: 130, color: "var(--fg)" }}>
                  {c.display_name}
                </span>
                <span className="xs muted grow">{c.note}</span>
                {c.added && (
                  <button
                    className="btn btn-sm shrink-0"
                    disabled={removeChannel.isPending}
                    onClick={(e) => {
                      e.preventDefault();
                      removeChannel.mutate(c.channel);
                    }}
                  >
                    移除
                  </button>
                )}
              </label>
            ))}
          </div>
        </Card>

        <Card>
          <SectionTitle
            title="自動找熱門消息"
            hint="定期去所有啟用中的來源抓最新消息，做去重、分群與熱度計分，把值得寫的推到選題庫。不呼叫 AI，成本極低。"
          />
          {createMonitor.isError && <ErrorNote error={createMonitor.error} />}
          {removeJob.isError && <ErrorNote error={removeJob.error} />}

          <div className="note xs" style={{ marginBottom: "var(--s4)" }}>
            這個排程只負責<strong>找題</strong>。產文與發布一律手動觸發 ——
            不會有東西在背後自己寫、自己發出去。
          </div>

          <div className="row row-wrap row-top" style={{ gap: 10 }}>
            <Field label="每隔">
              <input
                type="number"
                className="input"
                style={{ width: 90 }}
                min={1}
                max={99}
                value={every}
                onChange={(e) => setEvery(Math.max(1, Number(e.target.value)))}
              />
            </Field>
            <Field label="單位">
              <select
                className="select"
                style={{ width: 110 }}
                value={unit}
                onChange={(e) => setUnit(e.target.value)}
              >
                <option value="minutes">分鐘</option>
                <option value="hours">小時</option>
                <option value="days">天</option>
              </select>
            </Field>
            <Field label="每次回溯" hint="往回抓多久之內的消息">
              <select
                className="select"
                style={{ width: 130 }}
                value={lookback}
                onChange={(e) => setLookback(Number(e.target.value))}
              >
                <option value={6}>6 小時</option>
                <option value={12}>12 小時</option>
                <option value={24}>24 小時</option>
                <option value={72}>3 天</option>
                <option value={168}>7 天</option>
              </select>
            </Field>
            <button
              className="btn btn-primary"
              // 對齊到輸入框那條線（標籤高度 + 下方間距），不是對齊整欄頂端
              style={{ marginTop: "calc(1.35em + 6px)" }}
              disabled={createMonitor.isPending}
              onClick={() => createMonitor.mutate()}
            >
              {createMonitor.isPending ? "建立中…" : "建立排程"}
            </button>
          </div>

          <p className="xs muted" style={{ marginTop: 8 }}>
            建立後是停用狀態，到<Link to="/automations"> 自動化 </Link>頁開啟才會開始跑。
          </p>

          {addedJobs && addedJobs.length > 0 && (
            <div className="stack-xs" style={{ marginTop: "var(--s5)" }}>
              <p className="eyebrow">已建立的排程</p>
              {addedJobs.map((j) => (
                <div key={j.id} className="list-row">
                  <div className="grow">
                    <p className="sm" style={{ color: "var(--fg)" }}>
                      {j.name}
                    </p>
                    <p className="xs muted" style={{ marginTop: 2 }}>
                      {j.job_type === "monitor" ? "找題" : "產文"} ·{" "}
                      {j.schedule_type === "interval"
                        ? `每 ${j.interval_value} ${UNIT_LABEL[j.interval_unit ?? "hours"]}`
                        : j.schedule_type}{" "}
                      · 回溯 {j.lookback_hours} 小時
                    </p>
                  </div>
                  <Chip tone={j.enabled ? "good" : "neutral"}>{j.enabled ? "執行中" : "已停用"}</Chip>
                  <button
                    className="btn btn-sm shrink-0"
                    disabled={removeJob.isPending}
                    onClick={() => removeJob.mutate(j.id)}
                  >
                    刪除
                  </button>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </>
  );
}

/**
 * 實測過但加不進來的來源。
 *
 * 這些是**失敗**，不是說明文字，所以用紅色標示 —— 之前用一般灰色註解的樣式，
 * 看起來像補充說明，讀者不會意識到那是一串試過但不通的東西。
 *
 * 但紅色要能被處理才有意義。結構性問題（沒有 feed、需要 OAuth）標成「無解」；
 * 逾時與 SSL 中斷這種可能只是當下不通的，給重測按鈕 ——
 * 一次逾時就永久列入黑名單本來就不對。
 */
function BlockedSources({ blocked }: { blocked: Record<string, BlockedSource> }) {
  const [results, setResults] = useState<Record<string, SourceTestResult>>({});

  const retest = useMutation({
    mutationFn: async (name: string) => {
      const item = blocked[name];
      const r = await api.testSource({ name, url: item.url, kind: "rss", tier: 3 });
      return { name, r };
    },
    onSuccess: ({ name, r }) => setResults((prev) => ({ ...prev, [name]: r })),
  });

  const entries = Object.entries(blocked);
  const transient = entries.filter(([, v]) => v.kind === "transient");
  const permanent = entries.filter(([, v]) => v.kind === "permanent");

  return (
    <div className="note note-danger xs" style={{ marginTop: "var(--s4)" }}>
      <p className="body-strong" style={{ color: "inherit" }}>
        {entries.length} 個來源實測失敗，未列入目錄
      </p>

      {transient.length > 0 && (
        <>
          <p style={{ marginTop: 8, opacity: 0.85 }}>
            以下可能只是當下不通（逾時、SSL、暫時性 4xx），可以重測：
          </p>
          <ul style={{ marginTop: 4 }}>
            {transient.map(([name, v]) => {
              const result = results[name];
              return (
                <li key={name} className="row row-wrap" style={{ gap: 8, marginTop: 5 }}>
                  <span className="grow">
                    ✗ <strong>{name}</strong> — {v.reason}
                    {result && (
                      <span
                        style={{
                          marginLeft: 6,
                          color: result.ok ? "var(--good)" : "var(--danger)",
                        }}
                      >
                        {result.ok ? `✓ 現在通了（${result.item_count} 筆）` : `仍失敗：${result.message}`}
                      </span>
                    )}
                  </span>
                  <button
                    className="btn btn-sm shrink-0"
                    disabled={retest.isPending}
                    onClick={() => retest.mutate(name)}
                  >
                    重測
                  </button>
                </li>
              );
            })}
          </ul>
          <p style={{ marginTop: 6, opacity: 0.7 }}>
            重測通過的話，用右上角「+ 自訂來源」填入同一個網址就能加進來。
          </p>
        </>
      )}

      {permanent.length > 0 && (
        <>
          <p style={{ marginTop: 12, opacity: 0.85 }}>
            以下是結構性問題，重測也不會通：
          </p>
          <ul style={{ marginTop: 4 }}>
            {permanent.map(([name, v]) => (
              <li key={name} style={{ marginTop: 3 }}>
                ✗ <strong>{name}</strong> — {v.reason}
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
