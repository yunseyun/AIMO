"use client";

import type { ReactNode } from "react";
import { useQueries, useQuery } from "@tanstack/react-query";
import { getMemories } from "@/lib/api/memories";
import { getGoals, getRoadmap } from "@/lib/api/tasks";
import { cn } from "@/lib/cn";
import { formatMinutes } from "@/lib/format";
import { queryKeys } from "@/lib/query-keys";
import type { ReviewMetrics } from "@/types/api";

/* 주간 회고와 학기 리포트가 함께 쓰는 조각 */

/** 작업 상태별 개수와 완료한 작업의 예상 시간. 서버가 센 값 그대로 */
export function MetricTiles({ metrics: m }: { metrics: ReviewMetrics }) {
  return (
    <>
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
    </>
  );
}

/** 번호가 붙은 회고 항목 */
export function Item({ n, title, children }: { n: number; title: string; children: ReactNode }) {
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

export const Faint = ({ children }: { children: ReactNode }) => <p className="text-[13px] text-muted">{children}</p>;

/** 목표별 단계 진행. 지난 회고를 보고 있어도 지금 상태라는 것을 밝힌다. semesterId를 주면 그 학기 목표만 */
export function GoalStages({ semesterId }: { semesterId?: number }) {
  const goals = useQuery({ queryKey: queryKeys.goals, queryFn: getGoals });
  const shown = (goals.data ?? []).filter((g) => semesterId === undefined || g.semester_id === semesterId);
  const roadmaps = useQueries({
    queries: shown.map((g) => ({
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
export function Patterns() {
  const memories = useQuery({ queryKey: queryKeys.memories, queryFn: getMemories });
  if (memories.isPending) return <Faint>불러오는 중…</Faint>;
  if (memories.isError) return <Faint>패턴을 불러오지 못했어요.</Faint>;
  const patterns = memories.data.filter((x) => x.kind === "inferred" && x.status === "active");
  const stated = memories.data.filter((x) => x.kind === "stated" && x.status === "active");
  return (
    <div className="flex flex-col gap-2">
      {stated.length > 0 && <>
        <p className="text-[12.5px] font-medium text-muted">내가 알려 준 선호 (현재 활성 기억)</p>
        <ul className="flex flex-col gap-1">
          {stated.map((x) => <li key={x.id} className="[overflow-wrap:anywhere]">{x.content}</li>)}
        </ul>
      </>}
      <p className="text-[12.5px] font-medium text-muted">기록에서 추론한 패턴</p>
      {patterns.length === 0 ? <Faint>아직 판단할 기록이 충분하지 않아요.</Faint> : <ul className="flex flex-col gap-2">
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
      </ul>}
    </div>
  );
}
