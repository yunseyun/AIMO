"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { btn } from "@/components/common/button-styles";
import { changeLabel } from "@/components/chat/cards/ReplanCard";
import { ErrorText, LoadFailed, Loading, Section } from "@/components/settings/Section";
import { getProposalHistory, revertProposal } from "@/lib/api/proposals";
import { cn } from "@/lib/cn";
import { formatDateTime, formatMinutes, formatMonthDay } from "@/lib/format";
import { queryKeys } from "@/lib/query-keys";
import type { ChangeLog, ProposalHistoryItem, ProposalStatus } from "@/types/api";

const PAGE = 5;

const STATUS: Record<ProposalStatus, { text: string; className: string }> = {
  pending: { text: "대기 중", className: "bg-lav-soft text-violet-deep" },
  approved: { text: "반영함", className: "bg-ok-bg text-ok-ink" },
  rejected: { text: "그대로 둠", className: "bg-pending-bg text-muted" },
  reverted: { text: "되돌림", className: "bg-pending-bg text-muted" },
};

/** 되돌린 시각은 revert 이력에만 있다 */
const revertedAt = (p: ProposalHistoryItem) => p.logs.findLast((l) => l.kind === "revert")?.created_at;
/** 이 조정안이 계획을 마지막으로 바꾼 시각 */
const touchedAt = (p: ProposalHistoryItem) => Date.parse(revertedAt(p) ?? p.decided_at ?? p.created_at);

/**
 * 변경 이력 (GET /proposals, 가이드 §4.5). 답한 조정안을 최신순으로 보여준다. 대기 중인 조정안은 채팅 카드에서 정한다.
 * [되돌리기]는 계획을 가장 마지막에 바꾼 조정안에만 둔다. 더 오래된 것은 서버가 항상 409로 막기 때문이다.
 */
export function ChangeHistorySection() {
  const history = useQuery({
    queryKey: queryKeys.proposals.history,
    queryFn: getProposalHistory,
    retry: (count, err) => !isMissingApi(err) && count < 2,
  });
  const [shown, setShown] = useState(PAGE);

  const items = history.data?.filter((p) => p.status !== "pending") ?? [];
  const latest = items
    .filter((p) => p.status === "approved" || p.status === "reverted")
    .reduce<ProposalHistoryItem | undefined>((a, b) => (a && touchedAt(a) >= touchedAt(b) ? a : b), undefined);

  return (
    <Section title="변경 이력" hint="AI가 제안한 계획 조정과 그 결과예요.">
      {history.isPending ? (
        <Loading label="변경 이력을 불러오는 중" />
      ) : history.isError ? (
        isMissingApi(history.error) ? (
          <p className="text-[13px] text-muted">변경 이력은 준비 중이에요.</p>
        ) : (
          <LoadFailed onRetry={() => void history.refetch()} />
        )
      ) : items.length === 0 ? (
        <p className="text-[13px] text-muted">아직 조정한 계획이 없어요. 채팅에서 조정안에 답하면 여기에 남아요.</p>
      ) : (
        <>
          <ul className="divide-y divide-line">
            {items.slice(0, shown).map((p) => (
              <HistoryRow key={p.id} item={p} revertable={p === latest && p.status === "approved"} />
            ))}
          </ul>
          {items.length > shown ? (
            <button type="button" onClick={() => setShown((n) => n + PAGE)} className={cn(btn.ghost, "mt-3 w-full")}>
              이전 이력 {Math.min(PAGE, items.length - shown)}개 더 보기
            </button>
          ) : null}
        </>
      )}
    </Section>
  );
}

/** 이 API가 아직 없는 서버: GET은 없고 POST /proposals만 있어 405, 또는 404 */
function isMissingApi(err: unknown) {
  const status = (err as { status?: number } | null)?.status;
  return status === 404 || status === 405;
}

function HistoryRow({ item: p, revertable }: { item: ProposalHistoryItem; revertable: boolean }) {
  const queryClient = useQueryClient();
  const [asking, setAsking] = useState(false);
  const revert = useMutation({
    mutationFn: () => revertProposal(p.id),
    // 성공이든 409든 채팅 카드·레일·부하까지 서버의 최신 상태로 맞춘다. 목록이 새로 올 때까지 버튼은 잠가 둔다
    onSettled: async () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.tasks.all });
      void queryClient.invalidateQueries({ queryKey: queryKeys.load.all });
      await queryClient.invalidateQueries({ queryKey: queryKeys.proposals.all });
      setAsking(false);
    },
  });
  const blocked = (revert.error as { status?: number } | null)?.status === 409;

  const titles = new Map(p.tasks.map((t) => [t.id, t.title]));
  const titleOf = (id: number | null) => (id === null ? "계획" : (titles.get(id) ?? `작업 ${id}`));
  const reverted = revertedAt(p);
  const status = STATUS[p.status];

  // 반영한 조정안은 실제로 바뀐 값(logs), 그대로 둔 조정안은 제안했던 내용(changes)을 작업별로 묶어 보여준다
  const lines =
    p.status === "rejected"
      ? p.changes.map((c) => ({ taskId: c.task_id as number | null, text: changeLabel(c, undefined, p.status) }))
      : p.logs.filter((l) => l.kind === "apply").map((l) => ({ taskId: l.task_id, text: logLabel(l) }));
  const groups = [...new Set(lines.map((l) => l.taskId))].map(
    (taskId) => [taskId, lines.filter((l) => l.taskId === taskId)] as const,
  );

  return (
    <li className="py-3 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className={cn("rounded-full px-2.5 py-0.5 text-[12px] font-bold", status.className)}>{status.text}</span>
        <time dateTime={p.decided_at ?? p.created_at} className="tabular text-[12.5px] text-muted">
          {formatDateTime(p.decided_at ?? p.created_at)}
        </time>
      </div>
      <p className="mt-1.5 [overflow-wrap:anywhere]">{p.reason}</p>
      <ul className="mt-1.5 flex flex-col gap-1.5 text-[13px]">
        {groups.map(([taskId, group]) => (
          <li key={taskId ?? "plan"} className="rounded-sm bg-milk px-3 py-2">
            <p className="font-medium [overflow-wrap:anywhere]">{titleOf(taskId)}</p>
            {group.map((l) => (
              <p key={l.text} className="text-muted">
                {p.status === "rejected" ? `제안: ${l.text}` : l.text}
              </p>
            ))}
          </li>
        ))}
      </ul>
      {reverted ? (
        <p className="mt-1.5 text-[12.5px] text-muted">{formatDateTime(reverted)}에 되돌려서 원래 계획으로 돌아갔어요</p>
      ) : null}

      {revertable && !blocked ? (
        asking ? (
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <span className="text-[13px]">바꾸기 전 계획으로 돌아갈까요?</span>
            <button type="button" onClick={() => revert.mutate()} disabled={revert.isPending} className={btn.outline}>
              {revert.isPending ? "되돌리는 중…" : "되돌리기"}
            </button>
            <button type="button" onClick={() => setAsking(false)} disabled={revert.isPending} className={btn.ghost}>
              취소
            </button>
          </div>
        ) : (
          <button
            type="button"
            onClick={() => setAsking(true)}
            className="mt-1.5 text-[12.5px] font-medium text-violet-deep underline"
          >
            되돌리기
          </button>
        )
      ) : null}
      {revert.isError ? <ErrorText>{revert.error.message}</ErrorText> : null}
    </li>
  );
}

const TASK_STATUS: Record<string, string> = { todo: "할 일", partial: "진행 중", done: "완료", postponed: "미룸", skipped: "건너뜀" };

/** "예상 시간: 2시간 → 1시간 30분" */
function logLabel({ field, before, after }: ChangeLog): string {
  const line = (name: string, show: (v: unknown) => string) => `${name}: ${show(before)} → ${show(after)}`;
  switch (field) {
    case "est_minutes":
      return line("예상 시간", (v) => (typeof v === "number" ? formatMinutes(v) : "없음"));
    case "week_start":
      return line("하는 주", (v) => (typeof v === "string" ? `${formatMonthDay(v)} 주` : "정하지 않음"));
    case "status":
      return line("상태", (v) => TASK_STATUS[String(v)] ?? String(v));
    default:
      return line(field, (v) => (v === null ? "없음" : String(v)));
  }
}
