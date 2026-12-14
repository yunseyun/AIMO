"use client";

import { useEffect, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { AUTH_REQUIRED } from "@/lib/config";
import { supabase } from "@/lib/supabase";

/**
 * 앱 화면 입구. 실제 서버 모드에서는 로그인한 사람만 들여보내고, 아니면 /login으로 보낸다.
 * - 로그인 사용자가 바뀌거나 로그아웃하면 서버 데이터 캐시(대화 포함)를 비운다. 다른 사람 데이터가 남지 않게.
 * - Mock 모드는 로그인 없이 그대로 보여준다.
 */
export function AuthGate({ children }: { children: ReactNode }) {
  if (!AUTH_REQUIRED) return children;
  return <RequireSession>{children}</RequireSession>;
}

function RequireSession({ children }: { children: ReactNode }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [signedIn, setSignedIn] = useState<boolean | null>(null);

  useEffect(() => {
    let userId: string | null = null;
    const { data } = supabase().auth.onAuthStateChange((_event, session) => {
      const next = session?.user.id ?? null;
      if (next !== userId) {
        queryClient.clear();
        userId = next;
      }
      setSignedIn(Boolean(session));
      if (!session) router.replace("/login");
    });
    return () => data.subscription.unsubscribe();
  }, [router, queryClient]);

  if (!signedIn) {
    return (
      <div className="grid h-dvh place-items-center" role="status" aria-label="로그인 정보를 확인하는 중">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src="/aimo/pet/sleep.png" alt="" className="w-[72px] animate-pulse" />
      </div>
    );
  }
  return children;
}
