/** FastAPI 주소. 예: http://localhost:8000 */
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/**
 * Mock 사용 여부. 백엔드가 준비되기 전까지 기본값은 Mock이다.
 * 실제 서버에 붙이려면 .env.local에 NEXT_PUBLIC_API_MOCK=false 를 둔다.
 */
export const USE_MOCK = process.env.NEXT_PUBLIC_API_MOCK !== "false";

/**
 * Supabase 로그인 (로그인에만 쓴다. 데이터는 항상 백엔드 API로 받는다 — supabase.from()으로 테이블을 직접 읽지 않는다).
 * 주소 끝에 /rest/v1/ 이 붙어 있어도 프로젝트 주소만 남긴다.
 */
export const SUPABASE_URL = (process.env.NEXT_PUBLIC_SUPABASE_URL ?? "").replace(/\/rest\/v1\/?$/, "").replace(/\/+$/, "");
export const SUPABASE_ANON_KEY = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY ?? "";

/** 실제 서버를 쓸 때만 로그인이 필요하다. Mock 모드는 로그인 없이 화면을 개발한다. */
export const AUTH_REQUIRED = !USE_MOCK;
