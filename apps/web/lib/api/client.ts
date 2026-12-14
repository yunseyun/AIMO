import { API_URL } from "@/lib/config";
import type { ApiErrorBody } from "@/types/api";

/** 서버가 돌려준 오류. status로 401·404·409·422를 구분해 화면에서 처리한다. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly detail: string,
  ) {
    super(detail);
    this.name = "ApiError";
  }
}

const FALLBACK_DETAIL = "요청을 처리하지 못했어요. 잠시 뒤 다시 시도해 주세요.";

/**
 * FastAPI 호출 공통 함수. JSON을 주고받고, 오류는 ApiError로 던진다.
 * TODO: Supabase 로그인 연동 후 Authorization: Bearer <JWT> 헤더를 붙인다.
 */
export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
        ...init.headers,
      },
    });
  } catch {
    throw new ApiError(0, "서버에 연결하지 못했어요. 네트워크를 확인해 주세요.");
  }

  if (!res.ok) {
    let detail = FALLBACK_DETAIL;
    try {
      const body = (await res.json()) as Partial<ApiErrorBody>;
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      // 본문이 JSON이 아니면 기본 문구를 쓴다.
    }
    throw new ApiError(res.status, detail);
  }

  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}
