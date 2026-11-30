/** FastAPI 주소. 예: http://localhost:8000 */
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/**
 * Mock 사용 여부. 백엔드가 준비되기 전까지 기본값은 Mock이다.
 * 실제 서버에 붙이려면 .env.local에 NEXT_PUBLIC_API_MOCK=false 를 둔다.
 */
export const USE_MOCK = process.env.NEXT_PUBLIC_API_MOCK !== "false";
