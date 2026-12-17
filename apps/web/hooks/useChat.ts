"use client";

import { useIsMutating, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { petReactToChat } from "@/components/character/pet-reactions";
import { ApiError } from "@/lib/api/client";
import { getConversations, getMessages, postChat, startChat } from "@/lib/api/chat";
import { queryKeys } from "@/lib/query-keys";
import type { ChatAction, ChatResponse, Mascot, StoredMessage, UiBlock } from "@/types/api";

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
  /** 들어올 때 서버에서 불러온 메시지 수. 그 뒤에 주고받은 것과 구분한다 */
  loadedCount: number;
}

/*
 * 대화 내용은 서버 데이터라 Zustand가 아니라 TanStack Query 캐시에 둔다.
 * 들어올 때 최근 대화를 불러오고, 그 뒤로 주고받은 메시지는 캐시에 이어 붙인다.
 */
const CHAT_KEY = ["chat", "session"] as const;
/** 채팅 전송 mutation 키. 채팅창·레일 등 여러 곳에서 useChat을 써도 "응답 기다리는 중"을 함께 본다. */
const SEND_KEY = ["chat", "send"] as const;
const EMPTY_SESSION: ChatSession = { conversationId: null, messages: [], loadedCount: 0 };

let localSeq = 0;
const nextLocalId = () => `local-${Date.now()}-${++localSeq}`;

/** 시작 요청 ID. 불러오기가 실패해 다시 시도하면 같은 값을 써서 첫 질문이 두 번 생기지 않게 한다. */
let startRequestId: string | null = null;

const statusOf = (err: unknown) => (err instanceof ApiError ? err.status : undefined);

const fromStored = (m: StoredMessage): ChatMessage =>
  m.role === "user"
    ? { id: `user-${m.id}`, role: "user", content: m.content, status: "sent" }
    : { id: `ai-${m.id}`, role: "assistant", messageId: m.id, content: m.content, uiBlocks: m.ui_blocks, mascot: null };

/**
 * 채팅 시작: 가장 최근 대화를 골라 POST /chat/start로 알리고(학기가 없으면 AI가 먼저 묻는다), 저장된 메시지를 불러온다.
 * 첫 질문도 서버에 저장된 메시지라 목록 조회 한 번으로 함께 온다.
 */
async function loadSession(): Promise<ChatSession> {
  let conversationId = (await getConversations())[0]?.id ?? null;
  startRequestId ??= crypto.randomUUID();
  try {
    conversationId = (await startChat({ conversation_id: conversationId, request_id: startRequestId })).conversation_id;
  } catch (err) {
    // 채팅 온보딩이 꺼진 서버(ENABLE_INTEGRATED_CHAT=false)는 404. 지난 대화만 보여준다.
    if (statusOf(err) !== 404) throw err;
  }
  const messages = conversationId === null ? [] : (await getMessages(conversationId)).map(fromStored);
  startRequestId = null;
  return { conversationId, messages, loadedCount: messages.length };
}

interface SendInput {
  localId: string;
  text: string;
  action?: ChatAction;
}

export function useChat() {
  const queryClient = useQueryClient();

  const sessionQuery = useQuery({
    queryKey: CHAT_KEY,
    queryFn: loadSession,
    // 주고받은 메시지를 이어 붙인 캐시라 저절로 다시 불러오지 않는다
    staleTime: Infinity,
    gcTime: Infinity,
  });
  const session = sessionQuery.data ?? EMPTY_SESSION;
  const isLoading = sessionQuery.isPending;

  const update = (fn: (s: ChatSession) => ChatSession) =>
    queryClient.setQueryData<ChatSession>(CHAT_KEY, (s) => fn(s ?? EMPTY_SESSION));

  const removeMessage = (id: string) => update((s) => ({ ...s, messages: s.messages.filter((m) => m.id !== id) }));

  const setUserStatus = (id: string, status: UserMessage["status"], error?: string) =>
    update((s) => ({
      ...s,
      messages: s.messages.map((m) => (m.id === id && m.role === "user" ? { ...m, status, error } : m)),
    }));

  /** AI는 대화 중에 학기·목표·실행 기록·가용 시간을 저장할 수 있다. 화면을 서버 값으로 다시 맞춘다. */
  const refreshServerData = () => {
    for (const queryKey of [
      queryKeys.drafts.all,
      queryKeys.semester,
      queryKeys.goals,
      queryKeys.tasks.all,
      queryKeys.load.all,
      queryKeys.rewards,
      queryKeys.proposals.all,
      queryKeys.reviews.all,
      queryKeys.memories,
    ]) {
      void queryClient.invalidateQueries({ queryKey });
    }
  };

  const mutation = useMutation<ChatResponse, Error, SendInput>({
    mutationKey: SEND_KEY,
    mutationFn: ({ text, action }) =>
      postChat({
        conversation_id: queryClient.getQueryData<ChatSession>(CHAT_KEY)?.conversationId ?? null,
        message: text,
        ...(action ? { action } : {}),
      }),
    onSuccess: (res, { localId }) => {
      const id = `ai-${res.message_id}`;
      update((s) => {
        // 이미 처리된 확정을 다시 보내면 서버가 처음 답변을 그대로 돌려준다 → 말풍선을 또 만들지 않는다
        if (s.messages.some((m) => m.id === id)) {
          return { ...s, messages: s.messages.filter((m) => m.id !== localId) };
        }
        return {
          ...s,
          conversationId: res.conversation_id,
          messages: [
            ...s.messages.map((m) => (m.id === localId && m.role === "user" ? { ...m, status: "sent" as const } : m)),
            {
              id,
              role: "assistant" as const,
              messageId: res.message_id,
              content: res.content,
              uiBlocks: res.ui_blocks,
              mascot: res.mascot ?? null,
            },
          ],
        };
      });
      refreshServerData();
      petReactToChat(res.ui_blocks, res.mascot?.state);
    },
    onError: (err, { localId, action }) => {
      if (!action) {
        setUserStatus(localId, "failed", err.message);
        return;
      }
      // 카드 동작은 "다시 보내기" 대신 카드에서 안내한다. 응답만 못 받고 서버에는 반영됐을 수 있어 최신 대화를 다시 읽는다.
      removeMessage(localId);
      void queryClient.invalidateQueries({ queryKey: CHAT_KEY });
      refreshServerData();
    },
  });

  const isWaiting = useIsMutating({ mutationKey: SEND_KEY }) > 0;

  const push = (text: string): string => {
    // 대화를 다시 읽는 중이면 멈춘다. 방금 쓴 말풍선이 조회 결과로 덮이지 않게.
    void queryClient.cancelQueries({ queryKey: CHAT_KEY });
    const localId = nextLocalId();
    update((s) => ({
      ...s,
      messages: [...s.messages, { id: localId, role: "user", content: text, status: "sending" }],
    }));
    return localId;
  };

  const send = (raw: string) => {
    const text = raw.trim();
    if (!text || isWaiting || isLoading) return false;
    mutation.mutate({ localId: push(text), text });
    return true;
  };

  /** 카드 버튼의 명시적 동작(확정·수정·취소). 실패하면 던지므로 카드에서 안내한다. text는 대화에 남는 내 말. */
  const act = async (action: ChatAction, text: string): Promise<void> => {
    if (isWaiting || isLoading) return;
    await mutation.mutateAsync({ localId: push(text), text, action });
  };

  /**
   * 실패한 메시지를 같은 내용으로 다시 보낸다.
   * 그사이 다른 대화가 이어졌을 수 있으므로, 실패한 말풍선을 지우고 맨 아래에 새로 보낸다.
   */
  const retry = (localId: string) => {
    if (isWaiting) return;
    const target = session.messages.find((m) => m.id === localId);
    if (target?.role !== "user" || target.status !== "failed") return;
    removeMessage(localId);
    send(target.content);
  };

  return {
    conversationId: session.conversationId,
    messages: session.messages,
    /** 들어온 뒤 주고받은 메시지 수 (불러온 지난 대화 제외) */
    liveCount: Math.max(0, session.messages.length - session.loadedCount),
    /** 지난 대화를 불러오는 중. 어느 대화에 이어 쓸지 아직 몰라 보낼 수 없다 */
    isLoading,
    /** 지난 대화를 불러오지 못함. 그대로 말을 걸면 새 대화로 시작한다 */
    loadFailed: sessionQuery.isError && sessionQuery.data === undefined,
    reload: () => void sessionQuery.refetch(),
    /** AI 응답을 기다리는 중 (어느 화면에서 보냈든) */
    isWaiting,
    send,
    act,
    retry,
  };
}
