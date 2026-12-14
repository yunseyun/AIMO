import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import { SUPABASE_ANON_KEY, SUPABASE_URL } from "@/lib/config";

let client: SupabaseClient | null = null;

/**
 * 브라우저용 Supabase 클라이언트 (로그인 전용). 세션은 브라우저 저장소에 두고 토큰은 자동으로 갱신한다.
 * 데이터는 supabase.from()으로 읽지 않는다 — 테이블 직접 조회는 빈 결과가 나온다 (백엔드 안내).
 */
export function supabase(): SupabaseClient {
  if (!SUPABASE_URL || !SUPABASE_ANON_KEY) {
    throw new Error("NEXT_PUBLIC_SUPABASE_URL과 NEXT_PUBLIC_SUPABASE_ANON_KEY를 .env.local에 넣어 주세요.");
  }
  client ??= createClient(SUPABASE_URL, SUPABASE_ANON_KEY, {
    auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: false },
  });
  return client;
}

/** API 요청에 붙일 액세스 토큰. 로그인하지 않았으면 null */
export async function getAccessToken(): Promise<string | null> {
  const { data } = await supabase().auth.getSession();
  return data.session?.access_token ?? null;
}
