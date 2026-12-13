import { USE_MOCK } from "@/lib/config";
import { apiFetch } from "@/lib/api/client";
import { mockPostChat } from "@/mocks/chat";
import type { ChatRequest, ChatResponse } from "@/types/api";

/** POST /chat — 사용자 메시지를 보내고 답변·UI 블록·캐릭터 상태를 받는다 (JSON 기본 방식). */
export function postChat(req: ChatRequest): Promise<ChatResponse> {
  if (USE_MOCK) return mockPostChat(req);
  return apiFetch<ChatResponse>("/chat", { method: "POST", body: JSON.stringify(req) });
}
