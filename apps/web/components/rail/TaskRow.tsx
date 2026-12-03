import { Check } from "lucide-react";
import { cn } from "@/lib/cn";
import { formatMinutes } from "@/lib/format";
import type { Task } from "@/types/api";

/**
 * 레일의 작업 한 줄 (가이드 §4.2-2).
 * 원형 체크: todo 빈 원 / partial 아래 절반 lav (aria-checked="mixed") / done violet + 흰 체크, 제목 취소선.
 * 3-2에서는 표시만 한다. 누르면 실행 기록을 보내는 동작은 3-3에서 붙인다.
 */
export function TaskRow({ task }: { task: Task }) {
  const done = task.status === "done";
  const partial = task.status === "partial";

  const meta = [`예상 ${formatMinutes(task.est_minutes)}`];
  if (partial) meta.push(`${task.progress_percent}% 진행`);

  return (
    <li className="flex gap-3 border-b border-line py-3 last:border-b-0">
      <TaskCheck state={done ? "true" : partial ? "mixed" : "false"} />
      <div className="min-w-0">
        <p
          className={cn(
            "text-[15.5px] font-medium leading-[1.4] [overflow-wrap:anywhere]",
            done && "text-faint line-through decoration-lav",
          )}
        >
          {task.title}
        </p>
        <p className="tabular mt-0.5 text-[12.5px] text-muted">{meta.join(" · ")}</p>
      </div>
    </li>
  );
}

type CheckState = "true" | "false" | "mixed";

const STATE_LABEL: Record<CheckState, string> = {
  true: "완료",
  mixed: "진행 중",
  false: "시작 전",
};

/** 원형 체크 모양 (24px). 지금은 상태 표시용이다. */
function TaskCheck({ state }: { state: CheckState }) {
  return (
    <span
      role="img"
      aria-label={STATE_LABEL[state]}
      className={cn(
        "relative mt-px grid size-6 flex-none place-items-center overflow-hidden rounded-full border-[1.6px] bg-white",
        state === "true" ? "border-violet bg-violet" : state === "mixed" ? "border-violet" : "border-line-strong",
      )}
    >
      {state === "mixed" ? <i className="absolute inset-x-0 bottom-0 h-1/2 bg-lav" aria-hidden="true" /> : null}
      <Check
        size={14}
        strokeWidth={3}
        aria-hidden="true"
        className={cn("relative text-white transition-opacity", state === "true" ? "opacity-100" : "opacity-0")}
      />
    </span>
  );
}
