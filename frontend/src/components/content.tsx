/* 內容經營的共用顯示元件：選題來源、文章類型、受眾、支柱。 */

import type { Brand, Idea } from "../lib/types";
import { Chip } from "./ui";

/** 選題來源用 categorical 色，三色全配對通過 CVD 檢查。 */
export const SOURCE_META: Record<string, { label: string; color: string; hint: string }> = {
  news: { label: "時事", color: "var(--c-hot)", hint: "由情報收集發現的事件，有時效性" },
  manual: { label: "自訂", color: "var(--c-taiwan)", hint: "自己想到的題目" },
};

export const CONTENT_TYPES: Record<string, string> = {
  news: "快訊",
  analysis: "深度分析",
  howto: "教學",
  opinion: "觀點",
  "case-study": "案例",
  comparison: "比較",
  checklist: "檢查清單",
};

export const IDEA_STATUS: Record<string, string> = {
  BACKLOG: "待辦",
  PLANNED: "已排程",
  WRITING: "撰寫中",
  DONE: "已成稿",
  DROPPED: "已捨棄",
};

/** 來源標籤。顏色之外一定附文字。 */
export function SourceTag({ source }: { source: string }) {
  const meta = SOURCE_META[source] ?? { label: source, color: "var(--fg-3)", hint: "" };
  return (
    <span className="row xs" style={{ gap: 5, color: "var(--fg-2)" }} title={meta.hint}>
      <span className="dot" style={{ background: meta.color }} aria-hidden />
      {meta.label}
    </span>
  );
}

export function audienceLabel(brand: Brand | undefined, key: string | null): string {
  if (!key) return "未指定";
  return brand?.audiences.find((a) => a.key === key)?.label ?? key;
}

export function pillarLabel(brand: Brand | undefined, key: string | null): string {
  if (!key) return "未分類";
  return brand?.pillars.find((p) => p.key === key)?.label ?? key;
}

export function IdeaMeta({ idea, brand }: { idea: Idea; brand?: Brand }) {
  return (
    <div className="row row-wrap" style={{ gap: 6 }}>
      <SourceTag source={idea.source} />
      <Chip>{CONTENT_TYPES[idea.content_type] ?? idea.content_type}</Chip>
      {idea.pillar && <Chip>{pillarLabel(brand, idea.pillar)}</Chip>}
      {idea.audience && <Chip tone="accent">{audienceLabel(brand, idea.audience)}</Chip>}
    </div>
  );
}
