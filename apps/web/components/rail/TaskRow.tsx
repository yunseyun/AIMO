import { Check } from "lucide-react";
import type { CheckNotice } from "@/hooks/useTaskCheck";
import { cn } from "@/lib/cn";
import { formatMinutes } from "@/lib/format";
import type { Task } from "@/types/api";

interface TaskRowProps {
  task: Task;
  onToggle: (task: Task) => void;
  onUndo: (task: Task, eventId: number) => void;
  /** 이 작업의 기록을 보내는 중 */
  pending: boolean;
  /** 다른 작업 기록을 보내는 중이라 잠시 누를 수 없음 */
  locked: boolean;
  /** 이 작업에 해당하는 결과 안내 */
  notice: CheckNotice | null;
}

/**
 * 레일의 작업 한 줄 (가이드 §4.2-2).
 * 원형 체크: todo 빈 원 / partial 진행률만큼 아래부터 lav로 채움 (aria-checked="mixed") / done violet + 흰 체크, 제목 취소선.
 */
export function TaskRow({ task, onToggle, onUndo, pending, locked, notice }: TaskRowProps) {
  const done = task.status === "done";
  const partial = task.status === "partial";

  const meta = [`예상 ${formatMinutes(task.est_minutes)}`];
  if (partial || ((task.status === "postponed" || task.status === "skipped") && task.progress_percent > 0)) {
    meta.push(`${task.progress_percent}% 진행`);
  }
  // 로드맵에서는 미룬·건너뛴 작업도 같은 목록에 나온다 (레일은 따로 모아 보여준다)
  if (task.status === "postponed") meta.push("미룸");
  if (task.status === "skipped") meta.push("건너뜀");

  return (
    <li className="flex gap-3 border-b border-line py-3 last:border-b-0">
      <button
        type="button"
        role="checkbox"
        aria-checked={done ? true : partial ? "mixed" : false}
        aria-label={`${task.title} 완료 표시`}
        aria-busy={pending}
        disabled={pending || locked}
        onClick={() => onToggle(task)}
        className={cn(
          "relative mt-px grid size-6 flex-none place-items-center overflow-hidden rounded-full border-[1.6px] bg-white transition-[background-color,border-color,opacity] duration-200",
          done ? "border-violet bg-violet" : partial ? "border-line-tint" : "border-line-strong",
          !pending && !locked && "hover:border-violet",
          pending && "opacity-60",
          locked && !pending && "cursor-wait",
        )}
      >
        {/* 진행 중: 진행률만큼 아래에서부터 채운다 (50% = 반원, 70% = 70% 높이) */}
        {partial ? (
          <i
            className="absolute inset-x-0 bottom-0 bg-lav transition-[height] duration-[400ms] ease-aimo"
            style={{ height: `${task.progress_percent}%` }}
            aria-hidden="true"
          />
        ) : null}
        <Check
          size={14}
          strokeWidth={3}
          aria-hidden="true"
          className={cn("relative text-white transition-opacity duration-200", done ? "opacity-100" : "opacity-0")}
        />
      </button>

      <div className="min-w-0">
        <p
          className={cn(
            "text-[15.5px] font-medium leading-[1.4] [overflow-wrap:anywhere] transition-colors",
            done && "text-faint line-through decoration-lav",
          )}
        >
          {task.title}
        </p>
        <p className="tabular mt-0.5 text-[12.5px] text-muted">{meta.join(" · ")}</p>
        <RowNotice task={task} notice={notice} onUndo={onUndo} locked={locked || pending} />
      </div>
    </li>
  );
}

function RowNotice({
  task,
  notice,
  onUndo,
  locked,
}: {
  task: Task;
  notice: CheckNotice | null;
  onUndo: TaskRowProps["onUndo"];
  locked: boolean;
}) {
  if (!notice) return null;
  if (notice.kind === "error") {
    return (
      <p role="alert" className="mt-1 text-[12px] text-pink-ink">
        기록하지 못했어요 · {notice.message}
      </p>
    );
  }
  return (
    <p role="status" className="mt-1 flex flex-wrap items-center gap-x-1.5 text-[12px] text-violet-deep">
      {notice.kind === "done" || notice.kind === "postponed" ? (
        <>
          {notice.kind === "done" ? "완료로 기록했어요" : "다음으로 미뤘어요"} ·
          <button
            type="button"
            onClick={() => onUndo(task, notice.eventId)}
            disabled={locked}
            className="font-bold underline disabled:opacity-50"
          >
            실행 취소
          </button>
        </>
      ) : (
        "완료 기록을 취소했어요"
      )}
    </p>
  );
}
