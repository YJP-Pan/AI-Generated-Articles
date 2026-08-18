import { Link } from "react-router-dom";

import { Chip } from "./ui";
import type { Source, SourceHealth } from "../lib/types";

/**
 * 來源健康度的顯示規則。
 *
 * 重點是 empty 與 stale 這兩種 —— 它們不會拋錯，來源看起來一切正常，
 * 但實際上早就沒東西進來了。真正會出事的是這種，不是明顯的連線失敗。
 */
export const HEALTH_META: Record<SourceHealth, { label: string; tone: "good" | "warn" | "danger" | "neutral"; dot: string }> = {
  ok: { label: "正常", tone: "good", dot: "dot-good" },
  error: { label: "無法連線", tone: "danger", dot: "dot-danger" },
  empty: { label: "抓不到內容", tone: "danger", dot: "dot-danger" },
  never: { label: "尚未收集", tone: "warn", dot: "dot-warn" },
  stale: { label: "太久沒更新", tone: "warn", dot: "dot-warn" },
  disabled: { label: "已停用", tone: "neutral", dot: "dot-off" },
};

/** 需要使用者處理的狀態。已停用是使用者自己關的，不算問題。 */
export function isBroken(s: Source): boolean {
  return s.health === "error" || s.health === "empty" || s.health === "stale";
}

export function HealthChip({ source }: { source: Source }) {
  const meta = HEALTH_META[source.health] ?? HEALTH_META.ok;
  return <Chip tone={meta.tone}>{meta.label}</Chip>;
}

/** 有來源出問題時的整體警示。放在首頁與情報來源頁。 */
export function SourceAlert({ sources, compact = false }: { sources: Source[]; compact?: boolean }) {
  const broken = sources.filter(isBroken);
  if (broken.length === 0) return null;

  return (
    <div className="note note-danger">
      <p className="body-strong">
        {broken.length} 個情報來源有問題，選題素材會變少
      </p>
      <ul className="xs" style={{ marginTop: 6 }}>
        {broken.slice(0, compact ? 3 : broken.length).map((s) => (
          <li key={s.id} style={{ marginTop: 3 }}>
            · <strong>{s.name}</strong> — {s.health_message}
          </li>
        ))}
        {compact && broken.length > 3 && (
          <li style={{ marginTop: 3 }}>· 還有 {broken.length - 3} 個…</li>
        )}
      </ul>
      {compact && (
        <Link to="/sources" className="btn btn-sm" style={{ marginTop: 10 }}>
          前往情報來源 →
        </Link>
      )}
    </div>
  );
}
