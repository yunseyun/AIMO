"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { SparkIcon } from "@/components/common/icons";
import { UiBlocks } from "@/components/chat/UiBlocks";
import type { ChatMessage } from "@/hooks/useChat";
import { cn } from "@/lib/cn";

interface MessageListProps {
  messages: ChatMessage[];
  isWaiting: boolean;
  onRetry: (localId: string) => void;
  /** 카드 버튼에서 채팅으로 이어서 말하기 */
  onAsk: (text: string) => void;
}

/** 맨 아래에서 이 거리(px) 안이면 "아래를 보고 있다"고 본다. */
const STICK_THRESHOLD = 80;

/**
 * 채팅 메시지 목록 (가이드 §4.1).
 * 스크롤: 사용자가 맨 아래를 보고 있을 때만 새 메시지·크기 변화를 따라 내려간다.
 * 위로 올려 지난 대화를 읽는 중이면 끌어내리지 않는다. 내가 보낸 메시지는 항상 보이게 한다.
 */
export function MessageList({ messages, isWaiting, onRetry, onAsk }: MessageListProps) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const contentRef = useRef<HTMLDivElement>(null);
  const stickToBottom = useRef(true);
  const opened = useRef(false);

  const scrollToBottom = (behavior: ScrollBehavior) => {
    const el = scrollRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior });
  };

  // 같은 작업 카드가 여러 번 나오면 보상은 가장 최근 카드에만 붙인다 (같은 보상을 두 번 보여주지 않도록).
  const latestCardOf = new Map<number, string>();
  for (const m of messages) {
    if (m.role !== "assistant") continue;
    for (const b of m.uiBlocks) if (b.type === "task_card") latestCardOf.set(b.ref.task_id, m.id);
  }

  const last = messages.at(-1);
  const justSent = last?.role === "user" && last.status === "sending";

  // 새 메시지·입력 중 표시
  useEffect(() => {
    if (justSent) stickToBottom.current = true;
    // 지난 대화를 열 때는 바로 맨 아래를 보여준다 (처음부터 훑어 내려가지 않게)
    if (stickToBottom.current) scrollToBottom(opened.current ? "smooth" : "auto");
    opened.current = true;
  }, [messages.length, isWaiting, justSent]);

  // 화면 크기(모바일 회전·패널 전환)나 내용 높이(카드 로딩)가 바뀔 때
  useEffect(() => {
    const el = scrollRef.current;
    const content = contentRef.current;
    if (!el || !content) return;
    const observer = new ResizeObserver(() => {
      if (stickToBottom.current) scrollToBottom("auto");
    });
    observer.observe(el);
    observer.observe(content);
    return () => observer.disconnect();
  }, []);

  return (
    <div
      ref={scrollRef}
      role="log"
      aria-live="polite"
      aria-label="대화 내용"
      onScroll={(e) => {
        const el = e.currentTarget;
        stickToBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < STICK_THRESHOLD;
      }}
      className="min-h-0 flex-1 overflow-y-auto"
    >
      <div ref={contentRef} className="flex flex-col gap-3.5 px-4 pb-3 pt-4 desk:px-5">
      {messages.map((m, i) => {
        const prevRole = messages[i - 1]?.role;
        if (m.role === "user") {
          return (
            <div key={m.id} className="flex animate-message-rise flex-col items-end gap-1">
              <div
                className={cn(
                  "max-w-[min(460px,82%)] whitespace-pre-line rounded-[20px] rounded-br-[6px] bg-violet px-4 py-[11px] text-white [overflow-wrap:anywhere]",
                  m.status === "sending" && "opacity-80",
                )}
              >
                {m.content}
              </div>
              {m.status === "failed" ? (
                <p className="flex flex-wrap items-center justify-end gap-x-2 text-[12.5px] text-pink-ink" role="alert">
                  <span>보내지 못했어요{m.error ? ` · ${m.error}` : ""}</span>
                  <button
                    type="button"
                    onClick={() => onRetry(m.id)}
                    disabled={isWaiting}
                    className="rounded-full border border-line-strong bg-card px-2.5 py-0.5 text-[12.5px] font-medium text-ink hover:border-violet hover:bg-lav-soft disabled:opacity-50"
                  >
                    다시 보내기
                  </button>
                </p>
              ) : null}
            </div>
          );
        }
        return (
          <AssistantRow key={m.id} showMark={prevRole !== "assistant"}>
            {m.content ? <AssistantBubble>{m.content}</AssistantBubble> : null}
            <UiBlocks
              blocks={m.uiBlocks}
              onAsk={onAsk}
              chatBusy={isWaiting}
              showReward={(taskId) => latestCardOf.get(taskId) === m.id}
            />
          </AssistantRow>
        );
      })}

      {isWaiting ? (
        <AssistantRow showMark={messages.at(-1)?.role !== "assistant"}>
          <div
            className="inline-flex gap-1 self-start rounded-[20px] rounded-tl-[6px] bg-lav-soft px-4 py-3.5"
            role="status"
            aria-label="아이모가 답을 쓰고 있어요"
          >
            {[0, 150, 300].map((delay) => (
              <i
                key={delay}
                className="size-1.5 animate-typing-blink rounded-full bg-violet opacity-35"
                style={{ animationDelay: `${delay}ms` }}
              />
            ))}
          </div>
        </AssistantRow>
      ) : null}
      </div>
    </div>
  );
}

/** AI 메시지 줄: 앞에 반짝이 아이콘. 같은 사람이 이어 말하면 아이콘 자리는 비워 둔다. */
function AssistantRow({ showMark, children }: { showMark: boolean; children: ReactNode }) {
  return (
    <div className="flex max-w-full animate-message-rise gap-2">
      <div className={cn("w-5 flex-none pt-2.5", !showMark && "invisible")}>
        <SparkIcon />
      </div>
      <div className="flex min-w-0 max-w-[min(560px,90%)] flex-col gap-2">{children}</div>
    </div>
  );
}

function AssistantBubble({ children }: { children: ReactNode }) {
  return (
    <div className="self-start whitespace-pre-line rounded-[20px] rounded-tl-[6px] bg-lav-soft px-4 py-[11px] [overflow-wrap:anywhere]">
      {children}
    </div>
  );
}
