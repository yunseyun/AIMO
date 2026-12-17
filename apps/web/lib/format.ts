/**
 * 분 → "3시간 20분", "45분", "1시간". 음수는 0으로 본다.
 * compact: 좁은 표에서 줄바꿈되지 않게 공백 없이 "3시간20분" (가이드 §4.4 패널 모드)
 */
export function formatMinutes(minutes: number, { compact = false }: { compact?: boolean } = {}): string {
  const m = Math.max(0, Math.round(minutes));
  const h = Math.floor(m / 60);
  const rest = m % 60;
  if (h === 0) return `${rest}분`;
  if (rest === 0) return `${h}시간`;
  return compact ? `${h}시간${rest}분` : `${h}시간 ${rest}분`;
}

/** "2026-12-14" → "12월 14일" */
export function formatMonthDay(date: string): string {
  const [, m, d] = date.split("-").map(Number);
  return `${m}월 ${d}일`;
}

const DATE_TIME = new Intl.DateTimeFormat("ko-KR", {
  timeZone: "Asia/Seoul",
  month: "long",
  day: "numeric",
  hour: "numeric",
  minute: "2-digit",
});

/** 서버 시각(UTC) → 한국 시간 "12월 17일 오후 8:15" */
export function formatDateTime(iso: string): string {
  return DATE_TIME.format(new Date(iso));
}

/** "2026-12-21" → "2026.12.21" (연도까지 확인해야 하는 곳) */
export function formatFullDate(date: string): string {
  return date.replaceAll("-", ".");
}
