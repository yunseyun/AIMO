"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { SparkIcon } from "@/components/common/icons";
import { UiBlocks } from "@/components/chat/UiBlocks";
import type { ChatMessage } from "@/hooks/useChat";
import { cn } from "@/lib/cn";

interface MessageListProps {
  messages: ChatMessage[];
  isWaiting: boolean;
}

/** 채팅 메시지 목록 (가이드 §4.1). 새 메시지·입력 중 표시가 생기면 아래로 스크롤한다. */
export function MessageList({ messages, isWaiting }: MessageListProps) {
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, [messages.length, isWaiting]);

  return (
    <div
      ref={scrollRef}
      role="log"
      aria-live="polite"
      aria-label="대화 내용"
      className="flex min-h-0 flex-1 flex-col gap-3.5 overflow-y-auto px-4 pb-3 pt-4 desk:px-5"
    >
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
                <p className="text-[12.5px] text-pink-ink">보내지 못했어요</p>
              ) : null}
            </div>
          );
        }
        return (
          <AssistantRow key={m.id} showMark={prevRole !== "assistant"}>
            {m.content ? <AssistantBubble>{m.content}</AssistantBubble> : null}
            <UiBlocks blocks={m.uiBlocks} />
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
