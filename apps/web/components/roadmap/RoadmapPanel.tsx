"use client";

import type { ReactNode } from "react";
import { useQueries, useQuery } from "@tanstack/react-query";
import { Check, Target } from "lucide-react";
import { btn } from "@/components/common/button-styles";
import { EmptyState } from "@/components/common/EmptyState";
import { SeedDataButton } from "@/components/common/SeedDataButton";
import { TaskRow } from "@/components/rail/TaskRow";
import { useChat } from "@/hooks/useChat";
import { useTaskCheck } from "@/hooks/useTaskCheck";
import { getGoals, getRoadmap } from "@/lib/api/tasks";
import { cn } from "@/lib/cn";
import { formatMonthDay } from "@/lib/format";
import { queryKeys } from "@/lib/query-keys";
import type { Roadmap, Task } from "@/types/api";

/**
 * 로드맵 패널 (가이드 §4.5 "로드맵"). 목표마다 GET /goals/{id}/roadmap.
 * - 진행 중 단계 = 완료(done)가 아닌 첫 마일스톤. [AI에게 이 단계 수정 요청]은 그 단계에만 둔다.
 * - 작업이 연결된 단계는 진행 중이 아니어도 작업을 펼친다 (이번 주에 다음 단계 작업을 미리 할 수 있다).
 * - 라벨은 month_index 기준 "N개월 차" (날짜가 아니라 목표 안의 상대 순서).
 * - 목표 우선순위는 Goal에 없는 필드라 표시하지 않는다 (가이드 §8).
 * - 작업 체크는 레일과 같은 실행 기록(POST /tasks/{id}/progress)이고, 로드맵·레일·부하가 함께 갱신된다.
 */
export function RoadmapPanel() {
  const goals = useQuery({ queryKey: queryKeys.goals, queryFn: getGoals });
  const roadmaps = useQueries({
    queries: (goals.data ?? []).map((g) => ({
      queryKey: queryKeys.tasks.roadmap(g.id),
      queryFn: () => getRoadmap(g.id),
    })),
  });
  const check = useTaskCheck();
  const chat = useChat();

  if (goals.isPending || roadmaps.some((r) => r.isPending)) return <RoadmapSkeleton />;
  if (goals.isError || roadmaps.some((r) => r.isError)) {
    return (
      <div className="flex flex-col items-center gap-2 py-10 text-center" role="alert">
        <p className="text-[14px] text-muted">로드맵을 불러오지 못했어요.</p>
        <button
          type="button"
          onClick={() => {
            void goals.refetch();
            roadmaps.forEach((r) => void r.refetch());
          }}
          className={btn.outline}
        >
          다시 불러오기
        </button>
      </div>
    );
  }
  if (roadmaps.length === 0) {
    return (
      <EmptyState
        title="아직 로드맵이 없어요"
        hint="목표를 정하면 월별 단계와 이번 주 작업이 여기에 나타나요."
        action={<SeedDataButton />}
      />
    );
  }

  const rowProps = (t: Task) => ({
    task: t,
    onToggle: check.toggle,
    onUndo: check.undo,
    pending: check.pendingTaskId === t.id,
    locked: check.isPending && check.pendingTaskId !== t.id,
    notice: check.notice?.taskId === t.id ? check.notice : null,
  });

  return (
    <div className="flex flex-col gap-4">
      {roadmaps.map((r) => (
        <GoalRoadmap
          key={r.data!.goal.id}
          roadmap={r.data!}
          renderTask={(t) => <TaskRow key={t.id} {...rowProps(t)} />}
          onAsk={chat.send}
          chatBusy={chat.isWaiting || chat.isLoading}
        />
      ))}
    </div>
  );
}

function GoalRoadmap({
  roadmap,
  renderTask,
  onAsk,
  chatBusy,
}: {
  roadmap: Roadmap;
  renderTask: (t: Task) => ReactNode;
  onAsk: (text: string) => void;
  chatBusy: boolean;
}) {
  const { goal, milestones, unassigned_tasks } = roadmap;
  const currentIndex = milestones.findIndex((m) => m.status !== "done");
  const allTasks = [...milestones.flatMap((m) => m.tasks), ...unassigned_tasks];
  const doneTasks = allTasks.filter((t) => t.status === "done").length;

  const progress =
    milestones.length === 0
      ? "아직 단계가 없어요"
      : currentIndex === -1
        ? `${milestones.length}단계 모두 완료`
        : `${currentIndex + 1}/${milestones.length}단계 진행 중`;

  return (
    <article aria-label={goal.title} className="flex flex-col gap-2.5 rounded-[20px] border border-line px-5 py-[18px]">
      <div className="flex items-center gap-2.5">
        <Target size={20} strokeWidth={1.8} aria-hidden="true" className="flex-none text-violet" />
        <h2 className="text-[17px] font-bold [overflow-wrap:anywhere]">{goal.title}</h2>
      </div>
      <p className="text-[13px] text-muted [overflow-wrap:anywhere]">
        완료 기준 · {goal.completion_criteria || "아직 정하지 않았어요"} · 기한{" "}
        {goal.deadline ? formatMonthDay(goal.deadline) : "미정"}
      </p>
      <p className="tabular text-[13px] text-muted">
        {progress}
        {allTasks.length ? ` · 작업 ${doneTasks}/${allTasks.length} 완료` : ""}
      </p>

      {milestones.length ? (
        <ol className="mt-1 flex flex-col">
          {milestones.map((m, i) => {
            const active = i === currentIndex;
            const done = m.status === "done";
            const last = i === milestones.length - 1;
            return (
              <li key={m.id} className="relative grid grid-cols-[30px_1fr] gap-2.5 pb-3.5 last:pb-0">
                {/* 다음 단계로 이어지는 선. 진행 중 구간은 lav */}
                {!last ? (
                  <span
                    aria-hidden="true"
                    className={cn("absolute bottom-0.5 left-[14px] top-[32px] w-0.5", active ? "bg-lav" : "bg-line")}
                  />
                ) : null}
                <span
                  className={cn(
                    "tabular grid size-[30px] place-items-center rounded-[10px] text-[14px] font-bold",
                    active ? "bg-violet text-white" : done ? "bg-ok-bg text-ok-ink" : "bg-milk text-muted",
                  )}
                >
                  {done ? <Check size={15} strokeWidth={2.6} aria-label={`${i + 1}단계 완료`} /> : i + 1}
                </span>
                <div className="min-w-0">
                  <h3 className="flex flex-wrap items-center gap-1.5 pt-1 text-[15px] font-normal">
                    <b className="font-bold">{m.month_index}개월 차</b>
                    <span className="[overflow-wrap:anywhere]">· {m.title}</span>
                    {active ? (
                      <span className="rounded-full bg-lav-soft px-2.5 py-[3px] text-[12px] leading-none text-violet-deep">
                        진행 중
                      </span>
                    ) : done ? (
                      <span className="rounded-full bg-ok-bg px-2.5 py-[3px] text-[12px] leading-none text-ok-ink">
                        완료
                      </span>
                    ) : null}
                  </h3>
                  {m.completion_criteria ? (
                    <p className="mt-0.5 text-[12.5px] text-muted [overflow-wrap:anywhere]">
                      완료 기준 · {m.completion_criteria}
                    </p>
                  ) : null}

                  {/* 작업이 연결된 단계는 진행 중이 아니어도 작업을 보여준다 (이번 주에 다음 단계 작업을 미리 할 수 있다) */}
                  {m.tasks.length ? (
                    <ul className="mt-1.5">{m.tasks.map(renderTask)}</ul>
                  ) : active ? (
                    <p className="mt-1 text-[12.5px] text-faint">
                      이번 주 작업은 다음 계획 때 가용 시간 안에서 함께 만들어요
                    </p>
                  ) : done ? null : (
                    <p className="mt-1 text-[12.5px] text-faint">구체적인 작업은 이 단계가 가까워지면 만들어요</p>
                  )}
                  {active ? (
                    <button
                      type="button"
                      onClick={() => onAsk(`${goal.title}의 ${m.month_index}개월 차 "${m.title}" 단계를 수정하고 싶어`)}
                      disabled={chatBusy}
                      className={cn(btn.ghost, "mt-2 w-full")}
                    >
                      AI에게 이 단계 수정 요청
                    </button>
                  ) : null}
                </div>
              </li>
            );
          })}
        </ol>
      ) : null}

      {unassigned_tasks.length ? (
        <section aria-label="단계에 연결되지 않은 작업" className="mt-1 rounded-sm bg-milk px-3.5 pb-1 pt-2.5">
          <h3 className="text-[12.5px] font-normal text-muted">단계에 연결되지 않은 작업 {unassigned_tasks.length}개</h3>
          <ul>{unassigned_tasks.map(renderTask)}</ul>
        </section>
      ) : null}
    </article>
  );
}

function RoadmapSkeleton() {
  return (
    <div className="flex animate-pulse flex-col gap-4" role="status" aria-label="로드맵을 불러오는 중">
      {[0, 1].map((i) => (
        <div key={i} className="rounded-[20px] border border-line px-5 py-[18px]">
          <div className="h-5 w-1/2 rounded bg-lav-soft" />
          <div className="mt-3 h-3 w-3/4 rounded bg-milk" />
          {[0, 1, 2].map((j) => (
            <div key={j} className="mt-4 flex gap-2.5">
              <div className="size-[30px] rounded-[10px] bg-milk" />
              <div className="mt-1.5 h-4 w-2/5 rounded bg-milk" />
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}
