import { ApiError } from "../lib/api";
import type { ReactNode } from "react";

/* ---- 版面 ---- */

export function Card({
  children,
  padded = true,
  className = "",
}: {
  children: ReactNode;
  padded?: boolean;
  className?: string;
}) {
  return <div className={`card ${padded ? "card-pad" : ""} ${className}`}>{children}</div>;
}

export function SectionTitle({
  title,
  hint,
  action,
}: {
  title: string;
  hint?: string;
  action?: ReactNode;
}) {
  return (
    <div className="section-head">
      <div>
        <h2 className="h2">{title}</h2>
        {hint && <p className="xs muted" style={{ marginTop: 3 }}>{hint}</p>}
      </div>
      {action}
    </div>
  );
}

export function EmptyState({
  title,
  hint,
  action,
}: {
  title: string;
  hint?: string;
  action?: ReactNode;
}) {
  return (
    <div className="empty">
      <p className="empty-title">{title}</p>
      {hint && <p className="empty-hint">{hint}</p>}
      {action && <div style={{ marginTop: 6 }}>{action}</div>}
    </div>
  );
}

export function Spinner({ label }: { label?: string }) {
  return (
    <div className="spinner-wrap">
      <span className="spinner" aria-hidden />
      {label ?? "載入中…"}
    </div>
  );
}

export function ErrorNote({ error }: { error: unknown }) {
  const message = error instanceof Error ? error.message : String(error);
  return <div className="note note-danger xs">載入失敗：{message}</div>;
}

/** 後端沒起來 vs. API 本身出錯 —— 兩者要給不同的指示。 */
export function isOffline(error: unknown): boolean {
  return error instanceof ApiError && error.offline;
}

/**
 * 整頁載入失敗時用這個，不要繼續轉 spinner。
 *
 * 原本的寫法是 `if (isLoading || !form) return <Spinner />`：後端沒回應時
 * isLoading 是 false、資料是 null，於是永遠停在轉圈，而下方的錯誤訊息
 * 永遠到不了 —— 使用者只會看到「頁面進不去」。
 */
export function PageError({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const offline = isOffline(error);
  const message = error instanceof Error ? error.message : String(error);

  return (
    <div className="page-body">
      <div className="empty">
        <p className="h2">{offline ? "連不上後端" : "載入失敗"}</p>
        {offline ? (
          <p className="sm muted" style={{ maxWidth: 460, margin: "8px auto 0" }}>
            前端正常，但 API 沒有回應。請確認後端有在跑：
          </p>
        ) : (
          <p className="sm muted" style={{ maxWidth: 460, margin: "8px auto 0" }}>
            {message}
          </p>
        )}
        {offline && (
          <pre className="code-block" style={{ textAlign: "left", margin: "12px auto 0", maxWidth: 460 }}>
            cd backend{"\n"}.venv/bin/python -m uvicorn app.main:app --reload --port 8000
          </pre>
        )}
        {onRetry && (
          <button className="btn btn-primary" style={{ marginTop: 16 }} onClick={onRetry}>
            重新載入
          </button>
        )}
      </div>
    </div>
  );
}

/* ---- 標籤 ---- */

type Tone = "neutral" | "accent" | "good" | "warn" | "danger";

export function Chip({
  children,
  tone = "neutral",
  mono = false,
}: {
  children: ReactNode;
  tone?: Tone;
  mono?: boolean;
}) {
  const cls = tone === "neutral" ? "" : `chip-${tone}`;
  return <span className={`chip ${cls} ${mono ? "chip-mono" : ""}`}>{children}</span>;
}

/** §35 文章狀態與選題狀態共用。顏色之外一定有文字，不靠顏色單獨傳達。 */
export function StatusBadge({ status }: { status: string }) {
  const map: Record<string, { tone: Tone; label: string }> = {
    DISCOVERED: { tone: "neutral", label: "已發現" },
    RESEARCHING: { tone: "accent", label: "研究中" },
    RESEARCHED: { tone: "accent", label: "研究完成" },
    GENERATING: { tone: "accent", label: "生成中" },
    DRAFT: { tone: "neutral", label: "草稿" },
    REVIEW: { tone: "warn", label: "待審核" },
    APPROVED: { tone: "good", label: "已核准" },
    SCHEDULED: { tone: "accent", label: "已排程" },
    PUBLISHED: { tone: "good", label: "已發布" },
    UPDATED: { tone: "neutral", label: "已更新" },
    FAILED: { tone: "danger", label: "失敗" },
    SUCCESS: { tone: "good", label: "成功" },
    RUNNING: { tone: "accent", label: "執行中" },
    BACKLOG: { tone: "neutral", label: "待辦" },
    PLANNED: { tone: "accent", label: "已排程" },
    WRITING: { tone: "warn", label: "撰寫中" },
    DONE: { tone: "good", label: "已成稿" },
    DROPPED: { tone: "neutral", label: "已捨棄" },
  };
  const s = map[status] ?? { tone: "neutral" as Tone, label: status };
  return <span className={`badge ${s.tone === "neutral" ? "" : `badge-${s.tone}`}`}>{s.label}</span>;
}

/* ---- 表單 ---- */

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="field">
      {label && <span className="label">{label}</span>}
      {children}
      {hint && <span className="hint">{hint}</span>}
    </label>
  );
}

export function Toggle({
  checked,
  onChange,
  label,
  hint,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  label: string;
  hint?: string;
}) {
  return (
    <div className="switch-row">
      <div className="grow">
        {label && <p className="sm" style={{ color: "var(--fg)" }}>{label}</p>}
        {hint && <p className="xs muted" style={{ marginTop: 2 }}>{hint}</p>}
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-label={label || "切換"}
        className="switch"
        onClick={() => onChange(!checked)}
      />
    </div>
  );
}

/** 篩選列用的分段切換。 */
export function Segmented<T extends string>({
  value,
  options,
  onChange,
}: {
  value: T;
  options: { key: T; label: string }[];
  onChange: (v: T) => void;
}) {
  return (
    <div className="segmented">
      {options.map((o) => (
        <button
          key={o.key}
          type="button"
          aria-pressed={value === o.key}
          onClick={() => onChange(o.key)}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

/* ---- 工具 ---- */

export function relativeTime(iso: string | null): string {
  if (!iso) return "—";
  const diff = Date.now() - new Date(iso).getTime();
  const mins = Math.round(diff / 60000);
  if (mins < 1) return "剛剛";
  if (mins < 60) return `${mins} 分鐘前`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `${hours} 小時前`;
  const days = Math.round(hours / 24);
  if (days < 30) return `${days} 天前`;
  return new Date(iso).toLocaleDateString("zh-TW");
}

export function formatDateTime(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("zh-TW", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}
