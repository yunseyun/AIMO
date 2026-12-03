import { USE_MOCK } from "@/lib/config";
import { apiFetch } from "@/lib/api/client";
import { mockGetGoals, mockGetLoad, mockGetTask, mockGetTasks, mockPostProgress } from "@/mocks/tasks";
import type { Goal, Load, ProgressRequest, ProgressResponse, Task, TaskQuery } from "@/types/api";

/** GET /goals — 내 목표 목록 */
export function getGoals(): Promise<Goal[]> {
  if (USE_MOCK) return mockGetGoals();
  return apiFetch<Goal[]>("/goals");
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

/** GET /load — 주간 남은 작업량과 사용 가능 시간. week_start 생략 시 이번 주. */
export function getLoad(weekStart?: string): Promise<Load> {
  if (USE_MOCK) return mockGetLoad(weekStart);
  return apiFetch<Load>(`/load${weekStart ? `?week_start=${weekStart}` : ""}`);
}
