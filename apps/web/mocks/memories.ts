import { ApiError } from "@/lib/api/client";
import { mockSleep } from "@/mocks/db";
import type { Memory, MemoryUpdate } from "@/types/api";

/* 기억 Mock (api-spec "기억 API 상세 계약"). 새로고침하면 처음 상태로 돌아간다. */

let memories: Memory[] = [
  {
    id: 8,
    kind: "stated",
    content: "코딩은 30분 단위로 나눠서 추천해 줘",
    scope: "코딩 작업",
    source: "user_message",
    evidence: [{ message_id: 21 }],
    sample_size: 1,
    status: "active",
    last_confirmed_at: null,
  },
  {
    id: 9,
    kind: "inferred",
    content: "조사 작업은 예상보다 오래 걸리는 편이에요",
    scope: "조사 작업",
    source: "progress_events",
    evidence: [{ event_id: 3 }],
    sample_size: 6,
    status: "active",
    last_confirmed_at: null,
  },
];

function find(id: number): Memory {
  const memory = memories.find((m) => m.id === id);
  if (!memory) throw new ApiError(404, "기억을 찾을 수 없습니다.");
  return memory;
}

export async function mockGetMemories(): Promise<Memory[]> {
  await mockSleep(200, 400);
  return structuredClone(memories);
}

export async function mockUpdateMemory(id: number, patch: MemoryUpdate): Promise<Memory> {
  await mockSleep(200, 400);
  const memory = find(id);
  if (patch.content !== undefined && !patch.content) throw new ApiError(422, "내용을 적어 주세요.");
  return structuredClone(Object.assign(memory, patch));
}

export async function mockConfirmMemory(id: number): Promise<Memory> {
  await mockSleep(200, 400);
  return structuredClone(Object.assign(find(id), { last_confirmed_at: new Date().toISOString() }));
}

export async function mockDeleteMemory(id: number): Promise<void> {
  await mockSleep(200, 400);
  find(id);
  memories = memories.filter((m) => m.id !== id);
}
