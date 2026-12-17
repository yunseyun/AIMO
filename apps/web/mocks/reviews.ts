import { ApiError } from "@/lib/api/client";
import { addDays, mondayOf, todaySeoul } from "@/lib/week";
import { mockDb, mockSleep } from "@/mocks/db";
import { mockSemesters } from "@/mocks/semesters";
import { assertMonday } from "@/mocks/tasks";
import type { ReviewMetrics, SemesterReview, WeeklyReview } from "@/types/api";

/* 주간 회고 Mock (apps/api review_service). 만든 시점의 수치로 고정한다. */

const reviews = new Map<string, WeeklyReview>();

/** 작업마다 그 주 마지막 기록의 상태로 센다. 취소해서 todo가 된 작업은 세지 않는다 */
function countWeek(week: string) {
  const db = mockDb();
  const latest = new Map(
    db.events.filter((e) => e.performed_on >= week && e.performed_on <= addDays(week, 6)).map((e) => [e.task_id, e]),
  );
  const counted = [...latest.values()].filter((e) => e.status !== "todo").sort((a, b) => a.task_id - b.task_id);
  const count = (status: string) => counted.filter((e) => e.status === status).length;
  const metrics: ReviewMetrics = {
    completed_task_count: count("done"),
    partial_task_count: count("partial"),
    postponed_task_count: count("postponed"),
    skipped_task_count: count("skipped"),
    completed_est_minutes: counted
      .filter((e) => e.status === "done")
      .reduce((sum, e) => sum + (db.tasks.find((t) => t.id === e.task_id)?.est_minutes ?? 0), 0),
  };
  return { metrics, references: counted.map((e) => ({ task_id: e.task_id, event_id: e.id })) };
}

export async function mockGetReview(week: string): Promise<WeeklyReview | null> {
  await mockSleep(200, 400);
  assertMonday(week);
  return structuredClone(reviews.get(week) ?? null);
}

export async function mockCreateReview(week: string): Promise<WeeklyReview> {
  await mockSleep(400, 700);
  assertMonday(week);
  const existing = reviews.get(week);
  if (existing) return structuredClone(existing);

  const db = mockDb();
  const week_end = addDays(week, 6);
  const { metrics, references } = countWeek(week);
  const review: WeeklyReview = {
    id: reviews.size + 1,
    period: { week_start: week, week_end },
    metrics,
    narrative: references.length ? null : "이번 주에는 판단할 실행 기록이 부족해요.",
    references,
  };
  reviews.set(week, review);
  db.rewards.balance += 3;
  db.rewards.history.unshift({
    id: db.rewards.nextTxId++,
    reward_type: "weekly_review",
    target_id: review.id,
    cause_event_id: null,
    minutes_delta: 0,
    acorn_delta: 3,
    created_at: new Date().toISOString(),
  });
  return structuredClone(review);
}

/** 지난 주들의 예시 기록: [완료, 일부 진행, 미룸, 건너뜀, 완료한 예상 분]. 이번 주는 실제 Mock 기록으로 센다 */
const PAST_WEEKS: Record<number, number[][]> = {
  2: [
    [1, 0, 0, 0, 60], [2, 0, 1, 0, 150], [2, 1, 0, 0, 180], [3, 0, 0, 0, 240], [1, 1, 1, 0, 90],
    [0, 0, 2, 0, 0], [0, 0, 0, 0, 0], [2, 0, 0, 1, 120], [3, 1, 0, 0, 270], [4, 0, 0, 0, 330],
    [2, 1, 1, 0, 150], [3, 0, 0, 0, 210], [2, 0, 1, 1, 180], [3, 0, 1, 0, 285], [2, 0, 0, 0, 160],
  ],
  1: [
    [1, 0, 0, 0, 45], [1, 0, 0, 0, 60], [2, 0, 0, 0, 120], [2, 1, 0, 0, 150], [1, 0, 1, 0, 60],
    [2, 0, 0, 0, 180], [0, 0, 1, 1, 0], [0, 0, 0, 0, 0], [1, 0, 0, 0, 90], [2, 0, 0, 0, 120],
    [2, 1, 0, 0, 150], [1, 0, 0, 0, 60], [3, 0, 0, 0, 240], [2, 0, 1, 0, 150], [1, 0, 0, 0, 60],
  ],
};

/** GET /reviews/semester?semester_id= */
export async function mockGetSemesterReview(semesterId: number): Promise<SemesterReview> {
  await mockSleep(250, 450);
  const db = mockDb();
  const semester = mockSemesters().find((s) => s.id === semesterId);
  if (!semester) throw new ApiError(404, "학기를 찾을 수 없습니다.");

  const today = todaySeoul();
  const until = today < semester.end_date ? today : semester.end_date;
  const counted_until = until < semester.start_date ? null : until;
  // 목표가 없는 시나리오에는 지난 기록도 없다
  const past = db.goals.length > 0 ? (PAST_WEEKS[semesterId] ?? []) : [];
  const thisWeek = countWeek(db.weekStart);
  const weekly: SemesterReview["weekly"] = [];
  if (counted_until) {
    for (let week = mondayOf(semester.start_date); week <= counted_until; week = addDays(week, 7)) {
      const [done = 0, partial = 0, postponed = 0, skipped = 0, minutes = 0] = past[weekly.length] ?? [];
      const example: ReviewMetrics = {
        completed_task_count: done,
        partial_task_count: partial,
        postponed_task_count: postponed,
        skipped_task_count: skipped,
        completed_est_minutes: minutes,
      };
      weekly.push({ week_start: week, metrics: week === db.weekStart ? thisWeek.metrics : example });
    }
  }
  // 서버는 작업별 최신 기록으로 합계를 세지만, 예시 기록은 주마다 다른 작업이라고 보고 더한다
  const sum = (key: keyof ReviewMetrics) => weekly.reduce((n, w) => n + w.metrics[key], 0);
  const goals = db.goals.filter((g) => g.semester_id === semesterId);
  const milestones = db.milestones.filter((m) => goals.some((g) => g.id === m.goal_id));
  const count = (xs: { status: string }[]) => ({ total: xs.length, completed: xs.filter((x) => x.status === "done").length });
  return structuredClone({
    semester,
    counted_until,
    metrics: {
      completed_task_count: sum("completed_task_count"),
      partial_task_count: sum("partial_task_count"),
      postponed_task_count: sum("postponed_task_count"),
      skipped_task_count: sum("skipped_task_count"),
      completed_est_minutes: sum("completed_est_minutes"),
    },
    goals: semesterId === 1 ? { total: 2, completed: 1 } : count(goals),
    milestones: semesterId === 1 ? { total: 5, completed: 4 } : count(milestones),
    weekly,
    references: semesterId === 1 ? [] : thisWeek.references,
  });
}
