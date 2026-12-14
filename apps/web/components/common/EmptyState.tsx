import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

interface EmptyStateProps {
  title: string;
  hint?: ReactNode;
  /** 빈 상태에서 할 수 있는 동작 (버튼 등) */
  action?: ReactNode;
  className?: string;
}

/** 데이터가 없을 때 보여주는 공통 빈 상태. 수치를 지어내지 않고 상황만 말한다. */
export function EmptyState({ title, hint, action, className }: EmptyStateProps) {
  return (
    <div className={cn("flex flex-col items-center justify-center gap-1 px-4 py-10 text-center", className)}>
      <p className="text-[14px] font-medium text-muted">{title}</p>
      {hint ? <p className="text-[13px] text-faint">{hint}</p> : null}
      {action ? <div className="mt-3">{action}</div> : null}
    </div>
  );
}
