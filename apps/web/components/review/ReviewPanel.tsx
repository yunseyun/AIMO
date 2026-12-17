"use client";

import { useState } from "react";
import { SemesterReport } from "@/components/review/SemesterReport";
import { WeeklyReport } from "@/components/review/WeeklyReport";
import { cn } from "@/lib/cn";

const VIEWS = [
  { id: "week", label: "주간 회고" },
  { id: "semester", label: "학기 리포트" },
] as const;

/** 회고 패널 (가이드 §4.5): 주간 회고 / 학기 리포트 */
export function ReviewPanel() {
  const [view, setView] = useState<(typeof VIEWS)[number]["id"]>("week");
  return (
    <div className="flex flex-col gap-4">
      <div role="group" aria-label="회고 종류" className="mx-auto flex w-full max-w-[320px] rounded-full bg-lav-soft/60 p-1">
        {VIEWS.map(({ id, label }) => (
          <button
            key={id}
            type="button"
            aria-pressed={view === id}
            onClick={() => setView(id)}
            className={cn(
              "flex-1 rounded-full py-1.5 text-[13.5px] font-medium transition-colors",
              view === id ? "bg-card text-violet-deep shadow-[0_1px_2px_rgba(43,42,74,.08)]" : "text-muted hover:text-ink",
            )}
          >
            {label}
          </button>
        ))}
      </div>
      {view === "week" ? <WeeklyReport /> : <SemesterReport />}
    </div>
  );
}
