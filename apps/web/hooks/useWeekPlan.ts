"use client";

import { useQuery } from "@tanstack/react-query";
import { getGoals, getLoad, getTasks } from "@/lib/api/tasks";
import { queryKeys } from "@/lib/query-keys";
import type { Goal, Task } from "@/types/api";

export interface GoalGroup {
  goal: Pick<Goal, "id" | "title">;
  tasks: Task[];
}

const isOff = (t: Task) => t.status === "postponed" || t.status === "skipped";

/**
 * 이번 주 계획 레일에 필요한 서버 데이터 (가이드 §4.2).
 * - 작업: GET /tasks (이번 주) + GET /tasks?unassigned=true (미룬 작업)
 * - 부하: GET /load — 계산은 서버가 한다. 프론트는 표시만.
 * - 목표 이름: GET /goals (작업을 목표별로 묶을 때)
 */
/** 이번 주 작업 목록 (GET /tasks). 레일·빠른 칩이 같은 캐시를 함께 쓴다. */
export function useWeekTasks() {
  return useQuery({ queryKey: queryKeys.tasks.week(), queryFn: () => getTasks() });
}

export function useWeekPlan() {
  const weekTasks = useWeekTasks();
  const unassigned = useQuery({
    queryKey: queryKeys.tasks.unassigned,
    queryFn: () => getTasks({ unassigned: true }),
  });
  const load = useQuery({ queryKey: queryKeys.load.week(), queryFn: () => getLoad() });
  const goals = useQuery({ queryKey: queryKeys.goals, queryFn: getGoals });

  const tasks = weekTasks.data ?? [];
  const active = tasks.filter((t) => !isOff(t));

  // 목표 목록 순서대로 묶는다. 목표 정보가 아직 없으면 ID로 표시한다.
  const groups: GoalGroup[] = [];
  for (const t of active) {
    let group = groups.find((g) => g.goal.id === t.goal_id);
    if (!group) {
      const goal = goals.data?.find((g) => g.id === t.goal_id);
      group = { goal: { id: t.goal_id, title: goal?.title ?? `목표 ${t.goal_id}` }, tasks: [] };
      groups.push(group);
    }
    group.tasks.push(t);
  }
  if (goals.data) {
    const order = new Map(goals.data.map((g, i) => [g.id, i]));
    groups.sort((a, b) => (order.get(a.goal.id) ?? Infinity) - (order.get(b.goal.id) ?? Infinity));
  }

  // 이번 주에 건너뛴 작업 + 주 배정이 풀린 미룬 작업
  // 방금 미룬 작업은 두 목록이 다시 불러와지기 전까지 양쪽에 잠깐 같이 있을 수 있어 ID로 한 번만 모은다.
  const offTasks = [...tasks.filter(isOff), ...(unassigned.data ?? []).filter((t) => t.status === "postponed")].filter(
    (t, i, list) => list.findIndex((o) => o.id === t.id) === i,
  );

  return {
    groups,
    offTasks,
    doneCount: active.filter((t) => t.status === "done").length,
    totalCount: active.length,
    load: load.data,
    isLoading: weekTasks.isPending || load.isPending,
    isError: weekTasks.isError || load.isError,
    refetch: () => {
      void weekTasks.refetch();
      void unassigned.refetch();
      void load.refetch();
      void goals.refetch();
    },
  };
}
