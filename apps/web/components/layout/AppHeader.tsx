"use client";

import { useState } from "react";
import { LogOut } from "lucide-react";
import { AcornIcon } from "@/components/common/icons";
import { AUTH_REQUIRED } from "@/lib/config";
import { cn } from "@/lib/cn";
import { supabase } from "@/lib/supabase";

interface AppHeaderProps {
  /** 예: "2026년 2학기 · 3주 차". 서버의 현재 학기에서 만든다. 없으면 표시하지 않는다. */
  semesterLabel?: string;
  /** 도토리 잔액(GET /rewards). 없으면 배지를 표시하지 않는다. */
  acornBalance?: number;
}

/** 헤더: 글자 로고 · 태그라인 · 학기 · 도토리 · 로그아웃(실제 서버 모드) (AIMO_frontend_guide.md §2.1) */
export function AppHeader({ semesterLabel, acornBalance }: AppHeaderProps) {
  // 도토리가 늘었을 때만 배지를 한 번 튀게 한다(처음 불러올 때·회수될 때는 그대로).
  const [prevBalance, setPrevBalance] = useState(acornBalance);
  const [popCount, setPopCount] = useState(0);
  if (acornBalance !== prevBalance) {
    setPrevBalance(acornBalance);
    if (prevBalance !== undefined && acornBalance !== undefined && acornBalance > prevBalance) {
      setPopCount((n) => n + 1);
    }
  }

  return (
    <header className="flex items-center gap-3 px-3 pt-3 desk:px-4 desk:pt-4">
      {/* 로고 이미지는 크기 변경이 없어 일반 img로 둔다. 접근성 텍스트 "AIMO" 필수 (§7.1) */}
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/aimo/brand/wordmark.png" alt="AIMO" className="h-7 w-auto" />
      <p className="hidden text-[13px] text-muted desk:block">Aim it. AIMO does the rest.</p>

      <div className="ml-auto flex items-center gap-3">
        {semesterLabel ? (
          <span className="tabular hidden text-[13px] text-muted desk:inline">{semesterLabel}</span>
        ) : null}
        {acornBalance !== undefined ? (
          <span
            key={popCount}
            role="status"
            title="지금까지 모은 도토리"
            className={cn(
              "tabular inline-flex items-center gap-1.5 rounded-full bg-cream py-1.5 pl-2.5 pr-3 text-[13.5px] font-bold text-acorn-deep",
              popCount > 0 && "animate-acorn-pop",
            )}
          >
            <AcornIcon />
            <span>
              <span className="sr-only">모은 </span>도토리 {acornBalance}
              <span className="sr-only">개</span>
            </span>
          </span>
        ) : null}
        {AUTH_REQUIRED ? (
          <button
            type="button"
            // 로그아웃하면 AuthGate가 캐시를 비우고 로그인 화면으로 보낸다
            onClick={() => void supabase().auth.signOut()}
            className="inline-flex items-center gap-1 rounded-full px-2 py-1.5 text-[13px] text-muted hover:bg-milk hover:text-ink"
          >
            <LogOut size={16} strokeWidth={1.8} aria-hidden="true" />
            <span className="hidden desk:inline">로그아웃</span>
            <span className="sr-only desk:hidden">로그아웃</span>
          </button>
        ) : null}
      </div>
    </header>
  );
}
