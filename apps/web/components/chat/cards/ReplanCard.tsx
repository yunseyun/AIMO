"use client";

import type { HTMLAttributes, ReactNode } from "react";
import { Calculator } from "lucide-react";
import { btn } from "@/components/common/button-styles";
import { useProposal } from "@/hooks/useProposal";
import { cn } from "@/lib/cn";
import { formatMinutes, formatMonthDay } from "@/lib/format";
import type { LoadFigures, Proposal, ProposalChange, ProposalStatus, Task } from "@/types/api";

interface ReplanCardProps {
  proposalId: number;
  /** 채팅으로 이어서 말하기 (계획이 바뀌어 새 조정안이 필요할 때) */
  onAsk: (text: string) => void;
  chatBusy: boolean;
}

/**
 * 조정안 카드 (`replan_card`, 가이드 §4.4). 데이터는 GET /proposals/{id}로 읽는다.
 * - 표의 두 줄은 impact.current / impact.after_proposal과 1:1. 숫자는 서버 값 그대로 쓰고 다시 계산하지 않는다.
 *   (가이드 그림의 "가용 시간 변경 후" 줄은 API에 없다. 가용 시간은 조정안 전에 이미 기록되어 current에 들어 있다.)
 * - API는 조정안 하나에 변경 목록 하나라서 A/B 선택(라디오)은 없다.
 * - 승인 전에는 "바꿨어요"라고 쓰지 않는다. 처리된 카드는 버튼을 숨기고 상태 문구만 남긴다.
 * - 409는 서버 문구를 보여주고 최신 상태로 다시 그린다. 계획이 바뀐 경우 [새 조정안 요청하기]를 둔다.
 * - 승인한 조정안은 [되돌리기](초안 API). 승인 이후 계획이 바뀌어 409면 버튼을 막는다 (api-spec 재계획 되돌리기).
 */
export function ReplanCard({ proposalId, onAsk, chatBusy }: ReplanCardProps) {
  const { proposal, taskById, decide, pendingAction, notice } = useProposal(proposalId);

  if (proposal.isPending) {
    return (
      <Frame aria-busy="true" aria-label="조정안을 불러오는 중">
        <div className="animate-pulse">
          <div className="h-3 w-2/5 rounded bg-milk" />
          <div className="mt-3 h-14 rounded bg-lav-soft/60" />
          <div className="mt-3 h-3 w-3/5 rounded bg-milk" />
        </div>
      </Frame>
    );
  }
  if (proposal.isError) {
    const notFound = (proposal.error as { status?: number }).status === 404;
    return (
      <Frame role="alert">
        <p className="text-[13.5px] text-muted">
          {notFound ? "이 조정안을 찾을 수 없어요." : "조정안을 불러오지 못했어요."}
        </p>
        {notFound ? null : (
          <button type="button" onClick={() => void proposal.refetch()} className={cn(btn.outline, "mt-2")}>
            다시 불러오기
          </button>
        )}
      </Frame>
    );
  }

  const p = proposal.data;
  const busy = pendingAction !== undefined;
  const conflict = notice?.kind === "conflict" ? notice.action : undefined;
  // 승인하려 했는데 그사이 계획이 바뀜 / 되돌리려 했는데 승인 이후 계획이 바뀜
  const staleVersion = conflict === "approve" && p.status === "pending";
  const revertBlocked = conflict === "revert" && p.status === "approved";

  return (
    <Frame aria-label="조정안">
      <div className="flex items-center gap-1.5 text-[12.5px] text-muted">
        <Calculator size={15} strokeWidth={1.8} aria-hidden="true" className="text-violet" />
        시스템 계산 ·<StatusLabel status={p.status} stale={staleVersion} />
      </div>
      {p.reason ? <p className="mt-1 text-[13px] text-muted [overflow-wrap:anywhere]">{p.reason}</p> : null}

      <p className="mt-2 text-[12px] text-muted">{p.week_start} 시작 주간 · 실제 가용 시간 {p.impact.current.available_minutes === null ? "미확정" : formatMinutes(p.impact.current.available_minutes)}</p>
      <ImpactTable current={p.impact.current} after={p.impact.after_proposal} status={p.status} />

      <h3 className="mt-3 text-[13px] font-bold">바꿀 작업</h3>
      <ul className="mt-1 flex flex-col gap-1 text-[13.5px]">
        {p.changes.map((c, i) => (
          <li key={`${c.task_id}-${i}`} className="flex gap-2">
            <span aria-hidden="true" className="mt-[9px] size-1 flex-none rounded-full bg-violet" />
            <span className="min-w-0 [overflow-wrap:anywhere]">
              {taskById.get(c.task_id)?.title ?? `작업 ${c.task_id}`}
              <span className="text-muted"> · {changeLabel(c, taskById.get(c.task_id), p.status)}</span>
            </span>
          </li>
        ))}
      </ul>
      <AfterNote after={p.impact.after_proposal} />

      {p.status === "pending" && !staleVersion ? (
        <div className="mt-3 flex flex-wrap gap-2">
          <button type="button" onClick={() => decide("approve")} disabled={busy || chatBusy} className={btn.primary}>
            {pendingAction === "approve" ? "반영하는 중…" : "이대로 바꿔줘"}
          </button>
          <button type="button" onClick={() => decide("reject")} disabled={busy || chatBusy} className={btn.ghost}>
            {pendingAction === "reject" ? "처리하는 중…" : "그대로 둘게"}
          </button>
        </div>
      ) : null}

      <Result
        proposal={p}
        onRevert={() => decide("revert")}
        reverting={pendingAction === "revert" || chatBusy}
        revertBlocked={revertBlocked}
      />
      {notice ? (
        <div role="alert" className="mt-2.5 text-[12.5px] text-pink-ink">
          <p>{notice.message}</p>
          {staleVersion ? (
            <button
              type="button"
              onClick={() => onAsk("바뀐 계획으로 다시 조정해 줘")}
              disabled={chatBusy}
              className={cn(btn.outline, "mt-2")}
            >
              새 조정안 요청하기
            </button>
          ) : null}
        </div>
      ) : null}
    </Frame>
  );
}

function Frame({ children, ...rest }: { children: ReactNode } & HTMLAttributes<HTMLElement>) {
  return (
    <article {...rest} className="@container self-stretch rounded-md border border-line bg-card px-4 py-3.5">
      {children}
    </article>
  );
}

const STATUS_TEXT: Record<ProposalStatus, string> = {
  pending: "조정안 대기 중",
  approved: "승인됨",
  rejected: "그대로 둠",
  reverted: "되돌림",
};

/** stale: 승인하려 했지만 그사이 계획이 바뀌어 409가 난 대기 중 조정안 */
function StatusLabel({ status, stale }: { status: ProposalStatus; stale: boolean }) {
  if (stale) return <span className="font-medium text-pink-ink">계획이 바뀜</span>;
  return (
    <span className={cn("font-medium", status === "pending" ? "text-violet-deep" : status === "approved" ? "text-ok-ink" : "text-muted")}>
      {STATUS_TEXT[status]}
    </span>
  );
}

/** 지금 / 승인 후 비교 표. 좁은 패널에서는 11.5px, 숫자 칸 줄바꿈 금지, 시간은 공백 없이 (가이드 §4.4) */
function ImpactTable({ current, after, status }: { current: LoadFigures; after: LoadFigures; status: ProposalStatus }) {
  const fmt = (m: number | null) => (m === null ? "검증 불가" : formatMinutes(m, { compact: true }));
  const rows = [
    { label: "지금", figures: current, strong: false },
    { label: status === "approved" ? "반영 후" : "승인 후", figures: after, strong: true },
  ];
  return (
    <table className="tabular mt-2.5 w-full border-collapse text-[12.5px] @max-[22rem]:text-[11.5px]">
      <caption className="sr-only">조정 전후 이번 주 시간</caption>
      <thead>
        <tr className="text-muted">
          <th scope="col" className="py-1 pr-2 text-left font-normal">
            <span className="sr-only">시점</span>
          </th>
          <th scope="col" className="px-1 py-1 text-right font-normal whitespace-nowrap">여유 제외 시간</th>
          <th scope="col" className="px-1 py-1 text-right font-normal whitespace-nowrap">남은 작업</th>
          <th scope="col" className="py-1 pl-1 text-right font-normal whitespace-nowrap">초과</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(({ label, figures, strong }) => {
          const over = figures.overload_minutes;
          return (
            <tr key={label} className={cn("border-t border-line", strong && "font-bold")}>
              <th scope="row" className="py-1.5 pr-2 text-left font-[inherit] whitespace-nowrap">
                {label}
              </th>
              <td className="px-1 py-1.5 text-right whitespace-nowrap">{fmt(figures.usable_minutes)}</td>
              <td className="px-1 py-1.5 text-right whitespace-nowrap">{fmt(figures.remaining_minutes)}</td>
              <td className={cn("py-1.5 pl-1 text-right whitespace-nowrap", over ? "text-pink-ink" : "text-ok-ink")}>
                {over === null ? "–" : over > 0 ? formatMinutes(over, { compact: true }) : "없음"}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

/** 승인 후 부하 상태 한 줄 (서버의 load_status 그대로) */
function AfterNote({ after }: { after: LoadFigures }) {
  if (after.load_status === null) return null;
  const note = {
    within: { tone: "text-ok-ink", text: "쓸 수 있는 시간 안에 들어가요" },
    using_buffer: { tone: "text-acorn-deep", text: "남겨 둔 여유 시간까지 쓰면 들어가요" },
    needs_adjustment: {
      tone: "text-pink-ink",
      text: `바꿔도 쓸 수 있는 시간을 ${formatMinutes(after.overload_minutes ?? 0)} 넘어요`,
    },
  }[after.load_status];
  return <p className={cn("mt-2 text-[12.5px]", note.tone)}>{note.text}</p>;
}

/** 조정 내용 한 줄. 설정의 변경 이력에서도 쓴다 */
export function changeLabel(change: ProposalChange, task: Task | undefined, status: ProposalStatus): string {
  switch (change.action) {
    case "postpone":
      return "미배정으로 보류";
    case "set_minutes":
      // 승인 전에는 지금 예상 시간과 비교해 보여준다. 반영 후에는 작업 값이 이미 바뀌어 있어 새 값만 쓴다.
      return status === "pending" && task
        ? `예상 ${formatMinutes(task.est_minutes)} → ${formatMinutes(change.new_est_minutes)}`
        : `예상 ${formatMinutes(change.new_est_minutes)}으로`;
    case "assign_week":
      return `${formatMonthDay(change.week_start)} 주로 배정`;
  }
}

function Result({
  proposal,
  onRevert,
  reverting,
  revertBlocked,
}: {
  proposal: Proposal;
  onRevert: () => void;
  reverting: boolean;
  /** 승인 이후 계획이 바뀌어 되돌릴 수 없음(409) */
  revertBlocked: boolean;
}) {
  if (proposal.status === "pending") return null;
  if (proposal.status === "approved") {
    return (
      <p role="status" className="mt-3 flex flex-wrap items-center gap-x-1.5 text-[12.5px] text-ok-ink">
        승인해서 반영했어요 · 변경 이력에 저장됨 ·
        <button
          type="button"
          onClick={onRevert}
          disabled={reverting || revertBlocked}
          title={revertBlocked ? "승인 이후 계획이 바뀌어 되돌릴 수 없어요" : undefined}
          className="font-bold text-violet-deep underline disabled:cursor-not-allowed disabled:text-faint disabled:no-underline"
        >
          {reverting ? "되돌리는 중…" : "되돌리기"}
        </button>
      </p>
    );
  }
  return (
    <p role="status" className="mt-3 text-[12.5px] text-muted">
      {proposal.status === "rejected" ? "그대로 두기로 했어요" : "되돌려서 원래 계획으로 돌아갔어요"}
    </p>
  );
}
