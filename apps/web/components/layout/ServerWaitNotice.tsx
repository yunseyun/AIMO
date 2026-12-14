"use client";

import { useEffect, useState } from "react";
import { useIsFetching } from "@tanstack/react-query";
import { LoaderCircle } from "lucide-react";
import { AUTH_REQUIRED } from "@/lib/config";

/** 조회가 이만큼 이어지면 안내를 띄운다 */
const SLOW_MS = 5000;

/**
 * 서버 응답이 늦을 때 한 줄 안내 (실제 서버 모드만).
 * 무료 Render 서버는 한동안 쓰지 않으면 잠들어서 첫 요청이 30~50초 걸린다. 고장으로 오해하지 않게 알려 준다.
 * 채팅 전송(AI 답변)은 원래 오래 걸릴 수 있어 조회(query)만 본다.
 */
export function ServerWaitNotice() {
  const fetching = useIsFetching() > 0;
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    if (!AUTH_REQUIRED || !fetching) return;
    const timer = setTimeout(() => setSlow(true), SLOW_MS);
    return () => {
      clearTimeout(timer);
      setSlow(false);
    };
  }, [fetching]);

  if (!slow) return null;
  return (
    <p
      role="status"
      className="fixed left-1/2 top-3 z-40 flex max-w-[calc(100%-32px)] -translate-x-1/2 items-center gap-2 rounded-full border border-lav bg-card px-4 py-2 text-[13px] text-violet-deep shadow-[0_4px_14px_rgba(124,92,224,.15)]"
    >
      <LoaderCircle size={16} strokeWidth={2} aria-hidden="true" className="flex-none animate-spin" />
      서버 응답을 기다리는 중이에요. 오래 쉬었다면 깨어나는 데 30초쯤 걸려요.
    </p>
  );
}
