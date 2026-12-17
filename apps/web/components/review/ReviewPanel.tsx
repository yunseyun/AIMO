"use client";

import { useState, type ReactNode } from "react";
import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { petReact } from "@/components/character/pet-reactions";
import { btn } from "@/components/common/button-styles";
import { EmptyState } from "@/components/common/EmptyState";
import { useAskInChat } from "@/hooks/useAskInChat";
import { useSemester } from "@/hooks/useSemester";
import { getMemories } from "@/lib/api/memories";
import { createWeeklyReview, getWeeklyReview } from "@/lib/api/reviews";
import { getGoals, getProgress, getRoadmap, getTask } from "@/lib/api/tasks";
import { cn } from "@/lib/cn";
import { formatMinutes, formatMonthDay } from "@/lib/format";
import { queryKeys } from "@/lib/query-keys";
import { addDays, mondayOf, thisWeekStart } from "@/lib/week";
import type { ProgressEvent, WeeklyReview } from "@/types/api";

/**
 * 주간 회고 패널 (가이드 §4.5 "회고", service-policy 회고 신뢰성).
 * - 수치는 서버가 센 값만 쓰고, 화면에서 평가·해석·퍼센트를 만들지 않는다.
 * - 회고는 만든 시점의 기록으로 고정되므로, 사용자가 눌렀을 때만 만든다.
 * - 학기 리포트는 API가 없어 두지 않는다.
 */
export function ReviewPanel() {
  const [offset, setOffset] = useState(0);
  const semester = useSemester();
  const review = useQuery({
    queryKey: queryKeys.reviews.week(offset),
    // 오늘 날짜는 렌더링 중에 읽지 않는다
    queryFn: async () => {
      const week = addDays(thisWeekStart(), offset * 7);
      return { week, review: await getWeeklyReview(week) };
    },
  });
  const chat = useAskInChat();
  const week = review.data?.week;
  const firstWeek = semester.data ? mondayOf(semester.data.semester.start_date) : null;

  const nav = "grid size-8 place-items-center rounded-full text-muted hover:bg-milk hover:text-ink disabled:opacity-30";
  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-center gap-2">
        <button
          type="button"
          aria-label="이전 주"
          onClick={() => setOffset((o) => o - 1)}
          disabled={!week || (firstWeek !== null && week <= firstWeek)}
          className={nav}
        >
          <ChevronLeft size={18} aria-hidden="true" />
        </button>
        <p aria-live="polite" className="tabular min-w-[190px] text-center text-[14px]">
          <b className="font-bold">{offset === 0 ? "이번 주" : offset === -1 ? "지난주" : `${-offset}주 전`}</b>
          <span className="text-muted">
            {week ? ` · ${formatMonthDay(week)} – ${formatMonthDay(addDays(week, 6))}` : ""}
          </span>
        </p>
        <button
          type="button"
          aria-label="다음 주"
          onClick={() => setOffset((o) => o + 1)}
          disabled={offset >= 0}
          className={nav}
        >
          <ChevronRight size={18} aria-hidden="true" />
        </button>
      </div>

      {review.isPending ? (
        <div className="h-40 animate-pulse rounded-[20px] bg-milk" role="status" aria-label="회고를 불러오는 중" />
      ) : review.isError ? (
        <div className="flex flex-col items-center gap-2 py-10 text-center" role="alert">
          <p className="text-[14px] text-muted">회고를 불러오지 못했어요.</p>
          <button type="button" onClick={() => void review.refetch()} className={btn.outline}>
            다시 불러오기
          </button>
        </div>
      ) : review.data.review ? (
        <ReviewDetail key={review.data.review.id} review={review.data.review} />
      ) : (
        <CreateReview week={review.data.week} offset={offset} />
      )}

      <button
        type="button"
        onClick={() => chat.ask(offset === 0 ? "이번 주 회고하기" : `${formatMonthDay(week!)} 주 회고하기`)}
        disabled={chat.disabled || !week}
        className={cn(btn.outline, "w-full py-2.5")}
      >
        AI와 회고하기
      </button>
    </div>
  );
}

function CreateReview({ week, offset }: { week: string; offset: number }) {
  const queryClient = useQueryClient();
  const create = useMutation({
    mutationFn: () => createWeeklyReview(week),
    onSuccess: (review) => {
      queryClient.setQueryData(queryKeys.reviews.week(offset), { week, review });
      petReact("review");
      void queryClient.invalidateQueries({ queryKey: queryKeys.rewards });
    },
  });
  return (
    <EmptyState
      title="아직 이 주의 회고가 없어요"
      hint="만든 뒤에 추가한 기록은 이 회고에 들어가지 않아요. 한 주를 마무리할 때 만들어 보세요."
      action={
        <>
          <button type="button" onClick={() => create.mutate()} disabled={create.isPending} className={btn.primary}>
            {create.isPending ? "기록을 모으는 중…" : "회고 만들기"}
          </button>
          {create.isError ? (
            <p role="alert" className="mt-2 text-[12.5px] text-pink-ink">
              {create.error.message}
            </p>
          ) : null}
        </>
      }
    />
  );
}

/** AI 문장이 아직 없을 때: 서버가 센 수치를 문장으로만 옮긴다 */
function factLine({ metrics: m }: WeeklyReview): string {
  const parts = [
    m.completed_task_count ? `완료 ${m.completed_task_count}개` : null,
    m.partial_task_count ? `일부 진행 ${m.partial_task_count}개` : null,
    m.postponed_task_count ? `미룸 ${m.postponed_task_count}개` : null,
    m.skipped_task_count ? `건너뜀 ${m.skipped_task_count}개` : null,
  ].filter(Boolean);
  return parts.length ? `이 주에 ${parts.join(", ")}를 기록했어요.` : "판단할 실행 기록이 아직 부족해요.";
}

function ReviewDetail({ review }: { review: WeeklyReview }) {
  const { metrics: m, references } = review;
  const items = useQueries({
    queries: references.map((r) => ({
      queryKey: [...queryKeys.tasks.detail(r.task_id), "review", r.event_id],
      queryFn: async () => {
        const [task, events] = await Promise.all([getTask(r.task_id), getProgress(r.task_id)]);
        return { title: task.title, event: events.find((e) => e.id === r.event_id) };
      },
    })),
  });
  const loading = items.some((i) => i.isPending);
  const failed = items.some((i) => i.isError);
  const records = items
    .map((i) => i.data)
    .filter((d): d is { title: string; event: ProgressEvent } => d?.event !== undefined);
  const done = records.filter((r) => r.event.status === "done");
  const reasons = records.filter((r) => r.event.reason?.trim());

  return (
    <ol className="flex flex-col gap-3">
      <Item n={1} title="이번 주 한 줄 요약">
        <p className="[overflow-wrap:anywhere]">{review.narrative ?? factLine(review)}</p>
      </Item>

      <Item n={2} title="실제로 쌓인 결과">
        <dl className="tabular grid grid-cols-4 gap-2 text-center">
          {[
            ["완료", m.completed_task_count],
            ["일부 진행", m.partial_task_count],
            ["미룸", m.postponed_task_count],
            ["건너뜀", m.skipped_task_count],
          ].map(([label, value]) => (
            <div key={label} className="flex flex-col-reverse rounded-sm bg-milk py-2">
              <dt className="text-[12px] text-muted">{label}</dt>
              <dd className="text-[17px] font-bold">{value}</dd>
            </div>
          ))}
        </dl>
        {m.completed_est_minutes > 0 ? (
          <p className="mt-2 text-[12.5px] text-muted">완료한 작업의 예상 시간 합계 {formatMinutes(m.completed_est_minutes)}</p>
        ) : null}
        {done.length > 0 ? (
          <ul className="mt-2 flex list-disc flex-col gap-0.5 pl-4">
            {done.map((r) => (
              <li key={r.event.id} className="[overflow-wrap:anywhere]">
                {r.title}
              </li>
            ))}
          </ul>
        ) : null}
        {failed ? <p className="mt-2 text-[12.5px] text-faint">일부 작업 내용은 불러오지 못했어요.</p> : null}
        <GoalStages />
      </Item>

      <Item n={3} title="막혔던 지점과 맥락">
        {reasons.length > 0 ? (
          <ul className="flex flex-col gap-1.5">
            {reasons.map((r) => (
              <li key={r.event.id} className="[overflow-wrap:anywhere]">
                “{r.event.reason}” <span className="text-[12.5px] text-muted">· {r.title}</span>
              </li>
            ))}
          </ul>
        ) : (
          <Faint>{loading ? "불러오는 중…" : "이 주에 남긴 사유가 없어요."}</Faint>
        )}
      </Item>

      <Item n={4} title="AI가 발견한 패턴">
        <Patterns />
      </Item>

      <Item n={5} title="다음 주 한 가지 제안">
        <Faint>아래 [AI와 회고하기]에서 이야기하며 함께 정해요.</Faint>
      </Item>
    </ol>
  );
}

function Item({ n, title, children }: { n: number; title: string; children: ReactNode }) {
  return (
    <li className="rounded-[20px] border border-line px-5 py-4 text-[14px]">
      <h2 className="mb-2 flex items-center gap-2 text-[15px] font-bold">
        <span className="tabular grid size-6 flex-none place-items-center rounded-[8px] bg-lav-soft text-[12.5px] text-violet-deep">
          {n}
        </span>
        {title}
      </h2>
      {children}
    </li>
  );
}

const Faint = ({ children }: { children: ReactNode }) => <p className="text-[13px] text-muted">{children}</p>;

/** 목표별 단계 진행. 지난 회고를 보고 있어도 지금 상태라는 것을 밝힌다 */
function GoalStages() {
  const goals = useQuery({ queryKey: queryKeys.goals, queryFn: getGoals });
  const roadmaps = useQueries({
    queries: (goals.data ?? []).map((g) => ({
      queryKey: queryKeys.tasks.roadmap(g.id),
      queryFn: () => getRoadmap(g.id),
    })),
  });
  const ready = roadmaps.map((r) => r.data).filter((r) => r !== undefined && r.milestones.length > 0);
  if (ready.length === 0) return null;
  return (
    <div className="mt-3 border-t border-line pt-3">
      <h3 className="text-[12.5px] font-bold text-muted">목표별 단계 · 지금 기준</h3>
      <ul className="mt-1.5 flex flex-col gap-2">
        {ready.map((r) => {
          const total = r!.milestones.length;
          const doneCount = r!.milestones.filter((x) => x.status === "done").length;
          return (
            <li key={r!.goal.id}>
              <p className="flex justify-between gap-3 text-[13px]">
                <span className="min-w-0 truncate">{r!.goal.title}</span>
                <span className="tabular flex-none text-muted">
                  {total}단계 중 {doneCount}단계 완료
                </span>
              </p>
              <div className="mt-1 flex gap-1" aria-hidden="true">
                {r!.milestones.map((x) => (
                  <i key={x.id} className={cn("h-1.5 flex-1 rounded-full", x.status === "done" ? "bg-violet" : "bg-lav-soft")} />
                ))}
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/** 기록에서 추론한 기억. 사용자가 확인한 것과 아직 가설인 것을 구분한다 */
function Patterns() {
  const memories = useQuery({ queryKey: queryKeys.memories, queryFn: getMemories });
  if (memories.isPending) return <Faint>불러오는 중…</Faint>;
  if (memories.isError) return <Faint>패턴을 불러오지 못했어요.</Faint>;
  const patterns = memories.data.filter((x) => x.kind === "inferred" && x.status === "active");
  if (patterns.length === 0) return <Faint>아직 판단할 기록이 충분하지 않아요.</Faint>;
  return (
    <ul className="flex flex-col gap-2">
      {patterns.map((x) => (
        <li key={x.id} className="[overflow-wrap:anywhere]">
          <span
            className={cn(
              "mr-1.5 rounded-full px-2 py-0.5 text-[11.5px]",
              x.last_confirmed_at ? "bg-ok-bg text-ok-ink" : "bg-pending-bg text-muted",
            )}
          >
            {x.last_confirmed_at ? "확인된 경향" : "가설"}
          </span>
          {x.content}
          {x.sample_size ? <span className="text-[12.5px] text-muted"> · 기록 {x.sample_size}개 기준</span> : null}
        </li>
      ))}
    </ul>
  );
}
