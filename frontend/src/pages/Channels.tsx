import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { PageHeader } from "../components/Layout";
import { Card, Chip, EmptyState, ErrorNote, Field, Spinner, Toggle } from "../components/ui";
import { api } from "../lib/api";
import type { PublishingChannel } from "../lib/types";

const CHANNEL_NOTE: Record<string, string> = {
  blog: "Canonical Content · SEO 流量來源 · 產出可直接發布的 HTML",
  facebook: "容易閱讀 · 風險重點 · 400–800 字",
  instagram: "Carousel 8 張 + Caption + Hashtags",
};

export default function ChannelsPage() {
  const qc = useQueryClient();
  const { data, isLoading, error } = useQuery({ queryKey: ["channels"], queryFn: api.channels });

  const update = useMutation({
    mutationFn: ({ channel, body }: { channel: string; body: Partial<PublishingChannel> }) =>
      api.updateChannel(channel, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["channels"] }),
  });

  return (
    <>
      <PageHeader title="發布渠道" subtitle="只有加入的渠道會產生內容版本 —— 沒加就不會花錢生" />

      <div className="page-body stack">
        {error && <ErrorNote error={error} />}
        {isLoading && <Spinner />}

        {data && data.length === 0 && (
          <Card>
            <EmptyState
              title="還沒有發布渠道"
              hint="到設定挑要經營的渠道。加了才會產生該平台的內容版本。"
              action={
                <Link to="/setup" className="btn btn-primary">
                  前往設定
                </Link>
              }
            />
          </Card>
        )}

        {data && data.length > 0 && (
          <>
            <div className="note note-warn xs">
              社群平台的實際發布 API 尚未串接。內容會完整產出並可排程，但發布動作會回報
              「待手動發布」—— 刻意不假裝成功，避免你以為已經送出去了。要真正自動發布，
              需在 <code className="mono">backend/app/services/channels.py</code> 實作對應的
              <code className="mono"> ChannelAdapter</code>。
            </div>

            <div className="grid grid-2">
              {data.map((c) => {
                const set = (body: Partial<PublishingChannel>) =>
                  update.mutate({ channel: c.channel, body });

                return (
                  <Card key={c.id}>
                    <div className="row row-between" style={{ marginBottom: "var(--s4)" }}>
                      <div>
                        <h3 className="h2">{c.display_name}</h3>
                        <p className="xs muted" style={{ marginTop: 3 }}>
                          {CHANNEL_NOTE[c.channel] ?? ""}
                        </p>
                      </div>
                      <Chip tone={c.connected ? "good" : "neutral"}>
                        {c.connected ? "已連接" : "未連接"}
                      </Chip>
                    </div>

                    <div className="divide">
                      <Toggle checked={c.connected} onChange={(v) => set({ connected: v })} label="已連接" />
                      <Toggle
                        checked={c.auto_publish}
                        onChange={(v) => set({ auto_publish: v })}
                        label="自動發布"
                        hint="關閉時一律等待人工操作"
                      />
                      <Toggle
                        checked={c.require_approval}
                        onChange={(v) => set({ require_approval: v })}
                        label="需人工核准"
                        hint="開啟時，未核准的內容不會被發布"
                      />
                      <Toggle
                        checked={c.include_link}
                        onChange={(v) => set({ include_link: v })}
                        label="附上文章連結"
                      />
                      <Toggle
                        checked={c.include_research_data}
                        onChange={(v) => set({ include_research_data: v })}
                        label="包含研究數據"
                      />
                      <Toggle
                        checked={c.include_sources}
                        onChange={(v) => set({ include_sources: v })}
                        label="包含資料來源"
                      />
                      <Toggle
                        checked={c.hashtags}
                        onChange={(v) => set({ hashtags: v })}
                        label="產生 Hashtags"
                      />
                    </div>

                    <div className="grid grid-2" style={{ marginTop: "var(--s4)" }}>
                      <Field label="預設發布時間" hint="§27 錯開各平台">
                        <input
                          type="time"
                          className="input"
                          value={c.default_schedule ?? ""}
                          onChange={(e) => set({ default_schedule: e.target.value })}
                        />
                      </Field>
                      <Field label="AI 風格">
                        <select
                          className="select"
                          value={c.ai_style}
                          onChange={(e) => set({ ai_style: e.target.value })}
                        >
                          <option value="professional">專業分析</option>
                          <option value="conversational">口語易讀</option>
                          <option value="executive">管理層摘要</option>
                        </select>
                      </Field>
                    </div>
                  </Card>
                );
              })}
            </div>
          </>
        )}
      </div>
    </>
  );
}
