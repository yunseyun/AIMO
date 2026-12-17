"use client";

import { useState } from "react";
import { ArrowUp, PanelRight } from "lucide-react";
import { SparkIcon } from "@/components/common/icons";
import { PetLane } from "@/components/character/PetLane";
import { MessageList } from "@/components/chat/MessageList";
import { QuickChips } from "@/components/chat/QuickChips";
import { useChat } from "@/hooks/useChat";
import { useSemester } from "@/hooks/useSemester";
import { useWeekTasks } from "@/hooks/useWeekPlan";
import { USE_MOCK } from "@/lib/config";
import { tabLabel, withObjectParticle, type AppView } from "@/lib/navigation";
import { useUiStore } from "@/stores/ui-store";

interface ChatPanelProps {
  view: AppView;
}

/** 항상 떠 있는 AI 대화 영역 (architecture.md `ChatPanel`, 가이드 §4.1) */
export function ChatPanel({ view }: ChatPanelProps) {
  const railOpen = useUiStore((s) => s.railOpen);
  const showPet = useUiStore((s) => s.showPet);
  const setRailOpen = useUiStore((s) => s.setRailOpen);
  const isPanel = view !== "chat";

  const { messages, liveCount, isLoading, loadFailed, reload, isWaiting, send, retry } = useChat();
  const [draft, setDraft] = useState("");
  const isEmpty = messages.length === 0 && !isWaiting;

  // 이번 주 첫 미완료 작업으로 "○○ 끝냈어" 칩을 만든다 (레일과 같은 캐시).
  const { data: weekTasks } = useWeekTasks();
  const nextTask = weekTasks?.find((t) => t.status === "todo" || t.status === "partial");
  const doneChip = nextTask ? `${nextTask.title} 끝냈어` : undefined;
  // 학기가 없으면 AI가 먼저 학기를 묻는다. 그동안은 계획용 칩을 숨기고 답하는 예를 보여준다.
  const semester = useSemester();
  const needsSemester = (semester.error as { status?: number } | null)?.status === 404;

  // 다람쥐가 머리줄 위로 넘쳐 보이도록 카드는 잘라내지 않는다 (대화 목록은 자체 스크롤)
  return (
    <div className="flex h-full flex-col rounded-lg border border-line bg-card">
      <div className="flex items-center gap-2 border-b border-line px-4 py-3">
        <h2 className="flex-none text-[15.5px] font-bold">아이모와 대화</h2>
        {USE_MOCK ? (
          <span className="flex-none rounded-full bg-pending-bg px-2 py-0.5 text-[11px] text-muted" title="백엔드 대신 Mock 응답을 쓰고 있어요">
            Mock
          </span>
        ) : null}
        {isPanel ? (
          <span className="flex-none rounded-full bg-lav-soft px-2.5 py-0.5 text-[12px] text-violet-deep">대화 유지</span>
        ) : null}
        {showPet ? (
          <PetLane
            className="-my-3 ml-2 min-w-[80px] flex-1 self-stretch"
            activityKey={`${liveCount}:${draft}`}
            thinking={isWaiting}
          />
        ) : (
          <span className="flex-1" />
        )}
        {!isPanel && !railOpen ? (
          <button
            type="button"
            onClick={() => setRailOpen(true)}
            className="hidden flex-none items-center gap-1.5 rounded-full border border-lav bg-card px-3 py-1.5 text-[13px] text-violet-deep hover:bg-lav-soft/45 desk:inline-flex"
          >
            <PanelRight size={16} strokeWidth={1.8} aria-hidden="true" />
            이번 주 계획 보기
          </button>
        ) : null}
      </div>

      {isLoading ? (
        <div className="grid min-h-0 flex-1 place-items-center px-6" role="status">
          <p className="animate-pulse text-[14px] text-muted">대화를 불러오는 중이에요…</p>
        </div>
      ) : isEmpty ? (
        <div className="flex min-h-0 flex-1 flex-col items-center justify-center gap-2 overflow-y-auto px-6 text-center">
          <SparkIcon width={24} height={24} />
          <p className="text-[14px] text-muted">이번 주에 한 일이나 바뀐 일정을 편하게 말해 주세요.</p>
          {loadFailed ? (
            <p role="alert" className="text-[12.5px] text-pink-ink">
              지난 대화를 불러오지 못했어요 ·{" "}
              <button type="button" onClick={reload} className="font-bold underline">
                다시 불러오기
              </button>
            </p>
          ) : null}
        </div>
      ) : (
        <MessageList messages={messages} isWaiting={isWaiting} onRetry={retry} onAsk={send} />
      )}

      <div className="border-t border-line px-3 pb-3 pt-2">
        {isPanel ? (
          <p className="px-2 pb-2 text-[12.5px] text-muted" role="status">
            현재 {withObjectParticle(tabLabel(view))} 함께 보고 있어요
          </p>
        ) : null}
        <form
          className="flex items-center gap-2"
          autoComplete="off"
          onSubmit={(e) => {
            e.preventDefault();
            if (send(draft)) setDraft("");
          }}
        >
          <label htmlFor="chat-input" className="sr-only">
            아이모에게 보낼 메시지
          </label>
          <input
            id="chat-input"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              // 한글 조합 중 Enter는 조합 완료로만 쓰고 보내지 않는다 (중복 전송·글자 남음 방지).
              if (e.key === "Enter" && (e.nativeEvent.isComposing || e.keyCode === 229)) {
                e.preventDefault();
              }
            }}
            placeholder={needsSemester ? "예: 겨울방학, 2026-12-21부터 2027-02-28까지" : "아이모에게 이야기하기…"}
            className="h-[46px] min-w-0 flex-1 rounded-full border border-line-strong bg-milk px-5 text-[15px] outline-none placeholder:text-faint focus:border-violet focus:bg-card focus:ring-[3px] focus:ring-lav/60"
          />
          <button
            type="submit"
            disabled={!draft.trim() || isWaiting || isLoading}
            aria-label="보내기"
            className="grid size-[46px] shrink-0 place-items-center rounded-full bg-violet text-white transition-[background-color,scale] hover:bg-violet-deep active:scale-95 disabled:opacity-50"
          >
            <ArrowUp size={20} strokeWidth={1.8} aria-hidden="true" />
          </button>
        </form>
        {needsSemester ? null : <QuickChips onPick={send} disabled={isWaiting || isLoading} leading={doneChip} />}
      </div>
    </div>
  );
}
