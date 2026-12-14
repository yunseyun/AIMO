import { apiFetch } from "@/lib/api/client";

/** POST /dev/seed 결과 (apps/api SeedResult) */
export interface SeedResult {
  week_start: string;
  semester_id: number;
  goal_id: number;
  task_ids: Record<string, number>;
  memory_id: number;
}

/**
 * POST /dev/seed — 개발·시연용. 로그인한 사람 계정의 데이터를 지우고 고정 시나리오(학기·목표·단계·이번 주 작업·가용 시간)로 다시 만든다.
 * 서버에서 ENABLE_DEV_ROUTES=true일 때만 있다(아니면 404). 가이드 §3 "시연 데이터로 둘러보기".
 */
export function seedDemoData(): Promise<SeedResult> {
  return apiFetch<SeedResult>("/dev/seed", { method: "POST", body: "{}" });
}
