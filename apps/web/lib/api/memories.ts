import { USE_MOCK } from "@/lib/config";
import { apiFetch } from "@/lib/api/client";
import { mockConfirmMemory, mockDeleteMemory, mockGetMemories, mockUpdateMemory } from "@/mocks/memories";
import type { Memory, MemoryUpdate } from "@/types/api";

/** GET /memories — 꺼 둔 기억도 포함 */
export function getMemories(): Promise<Memory[]> {
  if (USE_MOCK) return mockGetMemories();
  return apiFetch<Memory[]>("/memories");
}

/** PATCH /memories/{id} — 내용·범위 수정, 켜기·끄기 */
export function updateMemory(id: number, patch: MemoryUpdate): Promise<Memory> {
  if (USE_MOCK) return mockUpdateMemory(id, patch);
  return apiFetch<Memory>(`/memories/${id}`, { method: "PATCH", body: JSON.stringify(patch) });
}

/** POST /memories/{id}/confirm — 추론한 패턴이 맞다고 확인. 확인해야 추천에 쓴다 */
export function confirmMemory(id: number): Promise<Memory> {
  if (USE_MOCK) return mockConfirmMemory(id);
  return apiFetch<Memory>(`/memories/${id}/confirm`, { method: "POST", body: "{}" });
}

/** DELETE /memories/{id} (204) */
export function deleteMemory(id: number): Promise<void> {
  if (USE_MOCK) return mockDeleteMemory(id);
  return apiFetch<void>(`/memories/${id}`, { method: "DELETE" });
}
