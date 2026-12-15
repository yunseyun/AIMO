"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useChat } from "@/hooks/useChat";
import { ApiError } from "@/lib/api/client";
import { getDraft } from "@/lib/api/chat";
import { queryKeys } from "@/lib/query-keys";
import type { ChatAction } from "@/types/api";

/**
 * 채팅 온보딩 초안 카드(학기·목표) 공통 동작.
 * - 카드에 담긴 status는 만들어질 때 값이라, 버튼은 GET /conversations/{id}/drafts/{draft_id}가 pending일 때만 켠다.
 *   (조회 중·조회 실패·이미 처리됨 → 꺼짐)
 * - 실패(409 등)하면 서버 문구를 보여준다. 최신 상태와 대화는 useChat이 다시 읽는다.
 */
export function useDraftCard(draftId: string) {
  const chat = useChat();
  const { conversationId } = chat;
  const [running, setRunning] = useState<ChatAction["type"] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const state = useQuery({
    queryKey: queryKeys.drafts.detail(conversationId ?? 0, draftId),
    queryFn: () => getDraft(conversationId!, draftId),
    enabled: conversationId !== null,
    retry: (count, err) => !(err instanceof ApiError && err.status === 404) && count < 2,
  });

  /** 성공하면 true */
  const run = async (action: ChatAction, text: string): Promise<boolean> => {
    setError(null);
    setRunning(action.type);
    try {
      await chat.act(action, text);
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "처리하지 못했어요. 잠시 뒤 다시 시도해 주세요.");
      return false;
    } finally {
      setRunning(null);
    }
  };

  const status = state.data?.status;
  return {
    status,
    /** 상태를 확인하지 못함. 버튼을 켜지 않고 다시 확인하게 한다 */
    statusFailed: state.isError && !status,
    notFound: state.error instanceof ApiError && state.error.status === 404,
    recheck: () => void state.refetch(),
    /** 버튼을 눌러도 되는지 */
    canAct: status === "pending" && !state.isError && !chat.isWaiting && !chat.isLoading,
    running,
    error,
    run,
  };
}

export type DraftCard = ReturnType<typeof useDraftCard>;
