import { USE_MOCK } from "@/lib/config";
import { apiFetch } from "@/lib/api/client";
import { mockGetConversations, mockGetDraft, mockGetMessages, mockPostChat, mockStartChat } from "@/mocks/chat";
import type {
  ChatRequest,
  ChatResponse,
  ChatStartRequest,
  ChatStartResponse,
  Conversation,
  DraftState,
  StoredMessage,
} from "@/types/api";

/** POST /chat — 사용자 메시지(와 카드 동작)를 보내고 답변·UI 블록·캐릭터 상태를 받는다 (JSON 기본 방식). */
export function postChat(req: ChatRequest): Promise<ChatResponse> {
  if (USE_MOCK) return mockPostChat(req);
  return apiFetch<ChatResponse>("/chat", { method: "POST", body: JSON.stringify(req) });
}

/** POST /chat/start — 학기가 없거나 이어서 물을 것이 있으면 AI가 먼저 말을 건다. 기능이 꺼진 서버는 404 */
export function startChat(req: ChatStartRequest): Promise<ChatStartResponse> {
  if (USE_MOCK) return mockStartChat(req);
  return apiFetch<ChatStartResponse>("/chat/start", { method: "POST", body: JSON.stringify(req) });
}

/** GET /conversations — 최근 대화부터 */
export function getConversations(): Promise<Conversation[]> {
  if (USE_MOCK) return mockGetConversations();
  return apiFetch<Conversation[]>("/conversations");
}

/** GET /conversations/{id}/messages — 오래된 메시지부터 */
export function getMessages(conversationId: number): Promise<StoredMessage[]> {
  if (USE_MOCK) return mockGetMessages(conversationId);
  return apiFetch<StoredMessage[]>(`/conversations/${conversationId}/messages`);
}

/** GET /conversations/{id}/drafts/{draft_id} — 학기·목표 초안의 최신 상태 */
export function getDraft(conversationId: number, draftId: string): Promise<DraftState> {
  if (USE_MOCK) return mockGetDraft(conversationId, draftId);
  return apiFetch<DraftState>(`/conversations/${conversationId}/drafts/${encodeURIComponent(draftId)}`);
}
