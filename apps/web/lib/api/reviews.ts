import { USE_MOCK } from "@/lib/config";
import { apiFetch, ApiError } from "@/lib/api/client";
import { mockCreateReview, mockGetReview, mockGetSemesterReview } from "@/mocks/reviews";
import type { SemesterReview, WeeklyReview } from "@/types/api";

/** GET /reviews/weekly?week= — 그 주 회고. 아직 만들지 않았으면(404) null */
export async function getWeeklyReview(week: string): Promise<WeeklyReview | null> {
  if (USE_MOCK) return mockGetReview(week);
  try {
    return await apiFetch<WeeklyReview>(`/reviews/weekly?week=${week}`);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
}

/** POST /reviews/weekly — 그 주 기록을 집계해 회고를 만든다. 이미 있으면 기존 회고를 돌려준다 */
export function createWeeklyReview(week: string): Promise<WeeklyReview> {
  if (USE_MOCK) return mockCreateReview(week);
  return apiFetch<WeeklyReview>("/reviews/weekly", { method: "POST", body: JSON.stringify({ week_start: week }) });
}

/** GET /reviews/semester?semester_id= — 학기 리포트 수치. 기록이 쌓이면 값이 바뀐다 */
export function getSemesterReview(semesterId: number): Promise<SemesterReview> {
  if (USE_MOCK) return mockGetSemesterReview(semesterId);
  return apiFetch<SemesterReview>(`/reviews/semester?semester_id=${semesterId}`);
}
