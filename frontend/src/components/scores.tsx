/* ------------------------------------------------------------------ *
 * 分數視覺化
 *
 * 兩組分數，用途不同所以編碼方式不同：
 *  Trend 四分數（§9）＝四個並列類別 → categorical 色，顏色代表身分。
 *  品質四分數（§19）＝有發布門檻 → status 色，顏色代表狀態，並附文字。
 *
 * 每條都直接標數字：aqua/yellow 在白底上對比低於 3:1，可及性規範要求
 * 必須有可見標籤，不能只靠顏色。
 * ------------------------------------------------------------------ */

import type { Topic } from "../lib/types";

const TREND_SCORES = [
  { key: "hot_score", label: "熱度", color: "var(--c-hot)", hint: "新鮮度 30 / 報導家數 25 / 社群互動 20 / 擴散速度 15 / 成長 10" },
  { key: "security_impact_score", label: "資安影響", color: "var(--c-impact)", hint: "CVSS、RCE、認證繞過、PoC、實際利用、CISA KEV、產品普及度" },
  { key: "taiwan_relevance_score", label: "台灣關聯", color: "var(--c-taiwan)", hint: "台灣企業常見資產：Fortinet、QNAP、Synology、VPN、NAS、OT/ICS…" },
  { key: "strategic_relevance_score", label: "戰略關聯", color: "var(--c-strategic)", hint: "AI Security、Agentic AI、供應鏈、雲端、身分、Zero Trust" },
] as const;

export function ScoreBar({
  label,
  value,
  color,
  hint,
  max = 100,
}: {
  label: string;
  value: number;
  color: string;
  hint?: string;
  max?: number;
}) {
  const pct = Math.max(0, Math.min(100, (value / max) * 100));
  return (
    <div title={hint}>
      <div className="meter-head">
        <span className="meter-label">{label}</span>
        <span className="meter-value">{Math.round(value)}</span>
      </div>
      <div
        className="meter-track"
        role="meter"
        aria-valuenow={Math.round(value)}
        aria-valuemin={0}
        aria-valuemax={max}
        aria-label={label}
      >
        <div className="meter-fill" style={{ width: `${pct}%`, background: color }} />
      </div>
    </div>
  );
}

export function TrendScoreGrid({ topic, compact = false }: { topic: Topic; compact?: boolean }) {
  return (
    <div className={compact ? "grid grid-2" : "grid grid-4"} style={{ gap: "var(--s4)" }}>
      {TREND_SCORES.map((s) => (
        <ScoreBar key={s.key} label={s.label} value={topic[s.key]} color={s.color} hint={s.hint} />
      ))}
    </div>
  );
}

export function TrendScoreBadge({ score, size = "md" }: { score: number; size?: "sm" | "md" | "lg" }) {
  const color =
    score >= 85 ? "var(--danger)" : score >= 70 ? "var(--c-impact)" : score >= 50 ? "var(--fg)" : "var(--fg-3)";
  return (
    <div className={`score-badge ${size === "lg" ? "is-lg" : size === "sm" ? "is-sm" : ""}`}>
      <b style={{ color }}>{Math.round(score)}</b>
      {size !== "sm" && <span>Trend</span>}
    </div>
  );
}

/* ---- §19 品質分數 ---- */

export function qualityState(kind: "seo" | "geo" | "evidence" | "freshness", value: number) {
  const threshold = kind === "evidence" ? 85 : 80;
  if (value >= threshold) return { label: "通過", color: "var(--good)" };
  if (value >= threshold - 15) return { label: "偏低", color: "var(--warn)" };
  return { label: "未達標", color: "var(--danger)" };
}

const QUALITY_META = {
  seo: { label: "SEO", rule: "低於 80 禁止自動發布" },
  geo: { label: "GEO", rule: "低於 80 禁止自動發布" },
  evidence: { label: "Evidence", rule: "低於 85 需人工審核；沒有對應事件的文章不適用" },
  freshness: { label: "Freshness", rule: "事件發生到發稿的時間差；沒有對應事件的文章不適用" },
} as const;

export function QualityScore({
  kind,
  value,
}: {
  kind: "seo" | "geo" | "evidence" | "freshness";
  value: number;
}) {
  const state = qualityState(kind, value);
  const meta = QUALITY_META[kind];
  return (
    <div title={meta.rule}>
      <div className="meter-head">
        <span className="meter-label">{meta.label}</span>
        <span className="meter-value">{value}</span>
      </div>
      <div
        className="meter-track"
        role="meter"
        aria-valuenow={value}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={`${meta.label} 分數`}
      >
        <div className="meter-fill" style={{ width: `${value}%`, background: state.color }} />
      </div>
      <span className="meter-note">{state.label}</span>
    </div>
  );
}

export function QualityScoreGrid({
  seo,
  geo,
  evidence,
  freshness,
}: {
  seo: number;
  geo: number;
  evidence: number;
  freshness: number;
}) {
  return (
    <div className="grid grid-4" style={{ gap: "var(--s4)" }}>
      <QualityScore kind="seo" value={seo} />
      <QualityScore kind="geo" value={geo} />
      <QualityScore kind="evidence" value={evidence} />
      <QualityScore kind="freshness" value={freshness} />
    </div>
  );
}

/* ---- 統計磚：單一數字不畫圖 ---- */

export function StatTile({
  label,
  value,
  sub,
  tone = "default",
}: {
  label: string;
  value: string | number;
  sub?: string;
  tone?: "default" | "accent" | "good" | "warn";
}) {
  const cls = tone === "default" ? "" : `is-${tone}`;
  return (
    <div className="card stat">
      <p className="stat-label">{label}</p>
      <p className={`stat-value ${cls}`}>{value}</p>
      {sub && <p className="stat-sub">{sub}</p>}
    </div>
  );
}
