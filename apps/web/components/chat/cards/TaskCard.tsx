"use client";

import { useState, type FormEvent, type HTMLAttributes, type ReactNode } from "react";
import { Check } from "lucide-react";
import { RewardCard } from "@/components/chat/cards/RewardCard";
import { btn } from "@/components/common/button-styles";
import { useTask } from "@/hooks/useTask";
import { useTaskCheck, type CheckNotice } from "@/hooks/useTaskCheck";
import { cn } from "@/lib/cn";
import { formatMinutes } from "@/lib/format";
import type { Task } from "@/types/api";

interface TaskCardProps {
  taskId: number;
  /** 이 채팅 응답이 실제 생성한 기록 ID. 과거 카드가 최신 기록을 취소하지 않도록 한다. */
  progressEventId?: number;
  /** 채팅으로 이어서 말하기 (예: 시간 변경은 AI가 조정안으로 만든다) */
  onAsk: (text: string) => void;
  /** AI 답을 기다리는 중이라 채팅으로 보낼 수 없음 */
  chatBusy: boolean;
  /** 완료 상태일 때 아래에 보상 카드를 붙인다 */
  showReward: boolean;
}

/**
 * 작업 카드 (`task_card`, 가이드 §4.3). 데이터는 GET /tasks/{id}로 다시 읽는다.
 * - [완료했어요]·[미루기]: POST /tasks/{id}/progress. 처리 후 [실행 취소] 제공.
 * - [시간 변경]: 예상 시간은 PATCH /tasks/{id}로 바꿀 수 없고 조정안(set_minutes) 승인으로만 바뀌므로
 *   바꿀 시간을 받아 채팅으로 요청한다 (예: "○○ 예상 시간 90분으로 바꿔 줘" → replan_card).
 * - [더 작게 나누기]: API에 없는 기능(open-decisions #7)이라 "합의 전"으로 막아 둔다.
 */
export function TaskCard({ taskId, progressEventId, onAsk, chatBusy, showReward }: TaskCardProps) {
  const { task, goal } = useTask(taskId);
  const check = useTaskCheck();
  const [changingTime, setChangingTime] = useState(false);

  if (task.isPending) {
    return (
      <CardFrame aria-busy="true" aria-label="작업 카드를 불러오는 중">
        <div className="animate-pulse">
          <div className="h-3 w-1/3 rounded bg-milk" />
          <div className="mt-2 h-4 w-2/3 rounded bg-lav-soft" />
          <div className="mt-3 h-3 w-1/2 rounded bg-milk" />
        </div>
      </CardFrame>
    );
  }

  if (task.isError) {
    const notFound = (task.error as { status?: number }).status === 404;
    return (
      <CardFrame role="alert">
        <p className="text-[13.5px] text-muted">
          {notFound ? "이 작업을 찾을 수 없어요. 삭제됐을 수 있어요." : "작업을 불러오지 못했어요."}
        </p>
        {notFound ? null : (
          <button type="button" onClick={() => void task.refetch()} className={cn(btn.outline, "mt-2")}>
            다시 불러오기
          </button>
        )}
      </CardFrame>
    );
  }

  const t = task.data;
  const open = t.status === "todo" || t.status === "partial";
  const busy = check.isPending;
  const notice = check.notice?.taskId === t.id ? check.notice : null;
  const eventId = notice?.kind === "done" || notice?.kind === "postponed" ? notice.eventId : progressEventId;

  return (
    <>
      <CardFrame aria-label={`작업 카드: ${t.title}`}>
        <div className="flex items-start gap-2">
          <p className="min-w-0 flex-1 truncate text-[12.5px] text-muted">{goal?.title ?? "\u00a0"}</p>
          <StatusChip task={t} />
        </div>
        <h3
          className={cn(
            "mt-0.5 text-[15.5px] font-bold leading-[1.4] [overflow-wrap:anywhere]",
            t.status === "done" && "text-faint line-through decoration-lav",
          )}
        >
          {t.title}
        </h3>

        <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-[13px]">
          <dt className="text-muted">예상</dt>
          <dd className="tabular">{formatMinutes(t.est_minutes)}</dd>
          <dt className="text-muted">완료 기준</dt>
          <dd className={cn("[overflow-wrap:anywhere]", !t.done_criteria && "text-faint")}>
            {t.done_criteria || "아직 정하지 않았어요"}
          </dd>
        </dl>

        {open ? (
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" onClick={() => check.complete(t)} disabled={busy} className={btn.primary}>
              {check.pendingAction === "done" ? "기록하는 중…" : "완료했어요"}
            </button>
            <button
              type="button"
              onClick={() => setChangingTime((v) => !v)}
              aria-expanded={changingTime}
              disabled={busy || chatBusy}
              className={btn.outline}
            >
              시간 변경
            </button>
            <button type="button" onClick={() => check.postpone(t)} disabled={busy} className={btn.ghost}>
              {check.pendingAction === "postpone" ? "미루는 중…" : "미루기"}
            </button>
            <button
              type="button"
              disabled
              title="작업 나누기는 팀 합의 전이라 아직 쓸 수 없어요"
              className={cn(btn.ghost, "gap-1.5")}
            >
              더 작게 나누기
              <span className="rounded-full bg-pending-bg px-1.5 py-px text-[11px] text-muted">합의 전</span>
            </button>
          </div>
        ) : null}

        {open && changingTime ? (
          <TimeForm
            current={t.est_minutes}
            disabled={busy || chatBusy}
            onSubmit={(minutes) => {
              setChangingTime(false);
              onAsk(`${t.title} 예상 시간 ${minutes}분으로 바꿔 줘`);
            }}
          />
        ) : null}

        <CardNotice task={t} notice={notice} busy={busy} chatEventId={progressEventId} onUndo={() => check.undo(t, eventId)} />
      </CardFrame>
      {showReward && t.status === "done" ? (
        <RewardCard task={t} eventId={notice?.kind === "done" ? notice.eventId : progressEventId} />
      ) : null}
    </>
  );
}

/** 새 예상 시간(분) 입력. 바로 바꾸지 않고 조정안을 요청한다 */
function TimeForm({
  current,
  disabled,
  onSubmit,
}: {
  current: number;
  disabled: boolean;
  onSubmit: (minutes: number) => void;
}) {
  const [value, setValue] = useState(String(current));
  const minutes = Number(value);
  const valid = Number.isInteger(minutes) && minutes > 0 && minutes <= 10080 && minutes !== current;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (valid && !disabled) onSubmit(minutes);
  };
  return (
    <form onSubmit={submit} noValidate className="mt-2.5 flex flex-wrap items-center gap-2 text-[13.5px]">
      <label className="inline-flex items-center gap-2">
        새 예상 시간
        <input
          type="number"
          inputMode="numeric"
          min={1}
          max={10080}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          className="tabular w-20 rounded-[12px] border border-line-strong bg-white px-3 py-1.5 text-[14px] text-ink focus:border-violet focus:outline-none focus:ring-3 focus:ring-violet/15"
        />
        분
      </label>
      <button type="submit" disabled={!valid || disabled} className={btn.outline}>
        조정안 받기
      </button>
    </form>
  );
}

function CardFrame({ children, ...rest }: { children: ReactNode } & HTMLAttributes<HTMLElement>) {
  return (
    <article {...rest} className="self-stretch rounded-md border border-line bg-card px-4 py-3.5">
      {children}
    </article>
  );
}

function StatusChip({ task }: { task: Task }) {
  const chip = "inline-flex flex-none items-center gap-1 rounded-full px-2.5 py-[3px] text-[12px] leading-none";
  switch (task.status) {
    case "done":
      return (
        <span className={cn(chip, "bg-ok-bg text-ok-ink")}>
          <Check size={12} strokeWidth={2.6} aria-hidden="true" />
          완료
        </span>
      );
    case "partial":
      return <span className={cn(chip, "tabular bg-lav-soft text-violet-deep")}>{task.progress_percent}% 진행</span>;
    case "postponed":
      return <span className={cn(chip, "bg-cream text-acorn-deep")}>미룸</span>;
    case "skipped":
      return <span className={cn(chip, "bg-milk text-muted")}>건너뜀</span>;
    default:
      return null;
  }
}

/**
 * 카드 아래 결과 줄.
 * 완료·미룸·건너뜀 상태면 [실행 취소]를 둔다. 채팅에서 기록한 작업도 최신 기록을 취소할 수 있다.
 * 그사이 다른 기록이 쌓였으면 서버가 409로 막고, 그 문구를 그대로 보여준다.
 */
function CardNotice({
  task,
  notice,
  busy,
  onUndo,
  chatEventId,
}: {
  task: Task;
  notice: CheckNotice | null;
  busy: boolean;
  onUndo: () => void;
  chatEventId?: number;
}) {
  const closedText =
    task.status === "done"
      ? "완료로 기록했어요"
      : task.status === "postponed"
        ? "다음으로 미뤘어요"
        : task.status === "skipped"
          ? "이번 주는 건너뛰기로 했어요"
          : null;
  const recordedText = chatEventId !== undefined
    ? "이 대화에서 실행 기록을 저장했어요"
    : closedText;

  return (
    <>
      {notice?.kind === "error" ? (
        <p role="alert" className="mt-2 text-[12.5px] text-pink-ink">
          기록하지 못했어요 · {notice.message}
        </p>
      ) : null}
      {notice?.kind === "undone" ? (
        <p role="status" className="mt-2.5 text-[12.5px] text-violet-deep">기록을 취소했어요</p>
      ) : recordedText ? (
        <p
          role={notice && notice.kind !== "error" ? "status" : undefined}
          className="mt-2.5 flex flex-wrap items-center gap-x-1.5 text-[12.5px] text-violet-deep"
        >
          {recordedText} ·
          <button type="button" onClick={onUndo} disabled={busy} className="font-bold underline disabled:opacity-50">
            {busy ? "취소하는 중…" : "실행 취소"}
          </button>
        </p>
      ) : null}
    </>
  );
}
