"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useSemester } from "@/hooks/useSemester";
import { getGoals, getTasks } from "@/lib/api/tasks";
import { cn } from "@/lib/cn";
import { formatMonthDay } from "@/lib/format";
import { queryKeys } from "@/lib/query-keys";
import { addDays, mondayOf, thisWeekStart, todaySeoul } from "@/lib/week";

const WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"];
const MAX_TASKS = 4;

/** "2026-12" → 앞뒤 달로 */
function shiftMonth(month: string, by: number) {
  const [y, m] = month.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1 + by, 1)).toISOString().slice(0, 7);
}

/** 달력. 학기 시작·종료와 목표 기한을 점으로 표시하고, 고른 날이 속한 주의 작업을 보여준다 */
export function CalendarTool() {
  // 이 창은 누른 뒤에만 그려져 프리렌더와 상관없다
  const [today] = useState(() => todaySeoul());
  const [selected, setSelected] = useState(today);
  const [month, setMonth] = useState(today.slice(0, 7));

  const semester = useSemester().data?.semester;
  const goals = useQuery({ queryKey: queryKeys.goals, queryFn: getGoals }).data;
  const week = mondayOf(selected);
  // 이번 주는 레일과 같은 캐시를 쓴다
  const isThisWeek = week === thisWeekStart();
  const tasks = useQuery({
    queryKey: queryKeys.tasks.week(isThisWeek ? undefined : week),
    queryFn: () => getTasks(isThisWeek ? {} : { week_start: week }),
  });

  const events = [
    ...(semester
      ? [
          { date: semester.start_date, text: `${semester.name} 시작` },
          { date: semester.end_date, text: `${semester.name} 종료` },
        ]
      : []),
    ...(goals ?? []).flatMap((g) => (g.deadline ? [{ date: g.deadline, text: `목표 기한 · ${g.title}` }] : [])),
  ];
  const marked = new Set(events.map((e) => e.date));
  const selectedEvents = events.filter((e) => e.date === selected);
  // 미루거나 건너뛴 작업은 레일처럼 뺀다
  const weekTasks = (tasks.data ?? []).filter((t) => t.status !== "postponed" && t.status !== "skipped");

  const first = mondayOf(`${month}-01`);
  const [year, monthNo] = month.split("-").map(Number);
  const navClass = "grid size-8 place-items-center rounded-full text-muted hover:bg-milk hover:text-ink";

  return (
    <div>
      <div className="mb-2 flex items-center">
        <button type="button" aria-label="이전 달" onClick={() => setMonth(shiftMonth(month, -1))} className={navClass}>
          <ChevronLeft size={18} strokeWidth={1.8} aria-hidden="true" />
        </button>
        <p className="tabular flex-1 text-center text-[15px] font-bold" aria-live="polite">
          {year}년 {monthNo}월
        </p>
        <button
          type="button"
          onClick={() => {
            setMonth(today.slice(0, 7));
            setSelected(today);
          }}
          className="rounded-full border border-lav px-2.5 py-0.5 text-[12.5px] text-violet-deep hover:bg-lav-soft/45"
        >
          오늘
        </button>
        <button type="button" aria-label="다음 달" onClick={() => setMonth(shiftMonth(month, 1))} className={navClass}>
          <ChevronRight size={18} strokeWidth={1.8} aria-hidden="true" />
        </button>
      </div>

      <div className="grid grid-cols-7 text-center text-[11.5px] text-muted" aria-hidden="true">
        {WEEKDAYS.map((d) => (
          <span key={d} className="py-1">
            {d}
          </span>
        ))}
      </div>
      <div className="grid grid-cols-7">
        {Array.from({ length: 42 }, (_, i) => {
          const date = addDays(first, i);
          const isSelected = date === selected;
          return (
            <button
              key={date}
              type="button"
              aria-label={`${formatMonthDay(date)} ${WEEKDAYS[i % 7]}요일${date === today ? ", 오늘" : ""}${marked.has(date) ? ", 일정 있음" : ""}`}
              aria-pressed={isSelected}
              onClick={() => {
                setSelected(date);
                setMonth(date.slice(0, 7));
              }}
              className={cn("grid h-9 place-items-center", mondayOf(date) === week && "bg-lav-soft/50")}
            >
              <span
                className={cn(
                  "tabular relative grid size-8 place-items-center rounded-full text-[13.5px]",
                  !date.startsWith(month) && "text-faint",
                  isSelected
                    ? "bg-violet font-bold text-white"
                    : date === today
                      ? "font-bold text-violet-deep ring-1 ring-violet ring-inset"
                      : "hover:bg-lav-soft",
                )}
              >
                {Number(date.slice(8))}
                {marked.has(date) ? (
                  <span
                    className={cn("absolute bottom-[3px] size-1 rounded-full", isSelected ? "bg-white" : "bg-acorn-deep")}
                  />
                ) : null}
              </span>
            </button>
          );
        })}
      </div>

      <div className="mt-3 border-t border-line pt-3 text-[13px]">
        {selectedEvents.map((e) => (
          <p key={e.text} className="mb-1.5 rounded-sm bg-cream px-2.5 py-1 text-acorn-deep">
            {formatMonthDay(e.date)} · {e.text}
          </p>
        ))}
        <p className="mb-1 font-bold">
          {formatMonthDay(week)}~{formatMonthDay(addDays(week, 6))} 할 일
        </p>
        {tasks.isPending ? (
          <p className="text-muted">불러오는 중이에요…</p>
        ) : tasks.isError ? (
          <p className="text-muted">할 일을 불러오지 못했어요.</p>
        ) : weekTasks.length === 0 ? (
          <p className="text-muted">이 주에는 정해진 할 일이 없어요.</p>
        ) : (
          <ul className="space-y-0.5">
            {weekTasks.slice(0, MAX_TASKS).map((t) => (
              <li key={t.id} className={cn("truncate", t.status === "done" && "text-muted line-through")}>
                · {t.title}
                {t.status === "done" ? <span className="sr-only"> (완료)</span> : null}
              </li>
            ))}
            {weekTasks.length > MAX_TASKS ? <li className="text-muted">외 {weekTasks.length - MAX_TASKS}개</li> : null}
          </ul>
        )}
      </div>
    </div>
  );
}
