"use client";

import { useState } from "react";
import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { petReact } from "@/components/character/pet-reactions";
import { ApiError } from "@/lib/api/client";
import { approveProposal, getProposal, rejectProposal, revertProposal } from "@/lib/api/proposals";
import { getTask } from "@/lib/api/tasks";
import { queryKeys } from "@/lib/query-keys";
import type { ProposalDecision } from "@/types/api";

export type ProposalAction = "approve" | "reject" | "revert";

/** 처리 실패 안내. conflict = 409(계획이 바뀜·이미 처리됨) → 최신 상태를 다시 읽는다 */
export interface ProposalNotice {
  action: ProposalAction;
  kind: "conflict" | "error";
  message: string;
}

/**
 * 조정안 카드 데이터 (가이드 §4.4, api-spec "조정안 승인·거절").
 * - GET /proposals/{id} + 변경 대상 작업 이름(GET /tasks/{id})
 * - 승인·거절 후에는 같은 ID를 다시 조회하고, 작업·부하도 서버 값으로 다시 맞춘다.
 * - 409는 "이미 처리됐거나 계획이 바뀐" 경우라 서버 문구를 보여주고 최신 상태로 다시 그린다.
 * - [되돌리기]: POST /proposals/{id}/revert (초안). 승인 이후 계획이 바뀌었으면 409 → 버튼을 막는다.
 */
export function useProposal(proposalId: number) {
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState<ProposalNotice | null>(null);

  const proposal = useQuery({
    queryKey: queryKeys.proposals.detail(proposalId),
    queryFn: () => getProposal(proposalId),
    retry: (count, err) => (err as { status?: number }).status !== 404 && count < 2,
  });

  const taskIds = [...new Set(proposal.data?.changes.map((c) => c.task_id) ?? [])];
  const tasks = useQueries({
    queries: taskIds.map((id) => ({ queryKey: queryKeys.tasks.detail(id), queryFn: () => getTask(id) })),
  });
  const taskById = new Map(tasks.flatMap((q) => (q.data ? [[q.data.id, q.data] as const] : [])));

  const refreshPlan = () => {
    void queryClient.invalidateQueries({ queryKey: queryKeys.proposals.detail(proposalId) });
    void queryClient.invalidateQueries({ queryKey: queryKeys.proposals.history });
    void queryClient.invalidateQueries({ queryKey: queryKeys.tasks.all });
    void queryClient.invalidateQueries({ queryKey: queryKeys.load.all });
  };

  const mutation = useMutation<ProposalDecision, Error, ProposalAction>({
    mutationFn: (action) =>
      action === "approve"
        ? approveProposal(proposalId)
        : action === "reject"
          ? rejectProposal(proposalId)
          : revertProposal(proposalId),
    onMutate: () => setNotice(null),
    onSuccess: (_, action) => {
      if (action === "approve") petReact("approved");
    },
    onError: (err, action) =>
      setNotice({
        action,
        kind: err instanceof ApiError && err.status === 409 ? "conflict" : "error",
        message: err.message,
      }),
    // 성공이든 409든 서버의 최신 상태로 다시 그린다.
    onSettled: refreshPlan,
  });

  const decide = (action: ProposalAction) => {
    if (!mutation.isPending) mutation.mutate(action);
  };

  return {
    proposal,
    taskById,
    decide,
    pendingAction: mutation.isPending ? mutation.variables : undefined,
    notice,
  };
}
