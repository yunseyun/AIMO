"use client";

import Link from "next/link";
import { ChevronRight, PanelRight } from "lucide-react";
import { EmptyState } from "@/components/common/EmptyState";
import { SeedDataButton } from "@/components/common/SeedDataButton";
import { LoadBox } from "@/components/rail/LoadBox";
import { TaskRow } from "@/components/rail/TaskRow";
import { useChat } from "@/hooks/useChat";
import { useTaskCheck } from "@/hooks/useTaskCheck";
import { useWeekPlan } from "@/hooks/useWeekPlan";
import { useUiStore } from "@/stores/ui-store";
import type { Task } from "@/types/api";

/**
 * 이번 주 계획 레일 (가이드 §4.2).
 * 부하 박스(GET /load) → 목표별 작업(GET /tasks) → 미루거나 건너뛴 작업 → 하단 요약.
 */
export function WeeklyRail() {
  const setRailOpen = useUiStore((s) => s.setRailOpen);
  const plan = useWeekPlan();
  const check = useTaskCheck();
  const chat = useChat();

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-lg border border-line bg-card">
      <div className="flex items-center border-b border-line px-4 py-3">
        <h2 className="text-[15.5px] font-bold">이번 주 계획</h2>
        <button
          type="button"
          onClick={() => setRailOpen(false)}
          aria-label="이번 주 계획 접기"
          className="ml-auto grid size-8 place-items-center rounded-full text-muted hover:bg-milk hover:text-ink"
        >
          <PanelRight size={18} strokeWidth={1.8} aria-hidden="true" />
        </button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-4 pb-3 pt-3" aria-busy={plan.isLoading}>
        {plan.isLoading ? (
          <RailSkeleton />
        ) : plan.isError ? (
          <div className="flex flex-col items-center gap-2 py-10 text-center" role="alert">
            <p className="text-[14px] text-muted">이번 주 계획을 불러오지 못했어요.</p>
            <button
              type="button"
              onClick={plan.refetch}
              className="rounded-full border border-lav bg-card px-4 py-1.5 text-[13.5px] text-violet-deep hover:bg-lav-soft/45"
            >
              다시 불러오기
            </button>
          </div>
        ) : (
          <>
            {plan.load ? (
              <LoadBox
                load={plan.load}
                onAdjust={() => chat.send("이번 주 계획 조정해 줘")}
                adjustDisabled={chat.isWaiting || chat.isLoading}
              />
            ) : null}

            {plan.groups.length === 0 ? (
              <EmptyState
                title="이번 주 작업이 아직 없어요"
                hint="목표를 정하면 이번 주에 할 일이 여기에 모여요."
                action={<SeedDataButton />}
              />
            ) : (
              plan.groups.map(({ goal, tasks }) => (
                <section key={goal.id} aria-label={goal.title}>
                  <h3 className="mb-0.5 mt-3 text-[12.5px] font-normal text-muted">{goal.title}</h3>
                  <ul>
                    {tasks.map((t) => (
                      <TaskRow
                        key={t.id}
                        task={t}
                        onToggle={check.toggle}
                        onUndo={check.undo}
                        pending={check.pendingTaskId === t.id}
                        locked={check.isPending && check.pendingTaskId !== t.id}
                        notice={check.notice?.taskId === t.id ? check.notice : null}
                      />
                    ))}
                  </ul>
                </section>
              ))
            )}

            {plan.offTasks.length > 0 ? <OffBox tasks={plan.offTasks} /> : null}
          </>
        )}
      </div>

      <div className="flex flex-col gap-2.5 border-t border-line px-4 pb-4 pt-3">
        {!plan.isLoading && !plan.isError && plan.totalCount > 0 ? (
          <p className="flex items-baseline justify-between text-[13px] text-muted">
            완료한 작업
            <b className="tabular text-[15px] text-ink">
              {plan.doneCount} / {plan.totalCount}
            </b>
          </p>
        ) : null}
        {/* TODO: 이번 주 도토리 n/m — 주간 목표 도토리를 주는 API가 정해지면 추가 (GET /rewards 초안) */}
        <Link
          href="/roadmap"
          className="inline-flex items-center justify-center gap-0.5 rounded-full border border-lav bg-card px-4 py-2 text-[14px] font-medium text-violet-deep hover:bg-lav-soft/45"
        >
          로드맵 펼치기
          <ChevronRight size={16} strokeWidth={1.8} aria-hidden="true" />
        </Link>
      </div>
    </div>
  );
}

/** 미루거나 건너뛴 작업 (가이드 §4.2-3). 체크 대상이 아니므로 목록에서 따로 모은다. */
function OffBox({ tasks }: { tasks: Task[] }) {
  return (
    <section aria-label="미루거나 건너뛴 작업" className="mt-3 rounded-sm bg-cream px-3 py-2.5 text-[12.5px] text-muted">
      <h3 className="font-normal">미루거나 건너뛴 작업 {tasks.length}개</h3>
      <ul className="mt-1.5 list-disc pl-4">
        {tasks.map((t) => (
          <li key={t.id}>
            {t.title} · {t.status === "postponed" ? "미룸" : "건너뜀"}
          </li>
        ))}
      </ul>
    </section>
  );
}

function RailSkeleton() {
  return (
    <div className="animate-pulse" aria-label="이번 주 계획을 불러오는 중" role="status">
      <div className="h-[76px] rounded-md bg-milk" />
      {[0, 1, 2].map((i) => (
        <div key={i} className="flex gap-3 border-b border-line py-3 last:border-b-0">
          <div className="size-6 flex-none rounded-full bg-lav-soft" />
          <div className="flex flex-1 flex-col gap-1.5">
            <div className="h-4 w-3/4 rounded bg-lav-soft" />
            <div className="h-3 w-1/3 rounded bg-milk" />
          </div>
        </div>
      ))}
    </div>
  );
}
