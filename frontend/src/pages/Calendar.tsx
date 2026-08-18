import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { PageHeader } from "../components/Layout";
import { SOURCE_META, SourceTag, audienceLabel } from "../components/content";
import { StatTile } from "../components/scores";
import { Card, EmptyState, ErrorNote, SectionTitle, Spinner, StatusBadge } from "../components/ui";
import { SourceAlert } from "../components/sourceHealth";
import { api } from "../lib/api";
import type { CalendarEntry } from "../lib/types";

const WEEKDAYS = ["一", "二", "三", "四", "五", "六", "日"];

function mondayOf(d: Date): Date {
  const copy = new Date(d);
  copy.setHours(0, 0, 0, 0);
  copy.setDate(copy.getDate() - ((copy.getDay() + 6) % 7)); // 週日=0 → 6
  return copy;
}

function sameDay(a: Date, b: Date): boolean {
  return a.toDateString() === b.toDateString();
}

export default function CalendarPage() {
  const qc = useQueryClient();
  const { data, isLoading, error } = useQuery({ queryKey: ["calendar"], queryFn: api.calendar });
  const { data: brand } = useQuery({ queryKey: ["brand"], queryFn: api.brand });
  const { data: sources } = useQuery({ queryKey: ["sources"], queryFn: api.sources });

  const invalidate = () => qc.invalidateQueries();
  const autoSchedule = useMutation({ mutationFn: () => api.autoSchedule(4), onSuccess: invalidate });
  const runJob = useMutation({ mutationFn: api.runArticleJob, onSuccess: invalidate });

  const today = new Date();
  const start = mondayOf(today);
  start.setDate(start.getDate() - 7); // 從上週開始，看得到剛發過什麼
  // 5 週：上週 + 未來四週。再多下面會出現大片空白。
  const weeks = Array.from({ length: 5 }, (_, w) =>
    Array.from({ length: 7 }, (_, d) => {
      const day = new Date(start);
      day.setDate(start.getDate() + w * 7 + d);
      return day;
    }),
  );

  const byDay = new Map<string, CalendarEntry[]>();
  (data?.entries ?? []).forEach((e) => {
    const key = new Date(e.date).toDateString();
    byDay.set(key, [...(byDay.get(key) ?? []), e]);
  });

  const weekStart = mondayOf(today);
  const weekEnd = new Date(weekStart);
  weekEnd.setDate(weekEnd.getDate() + 7);
  const plannedThisWeek = (data?.entries ?? []).filter((e) => {
    const d = new Date(e.date);
    return d >= weekStart && d < weekEnd;
  }).length;

  const upcoming = (data?.entries ?? []).filter(
    (e) => e.kind === "idea" && new Date(e.date) >= today,
  );

  return (
    <>
      <PageHeader
        title="內容行事曆"
        subtitle={brand?.name ? `${brand.name} — 這幾週要發什麼` : "設定品牌後，選題與語氣才會有品牌感"}
        actions={
          <>
            <button className="btn" onClick={() => autoSchedule.mutate()} disabled={autoSchedule.isPending}>
              {autoSchedule.isPending ? "排程中…" : "自動排入行事曆"}
            </button>
            <button className="btn btn-primary" onClick={() => runJob.mutate()} disabled={runJob.isPending}>
              產生今日文章
            </button>
          </>
        }
      />

      <div className="page-body stack">
        {error && <ErrorNote error={error} />}
        {isLoading && <Spinner />}
        {sources && <SourceAlert sources={sources} compact />}

        {brand && !brand.configured && (
          <div className="note note-warn">
            <p className="body-strong">還沒設定品牌</p>
            <p className="xs" style={{ marginTop: 4 }}>
              還缺：{brand.missing.join("、")}。AI 不知道你是誰、寫給誰看、什麼語氣，
              產出的文章會沒有品牌人格。
            </p>
            <Link to="/brand" className="btn btn-sm" style={{ marginTop: 10 }}>
              前往設定品牌 →
            </Link>
          </div>
        )}

        {data && (
          <>
            <section className="grid grid-3">
              <StatTile
                label="本週已排"
                value={`${plannedThisWeek} / ${data.weekly_target}`}
                sub={plannedThisWeek >= data.weekly_target ? "達到目標" : "低於每週目標"}
                tone={plannedThisWeek >= data.weekly_target ? "good" : "warn"}
              />
              <StatTile label="選題庫待辦" value={data.backlog_count} sub="還沒排進行事曆的題目" />
              <StatTile
                label="未排程"
                value={data.unplanned_count}
                sub="按「自動排入行事曆」處理"
                tone={data.unplanned_count > 0 ? "accent" : "default"}
              />
            </section>

            <section>
              <SectionTitle
                title="行事曆"
                hint="排定要寫的選題、已排程的渠道發布、已發布的文章"
                action={
                  <div className="row" style={{ gap: 14 }}>
                    {Object.entries(SOURCE_META).map(([key, meta]) => (
                      <span key={key} className="row xs muted" style={{ gap: 5 }}>
                        <span className="dot" style={{ background: meta.color }} aria-hidden />
                        {meta.label}
                      </span>
                    ))}
                  </div>
                }
              />

              <Card padded={false}>
                <div className="scroll-x">
                  <div className="cal">
                    <div className="cal-head">
                      {WEEKDAYS.map((d) => (
                        <div key={d}>週{d}</div>
                      ))}
                    </div>

                    {weeks.map((week, wi) => (
                      <div className="cal-week" key={wi}>
                        {week.map((day) => {
                          const entries = byDay.get(day.toDateString()) ?? [];
                          const isToday = sameDay(day, today);
                          const isPast = day < today && !isToday;
                          return (
                            <div
                              key={day.toISOString()}
                              className={`cal-day ${isPast ? "is-past" : ""} ${isToday ? "is-today" : ""}`}
                            >
                              <span className={`cal-date ${isToday ? "is-today" : ""}`}>
                                {day.getDate()}
                              </span>
                              {day.getDate() === 1 && (
                                <span className="xs muted" style={{ marginLeft: 4 }}>
                                  {day.getMonth() + 1} 月
                                </span>
                              )}
                              {entries.map((e) => (
                                <CalendarChip key={`${e.kind}-${e.id}`} entry={e} />
                              ))}
                            </div>
                          );
                        })}
                      </div>
                    ))}
                  </div>
                </div>
              </Card>
            </section>

            <section>
              <SectionTitle
                title="接下來要寫的"
                action={
                  <Link to="/ideas" className="xs">
                    選題庫 →
                  </Link>
                }
              />
              <Card padded={false}>
                {upcoming.length === 0 ? (
                  <EmptyState
                    title="行事曆上沒有待寫的題目"
                    hint="到選題庫按「從熱門時事找題」，再按「自動排入行事曆」。"
                    action={
                      <Link to="/ideas" className="btn btn-primary">
                        前往選題庫
                      </Link>
                    }
                  />
                ) : (
                  <ul className="divide">
                    {upcoming.slice(0, 10).map((e) => (
                      <li className="list-row" key={e.id}>
                        <span className="xs muted num shrink-0" style={{ width: 46 }}>
                          {new Date(e.date).toLocaleDateString("zh-TW", {
                            month: "2-digit",
                            day: "2-digit",
                          })}
                        </span>
                        <div className="grow">
                          <p className="sm truncate" style={{ color: "var(--fg)" }}>
                            {e.title}
                          </p>
                          <div className="row" style={{ gap: 10, marginTop: 2 }}>
                            {e.source && <SourceTag source={e.source} />}
                            {e.audience && (
                              <span className="xs muted">給{audienceLabel(brand, e.audience)}</span>
                            )}
                          </div>
                        </div>
                        <StatusBadge status={e.status} />
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            </section>
          </>
        )}
      </div>
    </>
  );
}

function CalendarChip({ entry }: { entry: CalendarEntry }) {
  const published = entry.status === "PUBLISHED";
  const color = published
    ? "var(--good)"
    : entry.source
      ? SOURCE_META[entry.source]?.color
      : "var(--fg-3)";

  const body = (
    <>
      <b className="clamp-2">{entry.title}</b>
      {entry.channel && <small>{entry.channel}</small>}
    </>
  );

  const props = {
    className: "cal-entry",
    style: { borderLeftColor: color },
    title: `${entry.title}${entry.channel ? `（${entry.channel}）` : ""}`,
  };

  return entry.article_id ? (
    <Link to={`/articles/${entry.article_id}`} {...props}>
      {body}
    </Link>
  ) : (
    <Link to="/ideas" {...props}>
      {body}
    </Link>
  );
}
