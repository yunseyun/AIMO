"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { petReact } from "@/components/character/pet-reactions";
import { getProgress, postProgress, undoProgress } from "@/lib/api/tasks";
import { queryKeys } from "@/lib/query-keys";
import type { ProgressResponse, Task } from "@/types/api";

/** 작업 줄·작업 카드 아래에 잠깐 보여줄 결과 */
export type CheckNotice =
  | { taskId: number; kind: "done"; eventId: number }
  | { taskId: number; kind: "postponed"; eventId: number }
  | { taskId: number; kind: "undone" }
  | { taskId: number; kind: "error"; message: string };

type CheckVars =
  | { task: Task; action: "done" }
  | { task: Task; action: "postpone" }
  | { task: Task; action: "undo"; eventId?: number };

/**
 * 작업 실행 기록 (가이드 §4.2 레일 원형 체크 · §4.3 작업 카드, S03 정책 9·12번).
 * - 완료: POST /tasks/{id}/progress {status:"done"} → "완료로 기록했어요 · [실행 취소]"
 * - 미루기: POST /tasks/{id}/progress {status:"postponed"} → 서버가 주 배정을 비운다.
 *   사유는 사용자가 말한 것만 담으므로 버튼으로 미룰 때는 보내지 않는다.
 * - 체크 풀기 / [실행 취소]: API에 "시작 전으로 되돌리기"가 없으므로 직전 기록을
 *   POST /tasks/{id}/progress/{event_id}/undo(초안)로 취소한다. 진행 중이던 작업은 원래 진행률로 돌아간다.
 * 완료 체크는 먼저 바꾸고(낙관적 갱신) 실패하면 되돌린다. 작업·부하는 서버 값으로 다시 불러온다.
 */
export function useTaskCheck() {
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState<CheckNotice | null>(null);
  const weekKey = queryKeys.tasks.week();

  const patchWeekTask = (id: number, patch: Partial<Task>) =>
    queryClient.setQueryData<Task[]>(weekKey, (list) => list?.map((t) => (t.id === id ? { ...t, ...patch } : t)));

  const mutation = useMutation<ProgressResponse, Error, CheckVars, { previous?: Task[] }>({
    mutationFn: async (vars) => {
      if (vars.action === "done") return postProgress(vars.task.id, { status: "done" });
      if (vars.action === "postpone") return postProgress(vars.task.id, { status: "postponed" });
      // 방금 기록한 이벤트를 모르면(이전에 기록한 작업) 이력의 최신 기록을 취소한다. 서버가 최신 여부를 다시 검사한다.
      const eventId = vars.eventId ?? (await getProgress(vars.task.id)).at(-1)?.id;
      if (eventId === undefined) throw new Error("취소할 기록이 없어요.");
      return undoProgress(vars.task.id, eventId);
    },
    onMutate: async (vars) => {
      setNotice(null);
      await queryClient.cancelQueries({ queryKey: weekKey });
      const previous = queryClient.getQueryData<Task[]>(weekKey);
      if (vars.action === "done") patchWeekTask(vars.task.id, { status: "done", progress_percent: 100 });
      return { previous };
    },
    onSuccess: (res, vars) => {
      // 미루면 서버가 주 배정을 비운다(week_start=null). 그 작업은 이번 주 목록에서 빼고, 미배정 목록 쪽에서 다시 읽는다.
      if (res.task.week_start === null) {
        queryClient.setQueryData<Task[]>(weekKey, (list) => list?.filter((t) => t.id !== res.task.id));
      } else {
        patchWeekTask(res.task.id, res.task);
      }
      queryClient.setQueryData(queryKeys.tasks.detail(res.task.id), res.task);
      if (vars.action === "done") petReact("done");
      setNotice(
        vars.action === "done"
          ? { taskId: vars.task.id, kind: "done", eventId: res.event_id }
          : vars.action === "postpone"
            ? { taskId: vars.task.id, kind: "postponed", eventId: res.event_id }
            : { taskId: vars.task.id, kind: "undone" },
      );
    },
    onError: (err, vars, context) => {
      if (context?.previous) queryClient.setQueryData(weekKey, context.previous);
      setNotice({ taskId: vars.task.id, kind: "error", message: err.message });
    },
    onSettled: () => {
      // 작업 상태와 부하는 서버 기준으로 다시 맞춘다.
      void queryClient.invalidateQueries({ queryKey: queryKeys.tasks.all });
      void queryClient.invalidateQueries({ queryKey: queryKeys.load.all });
      void queryClient.invalidateQueries({ queryKey: queryKeys.rewards });
    },
  });

  /** 방금 이 화면에서 만든 기록이면 그 이벤트 ID (모르면 undefined → 이력의 최신 기록) */
  const recentEventId = (task: Task) =>
    notice && notice.taskId === task.id && (notice.kind === "done" || notice.kind === "postponed")
      ? notice.eventId
      : undefined;

  /** 원형 체크를 눌렀을 때: 완료가 아니면 완료로, 완료면 직전 기록 취소 */
  const toggle = (task: Task) => {
    if (mutation.isPending) return;
    if (task.status === "done") mutation.mutate({ task, action: "undo", eventId: recentEventId(task) });
    else mutation.mutate({ task, action: "done" });
  };

  /** [완료했어요] */
  const complete = (task: Task) => {
    if (mutation.isPending) return;
    mutation.mutate({ task, action: "done" });
  };

  /** [미루기] */
  const postpone = (task: Task) => {
    if (mutation.isPending) return;
    mutation.mutate({ task, action: "postpone" });
  };

  /** [실행 취소]. eventId를 모르면 이력의 최신 기록을 취소한다. */
  const undo = (task: Task, eventId?: number) => {
    if (mutation.isPending) return;
    mutation.mutate({ task, action: "undo", eventId: eventId ?? recentEventId(task) });
  };

  return {
    toggle,
    complete,
    postpone,
    undo,
    notice,
    /** 기록을 보내는 중인 작업 ID */
    pendingTaskId: mutation.isPending ? mutation.variables?.task.id : undefined,
    /** 보내는 중인 동작 */
    pendingAction: mutation.isPending ? mutation.variables?.action : undefined,
    isPending: mutation.isPending,
  };
}
