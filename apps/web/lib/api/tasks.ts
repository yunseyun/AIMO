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
  mockUpdateGoal,
  mockPostProgress,
  mockPutAvailability,
  mockUndoProgress,
} from "@/mocks/tasks";
import type { Availability, AvailabilityRequest, Goal, GoalUpdate, Load, Roadmap, ProgressEvent, ProgressRequest, ProgressResponse, Rewards, RewardsOut, Task, TaskQuery } from "@/types/api";

/** GET /goals — 내 목표 목록 */
export function getGoals(): Promise<Goal[]> {
  if (USE_MOCK) return mockGetGoals();
  return apiFetch<Goal[]>("/goals");
}

/** PATCH /goals/{id} — 제목·설명·완료 기준 수정 (초안). 마감·우선순위는 이 경로에서 바꾸지 않는다. */
export function updateGoal(id: number, patch: GoalUpdate): Promise<Goal> {
  if (USE_MOCK) return mockUpdateGoal(id, patch);
  return apiFetch<Goal>(`/goals/${id}`, { method: "PATCH", body: JSON.stringify(patch) });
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

/** PUT /availability — 그 주의 가용 시간 저장 (사용자가 말한 사실이라 승인 없이 바로 기록) */
export function putAvailability(req: AvailabilityRequest): Promise<Availability> {
  if (USE_MOCK) return mockPutAvailability(req);
  return apiFetch<Availability>("/availability", { method: "PUT", body: JSON.stringify(req) });
}

/**
 * 작업 도토리 지급 기준: 완료한 작업의 예상 분 누적 30분마다 1개 (open-decisions #5, apps/api MINUTES_PER_ACORN).
 * 서버 응답에 "다음 도토리까지 남은 분"이 없어 화면에서 계산한다. 서버가 그 값을 주면 이 상수는 지운다.
 */
const MINUTES_PER_ACORN = 30;

/** GET /rewards — 도토리 잔액과 지급 이력. 서버 응답(RewardsOut)을 화면용 형태로 바꾼다. */
export async function getRewards(): Promise<Rewards> {
  const out = USE_MOCK ? await mockGetRewards() : await apiFetch<RewardsOut>("/rewards");
  return {
    balance: out.acorns,
    minutes_to_next_acorn: MINUTES_PER_ACORN - out.carry_minutes,
    history: out.history.map((h) => ({ ...h, cause_event_id: h.cause_event_id ?? null })),
  };
}
