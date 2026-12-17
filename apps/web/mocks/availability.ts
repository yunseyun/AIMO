import { ApiError } from "@/lib/api/client";
import { mockDb, mockSleep } from "@/mocks/db";
import { assertMonday } from "@/mocks/tasks";
import type { Availability, AvailabilityPattern } from "@/types/api";

/* 가용 시간 확정·취소·기본값 Mock (apps/api planning_service). 저장은 mocks/tasks.ts recordAvailability */

let pattern: AvailabilityPattern | null = null;

const out = (week_start: string): Availability => {
  const row = mockDb().availability[week_start];
  return {
    week_start,
    available_minutes: row?.minutes ?? null,
    source: row?.source ?? null,
    confirmed: row?.confirmed ?? null,
  };
};

export async function mockConfirmAvailability(week: string): Promise<Availability> {
  await mockSleep(200, 400);
  assertMonday(week);
  const row = mockDb().availability[week];
  if (!row) throw new ApiError(409, "확인할 가용 시간이 없습니다. 이번 주 가용 시간을 입력해 주세요.");
  mockDb().availabilityUndo[week] = { before: { ...row } };
  row.confirmed = true;
  return out(week);
}

export async function mockUndoAvailability(week: string): Promise<Availability> {
  await mockSleep(200, 400);
  assertMonday(week);
  const db = mockDb();
  const last = db.availabilityUndo[week];
  if (!last) throw new ApiError(409, "되돌릴 가용 시간 변경이 없습니다.");
  if (last.before) db.availability[week] = last.before;
  else delete db.availability[week];
  delete db.availabilityUndo[week];
  db.planVersion++;
  return out(week);
}

export async function mockGetPattern(): Promise<AvailabilityPattern | null> {
  await mockSleep(150, 300);
  return pattern && { ...pattern };
}

export async function mockPutPattern(next: AvailabilityPattern): Promise<AvailabilityPattern> {
  await mockSleep(200, 400);
  pattern = { ...next };
  return { ...pattern };
}
