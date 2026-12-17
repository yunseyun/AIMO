import { USE_MOCK } from "@/lib/config";
import { apiFetch, ApiError } from "@/lib/api/client";
import { mockConfirmAvailability, mockGetPattern, mockPutPattern, mockUndoAvailability } from "@/mocks/availability";
import { mockPutAvailability } from "@/mocks/tasks";
import type { Availability, AvailabilityPattern, AvailabilityRequest } from "@/types/api";

/** PUT /availability — 그 주의 가용 시간 저장 (사용자가 말한 사실이라 승인 없이 바로 기록) */
export function putAvailability(req: AvailabilityRequest): Promise<Availability> {
  if (USE_MOCK) return mockPutAvailability(req);
  return apiFetch<Availability>("/availability", { method: "PUT", body: JSON.stringify(req) });
}

/** POST /availability/{week}/confirm — 지난주 값·기본값으로 제안된 시간을 그대로 확정 */
export function confirmAvailability(week: string): Promise<Availability> {
  if (USE_MOCK) return mockConfirmAvailability(week);
  return apiFetch<Availability>(`/availability/${week}/confirm`, { method: "POST", body: "{}" });
}

/** POST /availability/{week}/undo — 마지막 변경 취소. 취소할 것이 없으면 409 */
export function undoAvailability(week: string): Promise<Availability> {
  if (USE_MOCK) return mockUndoAvailability(week);
  return apiFetch<Availability>(`/availability/${week}/undo`, { method: "POST", body: "{}" });
}

/** GET /availability-pattern — 하루 기본 가용 시간. 아직 없으면(404) null */
export async function getAvailabilityPattern(): Promise<AvailabilityPattern | null> {
  if (USE_MOCK) return mockGetPattern();
  try {
    return await apiFetch<AvailabilityPattern>("/availability-pattern");
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
}

/** PUT /availability-pattern — 이미 정한 주의 값은 바뀌지 않는다 */
export function putAvailabilityPattern(pattern: AvailabilityPattern): Promise<AvailabilityPattern> {
  if (USE_MOCK) return mockPutPattern(pattern);
  return apiFetch<AvailabilityPattern>("/availability-pattern", { method: "PUT", body: JSON.stringify(pattern) });
}
