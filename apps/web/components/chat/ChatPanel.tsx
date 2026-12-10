"use client";

import { ArrowUp, PanelRight } from "lucide-react";
import { SparkIcon } from "@/components/common/icons";
import { tabLabel, withObjectParticle, type AppView } from "@/lib/navigation";
import { useUiStore } from "@/stores/ui-store";

interface ChatPanelProps {
  view: AppView;
}

/**
 * 항상 떠 있는 AI 대화 영역 (architecture.md `ChatPanel`, 가이드 §4.1).
 * 이번 단계는 레이아웃 뼈대만 둔다. 메시지 목록·입력·Mock /chat은 다음 단계에서 붙인다.
 */
export function ChatPanel({ view }: ChatPanelProps) {
  const railOpen = useUiStore((s) => s.railOpen);
  const setRailOpen = useUiStore((s) => s.setRailOpen);
  const isPanel = view !== "chat";

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-lg border border-line bg-card">
      <div className="flex items-center gap-2 border-b border-line px-4 py-3">
        <h2 className="text-[15.5px] font-bold">아이모와 대화</h2>
        {isPanel ? (
          <span className="rounded-full bg-lav-soft px-2.5 py-0.5 text-[12px] text-violet-deep">대화 유지</span>
        ) : null}
        {!isPanel && !railOpen ? (
          <button
            type="button"
            onClick={() => setRailOpen(true)}
            className="ml-auto hidden items-center gap-1.5 rounded-full border border-lav bg-card px-3 py-1.5 text-[13px] text-violet-deep hover:bg-lav-soft/45 desk:inline-flex"
          >
            <PanelRight size={16} strokeWidth={1.8} aria-hidden="true" />
            이번 주 계획 보기
          </button>
        ) : null}
      </div>

      <div className="flex min-h-0 flex-1 flex-col items-center justify-center gap-2 overflow-y-auto px-6 text-center">
        <SparkIcon width={24} height={24} />
        <p className="text-[14px] text-muted">이번 주에 한 일이나 바뀐 일정을 편하게 말해 주세요.</p>
      </div>

      <div className="border-t border-line px-3 pb-3 pt-2">
        {isPanel ? (
          <p className="px-2 pb-2 text-[12.5px] text-muted" role="status">
            현재 {withObjectParticle(tabLabel(view))} 함께 보고 있어요
          </p>
        ) : null}
        <form className="flex items-center gap-2" onSubmit={(e) => e.preventDefault()}>
          <label htmlFor="chat-input" className="sr-only">
            아이모에게 보낼 메시지
          </label>
          <input
            id="chat-input"
            disabled
            placeholder="메시지를 입력하세요"
            className="h-[46px] min-w-0 flex-1 rounded-full border border-line-strong bg-milk px-5 text-[15px] outline-none placeholder:text-faint focus:border-violet focus:bg-card focus:ring-[3px] focus:ring-lav/60 disabled:cursor-not-allowed"
          />
          <button
            type="submit"
            disabled
            aria-label="보내기"
            className="grid size-[46px] shrink-0 place-items-center rounded-full bg-violet text-white hover:bg-violet-deep disabled:opacity-50"
          >
            <ArrowUp size={20} strokeWidth={1.8} aria-hidden="true" />
          </button>
        </form>
      </div>
    </div>
  );
}
