import { USE_MOCK } from "@/lib/config";
import { apiFetch } from "@/lib/api/client";
import {
  mockGetGoals,
  mockGetLoad,
  mockGetProgress,
  mockGetRoadmap,
  mockGetRewards,
  mockGetTask,
  mockGetTasks,
  mockPostProgress,
  mockUndoProgress,
} from "@/mocks/tasks";
import type { Goal, Load, Roadmap, ProgressEvent, ProgressRequest, ProgressResponse, Rewards, Task, TaskQuery } from "@/types/api";

/** GET /goals — 내 목표 목록 */
export function getGoals(): Promise<Goal[]> {
  if (USE_MOCK) return mockGetGoals();
  return apiFetch<Goal[]>("/goals");
}

/** GET /goals/{id}/roadmap — 목표·월별 마일스톤·마일스톤별 작업·마일스톤 미연결 작업 (보관한 항목 제외) */
export function getRoadmap(goalId: number): Promise<Roadmap> {
  if (USE_MOCK) return mockGetRoadmap(goalId);
  return apiFetch<Roadmap>(`/goals/${goalId}/roadmap`);
}

/** GET /tasks — 주별 작업 목록. week_start 생략 시 서버가 이번 주 월요일을 쓴다. */
export function getTasks(query: TaskQuery = {}): Promise<Task[]> {
  if (USE_MOCK) return mockGetTasks(query);
  const params = new URLSearchParams();
  if (query.week_start) params.set("week_start", query.week_start);
  if (query.status) params.set("status", query.status);
  if (query.unassigned) params.set("unassigned", "true");
  const qs = params.toString();
  return apiFetch<Task[]>(`/tasks${qs ? `?${qs}` : ""}`);
}

/** GET /tasks/{id} */
export function getTask(id: number): Promise<Task> {
  if (USE_MOCK) return mockGetTask(id);
  return apiFetch<Task>(`/tasks/${id}`);
}

/** POST /tasks/{id}/progress — 실행 기록 (done · partial · postponed · skipped) */
export function postProgress(id: number, req: ProgressRequest): Promise<ProgressResponse> {
  if (USE_MOCK) return mockPostProgress(id, req);
  return apiFetch<ProgressResponse>(`/tasks/${id}/progress`, { method: "POST", body: JSON.stringify(req) });
}

/** GET /tasks/{id}/progress — 실행·정정 이력, 발생 순서 (초안) */
export function getProgress(id: number): Promise<ProgressEvent[]> {
  if (USE_MOCK) return mockGetProgress(id);
  return apiFetch<ProgressEvent[]>(`/tasks/${id}/progress`);
}

/**
 * POST /tasks/{id}/progress/{event_id}/undo — [실행 취소] (초안).
 * 현재 상태를 만든 최신 기록만 취소할 수 있고, 이후 변경이 있으면 409다.
 */
export function undoProgress(id: number, eventId: number): Promise<ProgressResponse> {
  if (USE_MOCK) return mockUndoProgress(id, eventId);
  return apiFetch<ProgressResponse>(`/tasks/${id}/progress/${eventId}/undo`, { method: "POST", body: "{}" });
}

/** GET /load — 주간 남은 작업량과 사용 가능 시간. week_start 생략 시 이번 주. */
export function getLoad(weekStart?: string): Promise<Load> {
  if (USE_MOCK) return mockGetLoad(weekStart);
  return apiFetch<Load>(`/load${weekStart ? `?week_start=${weekStart}` : ""}`);
}

/** GET /rewards — 도토리 잔액과 지급 이력 (초안. 응답 형식은 프론트 제안, B1 합의 필요) */
export function getRewards(): Promise<Rewards> {
  if (USE_MOCK) return mockGetRewards();
  return apiFetch<Rewards>("/rewards");
}
