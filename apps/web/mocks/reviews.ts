import { addDays } from "@/lib/week";
import { mockDb, mockSleep } from "@/mocks/db";
import { assertMonday } from "@/mocks/tasks";
import type { WeeklyReview } from "@/types/api";

/* 주간 회고 Mock (apps/api review_service). 만든 시점의 수치로 고정한다. */

const reviews = new Map<string, WeeklyReview>();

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
  // 작업마다 그 주 마지막 기록의 상태로 센다. 취소해서 todo가 된 작업은 세지 않는다.
  const latest = new Map(
    db.events.filter((e) => e.performed_on >= week && e.performed_on <= week_end).map((e) => [e.task_id, e]),
  );
  const counted = [...latest.values()].filter((e) => e.status !== "todo").sort((a, b) => a.task_id - b.task_id);
  const count = (status: string) => counted.filter((e) => e.status === status).length;
  const review: WeeklyReview = {
    id: reviews.size + 1,
    period: { week_start: week, week_end },
    metrics: {
      completed_task_count: count("done"),
      partial_task_count: count("partial"),
      postponed_task_count: count("postponed"),
      skipped_task_count: count("skipped"),
      completed_est_minutes: counted
        .filter((e) => e.status === "done")
        .reduce((sum, e) => sum + (db.tasks.find((t) => t.id === e.task_id)?.est_minutes ?? 0), 0),
    },
    narrative: counted.length ? null : "이번 주에는 판단할 실행 기록이 부족해요.",
    references: counted.map((e) => ({ task_id: e.task_id, event_id: e.id })),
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
