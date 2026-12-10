"use client";

import Link from "next/link";
import { ChevronRight, PanelRight } from "lucide-react";
import { EmptyState } from "@/components/common/EmptyState";
import { useUiStore } from "@/stores/ui-store";

/**
 * 이번 주 계획 레일 (가이드 §4.2). 이번 단계는 뼈대만 둔다.
 * 부하 박스(GET /load)·작업 목록(GET /tasks)·체크(POST /tasks/{id}/progress)는 다음 단계에서 붙인다.
 */
export function WeeklyRail() {
  const setRailOpen = useUiStore((s) => s.setRailOpen);

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-lg border border-line bg-card">
      <div className="flex items-center border-b border-line px-4 py-3">
        <h2 className="text-[15.5px] font-bold">이번 주 계획</h2>
        <button
          type="button"
          onClick={() => setRailOpen(false)}
          aria-label="이번 주 계획 접기"
          className="ml-auto grid size-8 place-items-center rounded-full text-muted hover:bg-milk hover:text-ink"
        >
          <PanelRight size={18} strokeWidth={1.8} aria-hidden="true" />
        </button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto">
        <EmptyState title="이번 주 작업이 아직 없어요" hint="목표를 정하면 이번 주에 할 일이 여기에 모여요." />
      </div>

      <div className="border-t border-line px-4 py-3">
        <Link
          href="/roadmap"
          className="inline-flex items-center gap-0.5 text-[13.5px] font-medium text-violet-deep hover:underline"
        >
          로드맵 펼치기
          <ChevronRight size={16} strokeWidth={1.8} aria-hidden="true" />
        </Link>
      </div>
    </div>
  );
}
