"use client";

import { useIsMutating, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { postChat } from "@/lib/api/chat";
import { queryKeys } from "@/lib/query-keys";
import type { ChatResponse, Mascot, UiBlock } from "@/types/api";

export interface UserMessage {
  id: string;
  role: "user";
  content: string;
  status: "sending" | "sent" | "failed";
  /** 실패했을 때 서버가 준 오류 문구({"detail"}) */
  error?: string;
}

export interface AssistantMessage {
  id: string;
  role: "assistant";
  /** 서버가 저장한 AI 응답 메시지 ID (POST /chat의 message_id) */
  messageId: number;
  content: string;
  uiBlocks: UiBlock[];
  mascot: Mascot | null;
}

export type ChatMessage = UserMessage | AssistantMessage;

interface ChatSession {
  conversationId: number | null;
  messages: ChatMessage[];
}

/*
 * 대화 내용은 서버 데이터라 Zustand가 아니라 TanStack Query 캐시에 둔다.
 * 지금은 이번 화면에서 주고받은 메시지만 담는다.
 * GET /conversations/{id}/messages가 준비되면 queryFn에서 이전 대화를 불러온다.
 */
const CHAT_KEY = ["chat", "session"] as const;
/** 채팅 전송 mutation 키. 채팅창·레일 등 여러 곳에서 useChat을 써도 "응답 기다리는 중"을 함께 본다. */
const SEND_KEY = ["chat", "send"] as const;
const EMPTY_SESSION: ChatSession = { conversationId: null, messages: [] };

let localSeq = 0;
const nextLocalId = () => `local-${Date.now()}-${++localSeq}`;

export function useChat() {
  const queryClient = useQueryClient();

  const { data: session } = useQuery({
    queryKey: CHAT_KEY,
    queryFn: () => queryClient.getQueryData<ChatSession>(CHAT_KEY) ?? EMPTY_SESSION,
    initialData: EMPTY_SESSION,
    // 둘 다 렌더링 중 Date.now() 호출을 막는다(Next.js 프리렌더 오류 방지).
    // "static"은 새로고침 대상이 아니라는 뜻이라 신선도 계산 자체를 건너뛴다.
    initialDataUpdatedAt: 0,
    staleTime: "static",
    gcTime: Infinity,
  });

  const update = (fn: (s: ChatSession) => ChatSession) =>
    queryClient.setQueryData<ChatSession>(CHAT_KEY, (s) => fn(s ?? EMPTY_SESSION));

  const setUserStatus = (id: string, status: UserMessage["status"], error?: string) =>
    update((s) => ({
      ...s,
      messages: s.messages.map((m) => (m.id === id && m.role === "user" ? { ...m, status, error } : m)),
    }));

  const mutation = useMutation<ChatResponse, Error, { localId: string; text: string }>({
    mutationKey: SEND_KEY,
    mutationFn: ({ text }) =>
      postChat({
        conversation_id: queryClient.getQueryData<ChatSession>(CHAT_KEY)?.conversationId ?? null,
        message: text,
      }),
    onSuccess: (res, { localId }) => {
      setUserStatus(localId, "sent");
      update((s) => ({
        conversationId: res.conversation_id,
        messages: [
          ...s.messages,
          {
            id: `ai-${res.message_id}`,
            role: "assistant",
            messageId: res.message_id,
            content: res.content,
            uiBlocks: res.ui_blocks,
            mascot: res.mascot ?? null,
          },
        ],
      }));
      // AI는 대화 중에 실행 기록·가용 시간 등을 저장할 수 있다. 레일의 작업·부하를 서버 값으로 다시 맞춘다.
      void queryClient.invalidateQueries({ queryKey: queryKeys.tasks.all });
      void queryClient.invalidateQueries({ queryKey: queryKeys.load.all });
      void queryClient.invalidateQueries({ queryKey: queryKeys.rewards });
    },
    onError: (err, { localId }) => setUserStatus(localId, "failed", err.message),
  });

  const isWaiting = useIsMutating({ mutationKey: SEND_KEY }) > 0;

  const send = (raw: string) => {
    const text = raw.trim();
    if (!text || isWaiting) return false;
    const localId = nextLocalId();
    update((s) => ({
      ...s,
      messages: [...s.messages, { id: localId, role: "user", content: text, status: "sending" }],
    }));
    mutation.mutate({ localId, text });
    return true;
  };

  /**
   * 실패한 메시지를 같은 내용으로 다시 보낸다.
   * 그사이 다른 대화가 이어졌을 수 있으므로, 실패한 말풍선을 지우고 맨 아래에 새로 보낸다.
   */
  const retry = (localId: string) => {
    if (isWaiting) return;
    const target = session.messages.find((m) => m.id === localId);
    if (target?.role !== "user" || target.status !== "failed") return;
    update((s) => ({ ...s, messages: s.messages.filter((m) => m.id !== localId) }));
    send(target.content);
  };

  return {
    messages: session.messages,
    /** AI 응답을 기다리는 중 (어느 화면에서 보냈든) */
    isWaiting,
    send,
    retry,
  };
}
