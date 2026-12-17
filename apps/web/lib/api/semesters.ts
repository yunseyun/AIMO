import { USE_MOCK } from "@/lib/config";
import { apiFetch } from "@/lib/api/client";
import { mockGetCurrentSemester, mockGetSemesters, mockUpdateSemester } from "@/mocks/semesters";
import type { Semester, SemesterChanges } from "@/types/api";

/** GET /semesters/current — 현재 학기 (종료일이 오늘 이후인 학기 중 가장 먼저 시작하는 학기). 없으면 404 */
export function getCurrentSemester(): Promise<Semester> {
  if (USE_MOCK) return mockGetCurrentSemester();
  return apiFetch<Semester>("/semesters/current");
}

/** GET /semesters — 내 학기 목록 (끝난 학기 포함, 시작일 최신순). 없으면 [] */
export function getSemesters(): Promise<Semester[]> {
  if (USE_MOCK) return mockGetSemesters();
  return apiFetch<Semester[]>("/semesters");
}

/** PATCH /semesters/{id} — 바꾼 값만. 다른 학기와 겹치거나 남은 작업이 기간을 벗어나면 409 */
export function updateSemester(id: number, changes: SemesterChanges): Promise<Semester> {
  if (USE_MOCK) return mockUpdateSemester(id, changes);
  return apiFetch<Semester>(`/semesters/${id}`, { method: "PATCH", body: JSON.stringify(changes) });
}
