import { ApiError } from "@/lib/api/client";
import { mockDb, mockSleep } from "@/mocks/db";
import type { Semester } from "@/types/api";

/** GET /semesters/current. 학기가 없으면 백엔드와 같은 404 문구 */
export async function mockGetCurrentSemester(): Promise<Semester> {
  await mockSleep(150, 300);
  const semester = mockDb().semester;
  if (!semester) throw new ApiError(404, "설정된 학기가 없습니다.");
  return structuredClone(semester);
}
