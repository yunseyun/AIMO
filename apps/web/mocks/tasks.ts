import { ApiError } from "@/lib/api/client";
import { thisWeekStart, todaySeoul } from "@/lib/week";
import { MOCK_ACORN_MINUTES, MOCK_BUFFER_RATIO, mockDb, mockSleep } from "@/mocks/db";
import type { Availability, AvailabilityRequest, Goal, GoalUpdate, Load, LoadFigures, Roadmap, ProgressEvent, ProgressRequest, ProgressResponse, Task, TaskQuery, RewardsOut, FeedResult } from "@/types/api";

/*
 * 목표·작업·실행 기록·부하 Mock. 규칙은 docs/api-spec.md를 따른다.
 * 실제 서비스에서 부하 계산은 서버(GET /load)가 한다. 여기 계산은 Mock 전용이다 (가이드 §8).
 */

const WEEK_RE = /^\d{4}-\d{2}-\d{2}$/;
const clone = <T>(v: T): T => structuredClone(v);

export function findTask(id: number): Task {
  const task = mockDb().tasks.find((t) => t.id === id);
  if (!task) throw new ApiError(404, "작업을 찾을 수 없어요.");
  return task;
}

export function assertMonday(weekStart: string) {
  const d = new Date(`${weekStart}T00:00:00Z`);
  if (!WEEK_RE.test(weekStart) || Number.isNaN(d.getTime()) || d.getUTCDay() !== 1) {
    throw new ApiError(422, "week_start는 월요일 날짜여야 합니다.");
  }
}

/**
 * 작업 도토리 지급·회수 (open-decisions #5, data-model "도토리 지급 기준").
 * 완료가 되면 예상 분을 누적에 더하고 floor(누적/30)의 변화량만큼 지급, 완료가 풀리면 같은 방식으로 회수한다.
 * 부분 완료는 보상하지 않는다. Mock의 작업은 모두 승인된 계획에 있던 작업으로 보고, 지금 예상 분을 고정 분으로 쓴다.
 */
function applyTaskReward(task: Task, wasDone: boolean, causeEventId: number) {
  const isDone = task.status === "done";
  if (wasDone === isDone) return;
  const r = mockDb().rewards;
  const minutes = isDone ? task.est_minutes : -task.est_minutes;
  const before = Math.floor(r.taskMinutesTotal / MOCK_ACORN_MINUTES);
  r.taskMinutesTotal += minutes;
  const acorns = Math.floor(r.taskMinutesTotal / MOCK_ACORN_MINUTES) - before;
  r.balance += acorns;
  r.history.unshift({
    id: r.nextTxId++,
    reward_type: "task",
    target_id: task.id,
    cause_event_id: causeEventId,
    minutes_delta: minutes,
    acorn_delta: acorns,
    created_at: new Date().toISOString(),
  });
}

/** GET /rewards (초안 — 응답 형식은 프론트 제안, B1 합의 필요) */
export async function mockGetRewards(): Promise<RewardsOut> {
  await mockSleep(200, 400);
  const r = mockDb().rewards;
  // 서버(RewardsOut)와 같은 형식. cause_event_id는 보상을 일으킨 실행 기록이다.
  return clone({
    acorns: r.balance,
    task_minutes: r.taskMinutesTotal,
    carry_minutes: r.taskMinutesTotal % MOCK_ACORN_MINUTES,
    history: r.history,
  });
}

/** POST /rewards/feed (초안). 한 번에 1개, 없으면 409 */
export async function mockFeedPet(): Promise<FeedResult> {
  await mockSleep(150, 300);
  const r = mockDb().rewards;
  if (r.balance < 1) throw new ApiError(409, "도토리가 없어요.");
  r.balance -= 1;
  return { acorns: r.balance };
}

/** GET /goals */
export async function mockGetGoals(): Promise<Goal[]> {
  await mockSleep(200, 400);
  return clone(mockDb().goals);
}

/** PATCH /goals/{id} — 보낸 필드만 수정. 다른 필드·빈 제목은 422 (apps/api GoalUpdate) */
export async function mockUpdateGoal(id: number, patch: GoalUpdate): Promise<Goal> {
  await mockSleep(300, 600);
  const goal = mockDb().goals.find((g) => g.id === id);
  if (!goal) throw new ApiError(404, "목표를 찾을 수 없어요.");
  const allowed = ["title", "description", "completion_criteria"];
  if (Object.keys(patch).some((k) => !allowed.includes(k))) {
    throw new ApiError(422, "제목·설명·완료 기준만 수정할 수 있습니다.");
  }
  if (patch.title !== undefined && (patch.title === null || patch.title.length < 1 || patch.title.length > 200)) {
    throw new ApiError(422, "목표 제목은 1~200자로 적어 주세요.");
  }
  Object.assign(goal, patch);
  return clone(goal);
}

/** GET /goals/{id}/roadmap */
export async function mockGetRoadmap(goalId: number): Promise<Roadmap> {
  await mockSleep(300, 600);
  const db = mockDb();
  const goal = db.goals.find((g) => g.id === goalId);
  if (!goal) throw new ApiError(404, "목표를 찾을 수 없어요.");
  const goalTasks = db.tasks.filter((t) => t.goal_id === goalId);
  return clone({
    goal,
    milestones: db.milestones
      .filter((m) => m.goal_id === goalId)
      .sort((a, b) => a.month_index - b.month_index || a.id - b.id)
      .map((m) => ({ ...m, tasks: goalTasks.filter((t) => t.milestone_id === m.id) })),
    unassigned_tasks: goalTasks.filter((t) => t.milestone_id === null),
  });
}

/** GET /tasks?week_start=&status=&unassigned= */
export async function mockGetTasks(query: TaskQuery = {}): Promise<Task[]> {
  await mockSleep(300, 600);
  if (query.unassigned && query.week_start) {
    throw new ApiError(422, "unassigned와 week_start는 함께 보낼 수 없습니다.");
  }
  let tasks = mockDb().tasks;
  if (query.unassigned) {
    tasks = tasks.filter((t) => t.week_start === null);
  } else {
    const week = query.week_start ?? thisWeekStart();
    assertMonday(week);
    tasks = tasks.filter((t) => t.week_start === week);
  }
  if (query.status) tasks = tasks.filter((t) => t.status === query.status);
  return clone(tasks);
}

/** GET /tasks/{id} */
export async function mockGetTask(id: number): Promise<Task> {
  await mockSleep(200, 400);
  return clone(findTask(id));
}

/** POST /tasks/{id}/progress */
export async function mockPostProgress(id: number, req: ProgressRequest): Promise<ProgressResponse> {
  await mockSleep(300, 600);
  if (mockDb().failOnce.delete(id)) {
    throw new ApiError(0, "서버에 연결하지 못했어요. 네트워크를 확인해 주세요.");
  }
  return recordProgress(id, req);
}

/**
 * 실행 기록 저장 (지연 없음). Mock /chat도 이 함수로 기록한다.
 * 실제 서비스에서는 B2가 같은 POST /tasks/{id}/progress를 도구 호출로 부른다.
 */
export function recordProgress(id: number, req: ProgressRequest): ProgressResponse {
  const db = mockDb();
  const task = findTask(id);

  let percent: number;
  switch (req.status) {
    case "partial":
      if (!Number.isInteger(req.percent) || req.percent! < 1 || req.percent! > 99) {
        throw new ApiError(422, "partial은 1~99 사이의 정수 percent가 필요합니다.");
      }
      percent = req.percent!;
      break;
    case "done":
      percent = req.percent ?? 100;
      break;
    case "postponed":
    case "skipped":
      // 기존 진행률을 유지한다.
      percent = task.progress_percent;
      break;
    default:
      throw new ApiError(422, "지원하지 않는 status입니다.");
  }

  const before = { status: task.status, progress_percent: task.progress_percent, week_start: task.week_start };
  task.status = req.status;
  task.progress_percent = percent;
  // postpone은 주 배정을 비운다(미배정). 진행률과 이력은 보존한다.
  if (req.status === "postponed") task.week_start = null;

  const eventId = db.nextEventId++;
  db.events.push({
    id: eventId,
    task_id: id,
    status: req.status,
    percent,
    note: req.note ?? "",
    reason: req.reason ?? "",
    actual_minutes: req.actual_minutes ?? null,
    performed_on: req.performed_on ?? todaySeoul(),
    recorded_at: new Date().toISOString(),
    corrects_event_id: null,
    before,
  });
  applyTaskReward(task, before.status === "done", eventId);
  db.planVersion++;

  return { task: clone(task), event_id: eventId };
}

/** GET /tasks/{id}/progress (초안) */
export async function mockGetProgress(id: number): Promise<ProgressEvent[]> {
  await mockSleep(150, 300);
  findTask(id);
  return mockDb()
    .events.filter((e) => e.task_id === id)
    .map((e) => {
      const event: Partial<typeof e> = clone(e);
      delete event.before; // Mock 내부용 값은 응답에 넣지 않는다.
      return event as ProgressEvent;
    });
}

/**
 * POST /tasks/{id}/progress/{event_id}/undo (초안).
 * 현재 상태를 만든 최신 기록만 취소할 수 있다. 취소도 corrects_event_id가 있는 새 이벤트로 남긴다.
 */
export async function mockUndoProgress(id: number, eventId: number): Promise<ProgressResponse> {
  await mockSleep(300, 600);
  const db = mockDb();
  const task = findTask(id);
  const event = db.events.find((e) => e.id === eventId);
  if (!event || event.task_id !== id) throw new ApiError(404, "실행 기록을 찾을 수 없어요.");

  const latest = db.events.filter((e) => e.task_id === id).at(-1);
  if (latest?.id !== eventId) {
    throw new ApiError(409, "이후에 바뀐 기록이 있어 취소할 수 없어요. 현재 상태를 확인해 주세요.");
  }

  const before = { status: task.status, progress_percent: task.progress_percent, week_start: task.week_start };
  task.status = event.before.status;
  task.progress_percent = event.before.progress_percent;
  task.week_start = event.before.week_start;

  const undoId = db.nextEventId++;
  db.events.push({
    id: undoId,
    task_id: id,
    status: task.status,
    percent: task.progress_percent,
    note: "실행 취소",
    reason: "",
    actual_minutes: null,
    performed_on: event.performed_on,
    recorded_at: new Date().toISOString(),
    corrects_event_id: eventId,
    before,
  });
  applyTaskReward(task, before.status === "done", undoId);
  db.planVersion++;

  return { task: clone(task), event_id: undoId };
}

/**
 * 부하 수치 계산 (Mock 전용 — 실제로는 서버가 계산한다).
 * 남은 작업량 = 그 주에 배정된 todo·partial 작업의 남은 분. tasks를 넘기면 그 목록으로 계산한다(조정안 영향 미리 계산용).
 */
export function computeLoadFigures(week: string, tasks: Task[] = mockDb().tasks): LoadFigures {
  const remaining = tasks
    .filter((t) => t.week_start === week && (t.status === "todo" || t.status === "partial"))
    .reduce((sum, t) => sum + Math.round((t.est_minutes * (100 - t.progress_percent)) / 100), 0);

  const avail = mockDb().availability[week];
  if (!avail) {
    return {
      available_minutes: null,
      usable_minutes: null,
      remaining_minutes: remaining,
      overload_minutes: null,
      over_available_minutes: null,
      load_status: null,
      feasible: null,
    };
  }
  const usable = Math.floor(avail.minutes * (1 - MOCK_BUFFER_RATIO));
  const overload = Math.max(0, remaining - usable);
  const overAvailable = Math.max(0, remaining - avail.minutes);
  return {
    available_minutes: avail.minutes,
    usable_minutes: usable,
    remaining_minutes: remaining,
    overload_minutes: overload,
    over_available_minutes: overAvailable,
    load_status: overAvailable > 0 ? "needs_adjustment" : overload > 0 ? "using_buffer" : "within",
    // api-spec에 feasible 정의가 따로 없어, 가용 시간 안에 들어오는지로 둔다(using_buffer는 경고만).
    feasible: overAvailable === 0,
  };
}

/** GET /load?week_start= */
export async function mockGetLoad(weekStart?: string): Promise<Load> {
  await mockSleep(300, 600);
  const week = weekStart ?? thisWeekStart();
  assertMonday(week);
  const avail = mockDb().availability[week];
  return {
    ...computeLoadFigures(week),
    availability_source: avail?.source ?? null,
    availability_confirmed: avail?.confirmed ?? null,
  };
}

/**
 * 가용 시간 기록 (PUT /availability의 Mock). 채팅에서 "이번 주 4시간밖에 없어"라고 하면
 * B2가 조정안보다 먼저 바로 저장한다 (api-spec 승인 경계). 계획 버전이 오른다.
 */
export function recordAvailability(week: string, minutes: number, source: "user" | "chat") {
  const db = mockDb();
  db.availabilityUndo[week] = { before: db.availability[week] };
  db.availability[week] = { minutes, source, confirmed: true };
  db.planVersion++;
}

/** PUT /availability */
export async function mockPutAvailability(req: AvailabilityRequest): Promise<Availability> {
  await mockSleep(200, 400);
  const week = req.week_start ?? thisWeekStart();
  assertMonday(week);
  if (!Number.isInteger(req.available_minutes) || req.available_minutes < 0) {
    throw new ApiError(422, "가용 시간은 0 이상의 분이어야 합니다.");
  }
  recordAvailability(week, req.available_minutes, req.source);
  return { week_start: week, available_minutes: req.available_minutes, source: req.source, confirmed: true };
}
