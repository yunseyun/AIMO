"use client";

import { useId, useState, type FormEvent } from "react";
import { Target } from "lucide-react";
import { btn } from "@/components/common/button-styles";
import { DraftResult } from "@/components/chat/cards/DraftResult";
import { useChat } from "@/hooks/useChat";
import { useDraftCard } from "@/hooks/useDraftCard";
import { putAvailability } from "@/lib/api/availability";
import { cn } from "@/lib/cn";
import { formatFullDate, formatMinutes, formatMonthDay } from "@/lib/format";
import type { GoalDraftCard as GoalDraft, GoalDraftItem, GoalDraftWeek } from "@/types/api";

const weekLabel = (weekStart: string) => `${formatMonthDay(weekStart)} 주`;
/** 서버 문구 속 2026-12-21 → 12월 21일 */
const readable = (text: string) => text.replace(/\d{4}-\d{2}-\d{2}/g, formatMonthDay);

/**
 * 목표 확인 카드 (`goal_card` 초안). AI가 대화로 만든 목표·단계·주간 작업을 사용자가 확인한다.
 * - [이대로 확정]: confirm_goal_draft. 이때 처음 저장된다. 서버가 confirmable이라고 한 초안만 누를 수 있다.
 * - [다시 작성]: revise_goal_draft. 이 초안은 닫히고, 바꿀 점은 채팅으로 이어서 말한다.
 * - 가용 시간을 몰라 확정할 수 없으면 카드에서 바로 받아 저장하고 계획을 다시 만들게 한다.
 * 시간 검증 값은 서버가 계산한 weekly_load 그대로 보여준다 (가이드 §8).
 */
export function GoalDraftCard({ data }: { data: GoalDraft }) {
  const draft = useDraftCard(data.draft_id);
  const closed = draft.status !== undefined && draft.status !== "pending";
  const unknownWeeks = data.weekly_load.filter((w) => w.availability_confirmed !== true);

  return (
    <article
      aria-label="목표 확인"
      className={cn("self-stretch rounded-md border border-line bg-card px-4 py-3.5", closed && "bg-milk")}
    >
      <h3 className="flex items-center gap-1.5 text-[15.5px] font-bold">
        <Target size={17} strokeWidth={1.8} aria-hidden="true" className="flex-none text-violet" />
        목표 확인
      </h3>

      <div className="mt-2.5 flex flex-col gap-4">
        {data.goals.map((goal, i) => (
          <DraftGoal key={i} goal={goal} priority={data.priorities[i] ?? null} />
        ))}
      </div>

      <WeeklyLoad weeks={data.weekly_load} />

      {data.notes.length > 0 ? (
        <ul className="mt-3 flex list-disc flex-col gap-1 pl-4 text-[12.5px] text-muted [overflow-wrap:anywhere]">
          {data.notes.map((note, i) => (
            <li key={i}>{readable(note)}</li>
          ))}
        </ul>
      ) : null}

      {closed ? null : (
        <>
          {data.confirmable ? null : (
            <div className="mt-3 rounded-sm bg-pink-bg px-3 py-2.5 text-[12.5px] text-pink-ink [overflow-wrap:anywhere]">
              <p className="font-bold">확정하기 전에 확인할 것이 있어요</p>
              <ul className="mt-1 flex list-disc flex-col gap-0.5 pl-4">
                {[...data.confirmation_requirements, ...data.change_suggestions.map((s) => s.description)].map((text, i) => (
                  <li key={i}>{readable(text)}</li>
                ))}
              </ul>
            </div>
          )}
          {!data.confirmable && unknownWeeks.length > 0 ? (
            <AvailabilityForm weeks={unknownWeeks} disabled={!draft.canAct} />
          ) : null}
          <div className="mt-3.5 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => void draft.run({ type: "confirm_goal_draft", draft_id: data.draft_id }, "이 목표로 확정할게")}
              disabled={!draft.canAct || !data.confirmable}
              className={btn.primary}
            >
              {draft.running === "confirm_goal_draft" ? "저장하는 중…" : "이대로 확정"}
            </button>
            <button
              type="button"
              onClick={() => void draft.run({ type: "revise_goal_draft", draft_id: data.draft_id }, "목표를 다시 작성할게")}
              disabled={!draft.canAct}
              className={btn.outline}
            >
              다시 작성
            </button>
          </div>
        </>
      )}

      <DraftResult draft={draft} savedText="확정한 목표예요" />
    </article>
  );
}

function DraftGoal({ goal, priority }: { goal: GoalDraftItem; priority: string | null }) {
  const weeks = [...new Set(goal.tasks.map((t) => t.week_start))].sort((a, b) => (a ?? "~").localeCompare(b ?? "~"));
  return (
    <section aria-label={goal.title}>
      <h4 className="text-[15px] font-bold [overflow-wrap:anywhere]">{goal.title}</h4>
      {goal.description ? (
        <p className="mt-0.5 text-[13px] text-muted [overflow-wrap:anywhere]">{goal.description}</p>
      ) : null}
      <dl className="tabular mt-1.5 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-[13.5px]">
        <dt className="text-muted">완료 기준</dt>
        <dd className={cn("[overflow-wrap:anywhere]", !goal.completion_criteria && "text-faint")}>
          {goal.completion_criteria || "아직 정하지 않았어요"}
        </dd>
        <dt className="text-muted">기한</dt>
        <dd className={cn(!goal.deadline && "text-faint")}>{goal.deadline ? formatFullDate(goal.deadline) : "미정"}</dd>
        {priority ? (
          <>
            <dt className="text-muted">우선순위</dt>
            <dd className="[overflow-wrap:anywhere]">{priority}</dd>
          </>
        ) : null}
      </dl>

      {goal.milestones.length > 0 ? (
        <>
          <h5 className="mt-3 text-[12.5px] font-bold text-muted">단계</h5>
          <ol className="mt-1 flex flex-col gap-1.5 text-[13.5px]">
            {goal.milestones.map((m, i) => (
              <li key={i} className="flex gap-2">
                <span className="tabular grid size-5 flex-none place-items-center rounded-[7px] bg-lav-soft text-[11.5px] font-bold text-violet-deep">
                  {i + 1}
                </span>
                <span className="min-w-0 [overflow-wrap:anywhere]">
                  {m.title} <span className="text-[12.5px] text-muted">· {m.month_index}개월 차</span>
                  {m.completion_criteria ? (
                    <span className="block text-[12.5px] text-muted">완료 기준 · {m.completion_criteria}</span>
                  ) : null}
                </span>
              </li>
            ))}
          </ol>
        </>
      ) : null}

      <h5 className="mt-3 text-[12.5px] font-bold text-muted">먼저 할 작업</h5>
      {goal.tasks.length === 0 ? (
        <p className="mt-1 text-[12.5px] text-faint">아직 배정한 작업이 없어요</p>
      ) : (
        weeks.map((week) => (
          <div key={week ?? "none"} className="mt-1">
            <p className="text-[12.5px] text-violet-deep">{week ? weekLabel(week) : "주 미정"}</p>
            <ul className="mt-0.5 flex flex-col gap-1 text-[13.5px]">
              {goal.tasks
                .filter((t) => t.week_start === week)
                .map((t, i) => (
                  <li key={i} className="flex items-baseline justify-between gap-3">
                    <span className="min-w-0 [overflow-wrap:anywhere]">
                      {t.title}
                      {t.done_criteria ? <span className="block text-[12.5px] text-muted">{t.done_criteria}</span> : null}
                    </span>
                    <span className="tabular flex-none text-[12.5px] text-muted">{formatMinutes(t.est_minutes)}</span>
                  </li>
                ))}
            </ul>
          </div>
        ))
      )}
    </section>
  );
}

function WeeklyLoad({ weeks }: { weeks: GoalDraftWeek[] }) {
  if (weeks.length === 0) return null;
  return (
    <section aria-label="주별 시간" className="tabular mt-3.5 rounded-sm bg-milk px-3 py-2.5 text-[12.5px]">
      <h4 className="font-bold text-muted">주별 시간</h4>
      <ul className="mt-1 flex flex-col gap-1">
        {weeks.map((w) => (
          <li key={w.week_start} className="flex flex-wrap justify-between gap-x-3">
            <span>
              {weekLabel(w.week_start)} <span className="text-muted">· 새 작업 {formatMinutes(w.new_minutes)}</span>
            </span>
            <span className={cn(w.feasible === false ? "font-bold text-pink-ink" : "text-muted")}>
              전체 {formatMinutes(w.remaining_minutes)} /{" "}
              {w.available_minutes === null
                ? "가용 시간 모름"
                : `가용 ${formatMinutes(w.available_minutes)}${w.availability_confirmed ? "" : " (확인 전)"}`}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** 주마다 쓸 수 있는 전체 시간을 받아 저장하고, 그 시간에 맞춰 계획을 다시 만들게 한다. */
function AvailabilityForm({ weeks, disabled }: { weeks: GoalDraftWeek[]; disabled: boolean }) {
  const id = useId();
  const chat = useChat();
  // 지난주 값 같은 제안값이 있으면 채워 두고, 없으면 비워 둔다 (임의로 정하지 않는다)
  const [hours, setHours] = useState<Record<string, string>>(() =>
    Object.fromEntries(weeks.map((w) => [w.week_start, w.available_minutes === null ? "" : String(w.available_minutes / 60)])),
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const values = weeks.map((w) => ({ week: w.week_start, text: hours[w.week_start].trim(), hours: Number(hours[w.week_start]) }));
    if (values.some((v) => v.text === "" || !Number.isFinite(v.hours) || v.hours < 0 || v.hours > 168)) {
      return setError("주마다 0~168 사이의 시간을 적어 주세요.");
    }
    setError(null);
    setSaving(true);
    try {
      for (const v of values) {
        await putAvailability({ week_start: v.week, available_minutes: Math.round(v.hours * 60), source: "user" });
      }
      chat.send("계획 다시 생성");
    } catch (err) {
      setError(err instanceof Error ? err.message : "저장하지 못했어요. 잠시 뒤 다시 시도해 주세요.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={(e) => void submit(e)} noValidate aria-label="가용 시간 입력" className="mt-3 flex flex-col gap-2 text-[13.5px]">
      <p className="text-muted">공부와 활동에 쓸 수 있는 시간을 주마다 알려주세요.</p>
      {weeks.map((w) => (
        <div key={w.week_start} className="flex items-center gap-2">
          <label htmlFor={`${id}-${w.week_start}`} className="min-w-[92px]">
            {weekLabel(w.week_start)}
          </label>
          <input
            id={`${id}-${w.week_start}`}
            type="number"
            inputMode="decimal"
            min={0}
            max={168}
            step={0.5}
            value={hours[w.week_start]}
            onChange={(e) => {
              setHours((v) => ({ ...v, [w.week_start]: e.target.value }));
              setError(null);
            }}
            className="tabular w-20 rounded-[12px] border border-line-strong bg-white px-3 py-1.5 text-[14px] text-ink focus:border-violet focus:outline-none focus:ring-3 focus:ring-violet/15"
          />
          <span>시간</span>
        </div>
      ))}
      {error ? (
        <p role="alert" className="text-[12.5px] text-pink-ink">
          {error}
        </p>
      ) : null}
      <button type="submit" disabled={disabled || saving} className={cn(btn.primary, "self-start")}>
        {saving ? "저장하는 중…" : "이 시간으로 계획 다시 만들기"}
      </button>
    </form>
  );
}
