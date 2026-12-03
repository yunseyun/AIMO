/*
 * 주 기준 날짜 도우미 (api-spec "주 기준": week_start는 해당 주의 월요일, 한국 시간 기준).
 * 렌더링 중에 호출하지 않는다(Next.js 프리렌더에서 현재 시각 사용 금지). 이벤트·쿼리 함수 안에서만 쓴다.
 */

const SEOUL_OFFSET_MS = 9 * 60 * 60 * 1000;

/** 한국 시간 기준 오늘 날짜 YYYY-MM-DD */
export function todaySeoul(now: number = Date.now()): string {
  return new Date(now + SEOUL_OFFSET_MS).toISOString().slice(0, 10);
}

/** 한국 시간 기준 이번 주 월요일 YYYY-MM-DD */
export function thisWeekStart(now: number = Date.now()): string {
  const d = new Date(now + SEOUL_OFFSET_MS);
  const daysSinceMonday = (d.getUTCDay() + 6) % 7;
  d.setUTCDate(d.getUTCDate() - daysSinceMonday);
  return d.toISOString().slice(0, 10);
}
