"use client";

import { useQuery } from "@tanstack/react-query";
import { getGoals, getTask } from "@/lib/api/tasks";
import { queryKeys } from "@/lib/query-keys";

/**
 * 작업 카드 데이터: GET /tasks/{id} + 연결 목표 이름(GET /goals, 레일과 같은 캐시).
 * 카드는 ref의 ID로 서버 값을 다시 읽는다. 채팅 문구의 숫자로 그리지 않는다 (가이드 §4.3).
 */
export function useTask(taskId: number) {
  const task = useQuery({
    queryKey: queryKeys.tasks.detail(taskId),
    queryFn: () => getTask(taskId),
    retry: (count, err) => (err as { status?: number }).status !== 404 && count < 2,
  });
  const goals = useQuery({ queryKey: queryKeys.goals, queryFn: getGoals });
  const goal = task.data ? goals.data?.find((g) => g.id === task.data.goal_id) : undefined;

  return { task, goal };
}
