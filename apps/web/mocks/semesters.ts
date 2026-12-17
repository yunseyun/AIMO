import { ApiError } from "@/lib/api/client";
import { addDays } from "@/lib/week";
import { mockDb, mockSleep } from "@/mocks/db";
import type { Semester, SemesterChanges } from "@/types/api";

/** GET /semesters/current. 학기가 없으면 백엔드와 같은 404 문구 */
export async function mockGetCurrentSemester(): Promise<Semester> {
  await mockSleep(150, 300);
  const semester = mockDb().semester;
  if (!semester) throw new ApiError(404, "설정된 학기가 없습니다.");
  return structuredClone(semester);
}

/** PATCH /semesters/{id}. 남은 작업의 주가 새 기간을 벗어나면 저장하지 않는다 */
export async function mockUpdateSemester(id: number, changes: SemesterChanges): Promise<Semester> {
  await mockSleep(200, 400);
  const db = mockDb();
  if (db.semester?.id !== id) throw new ApiError(404, "학기를 찾을 수 없습니다.");
  const next = { ...db.semester, ...changes };
  if (next.end_date < next.start_date) throw new ApiError(422, "종료일은 시작일과 같거나 늦어야 합니다.");
  const outside = db.tasks.some(
    (t) =>
      t.week_start !== null &&
      (t.status === "todo" || t.status === "partial") &&
      (t.week_start > next.end_date || addDays(t.week_start, 6) < next.start_date),
  );
  if (outside) throw new ApiError(409, "학기 범위를 벗어나는 계획이 있어요. 먼저 조정해 주세요.");
  db.semester = next;
  return structuredClone(next);
}
