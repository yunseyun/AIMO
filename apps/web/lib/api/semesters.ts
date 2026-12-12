import { USE_MOCK } from "@/lib/config";
import { apiFetch } from "@/lib/api/client";
import { mockGetCurrentSemester } from "@/mocks/semesters";
import type { Semester } from "@/types/api";

/** GET /semesters/current — 현재 학기 (종료일이 오늘 이후인 학기 중 가장 먼저 시작하는 학기). 없으면 404 */
export function getCurrentSemester(): Promise<Semester> {
  if (USE_MOCK) return mockGetCurrentSemester();
  return apiFetch<Semester>("/semesters/current");
}
