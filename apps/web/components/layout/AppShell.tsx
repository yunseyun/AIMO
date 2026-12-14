"use client";

import { useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { PanelRight, X } from "lucide-react";
import { AppHeader } from "@/components/layout/AppHeader";
import { AppTabs } from "@/components/layout/AppTabs";
import { ServerWaitNotice } from "@/components/layout/ServerWaitNotice";
import { ChatPanel } from "@/components/chat/ChatPanel";
import { WeeklyRail } from "@/components/rail/WeeklyRail";
import { tabLabel, viewFromPathname, type AppView, type PanelView } from "@/lib/navigation";
import { cn } from "@/lib/cn";
import { getCurrentSemester } from "@/lib/api/semesters";
import { getRewards } from "@/lib/api/tasks";
import { semesterWeek, thisWeekStart } from "@/lib/week";
import { queryKeys } from "@/lib/query-keys";
import { useUiStore } from "@/stores/ui-store";

/**
 * 앱 공통 틀: 헤더 · 탭 · stage(채팅/레일/패널). 다람쥐 길은 채팅 머리줄 안에 있다.
 * 채팅은 탭이 바뀌어도 언마운트되지 않아 대화가 끊기지 않는다.
 *
 * - home 모드(/chat): 채팅(나머지 폭) + 이번 주 계획 레일(310px)
 * - panel 모드(그 외 탭): 채팅 360px + 기능 패널(나머지 폭). 레일은 오른쪽으로 빠진다.
 * - 모바일(860px 미만): 레일 숨김, 패널이 채팅 위를 전체 폭으로 덮는다.
 * (AIMO_frontend_guide.md §2.1, §2.2)
 */
export function AppShell({ children }: { children: ReactNode }) {
  const view = viewFromPathname(usePathname());
  const isPanel = view !== "chat";
  const railOpen = useUiStore((s) => s.railOpen);
  // 헤더 도토리 배지. 완료 기록·채팅 후 rewards 캐시가 무효화되면 함께 갱신된다.
  const rewards = useQuery({ queryKey: queryKeys.rewards, queryFn: getRewards });
  // 헤더 학기 표시 "2026년 2학기 · 15주 차". 오늘 날짜는 렌더링 중에 읽지 않도록 조회할 때 계산한다.
  // 학기가 없으면(404) 표시하지 않는다. 학기 설정은 시작 페이지·설정 단계에서 다룬다.
  const semester = useQuery({
    queryKey: queryKeys.semester,
    queryFn: async () => {
      const s = await getCurrentSemester();
      const week = semesterWeek(s.start_date, thisWeekStart());
      return `${s.name} · ${week >= 1 ? `${week}주 차` : "개강 전"}`;
    },
    retry: (count, err) => (err as { status?: number }).status !== 404 && count < 2,
  });

  // home으로 돌아갈 때 패널이 빠져나가는 동안 마지막 내용을 계속 보여준다.
  const [shownPanel, setShownPanel] = useState<{ view: PanelView; node: ReactNode } | null>(null);
  if (isPanel && shownPanel?.view !== view) {
    setShownPanel({ view, node: children });
  }
  const panelView: AppView | undefined = isPanel ? view : shownPanel?.view;
  // 현재 라우트의 페이지(children)는 항상 트리에 둔다. /chat 페이지는 빈 내용이다.
  const panelContent = isPanel ? (
    children
  ) : (
    <>
      {children}
      {shownPanel?.node}
    </>
  );

  const showRail = !isPanel && railOpen;

  return (
    <div className="flex h-dvh flex-col">
      <AppHeader semesterLabel={semester.data} acornBalance={rewards.data?.balance} />
      <AppTabs />
      <ServerWaitNotice />

      <main className="relative min-h-0 flex-1 overflow-x-clip px-3 py-3 desk:px-4 desk:py-4">
        <div className="relative h-full">
          {/* 채팅 */}
          <section
            aria-label="아이모와 대화"
            className={cn(
              "h-full w-full transition-[width] duration-[620ms] ease-aimo",
              isPanel
                ? "desk:w-[var(--chat-narrow-width)]"
                : showRail
                  ? "desk:w-[calc(100%-var(--rail-width)-var(--stage-gap))]"
                  : "desk:w-full",
            )}
          >
            <ChatPanel view={view} />
          </section>

          {/* 이번 주 계획 레일 (데스크톱 전용) */}
          <aside
            aria-label="이번 주 계획"
            inert={!showRail}
            className={cn(
              "absolute inset-y-0 right-0 hidden w-[var(--rail-width)] desk:block",
              "transition-[translate,opacity] duration-[620ms,450ms] ease-aimo",
              showRail ? "translate-x-0 opacity-100" : "translate-x-[calc(100%+30px)] opacity-0",
            )}
          >
            <WeeklyRail />
          </aside>

          {/* 기능 패널 */}
          <section
            aria-label={panelView ? tabLabel(panelView) : undefined}
            inert={!isPanel}
            className={cn(
              "absolute inset-y-0 right-0 left-0 desk:left-[calc(var(--chat-narrow-width)+var(--stage-gap))]",
              "transition-[translate,opacity] duration-[620ms,450ms] ease-aimo",
              isPanel ? "translate-x-0 opacity-100" : "translate-x-[calc(100%+40px)] opacity-0",
            )}
          >
            <div className="flex h-full flex-col overflow-hidden rounded-lg border border-line bg-card">
              <div className="flex items-center border-b border-line px-5 py-4">
                <h1 className="text-[21px] font-bold">{panelView ? tabLabel(panelView) : null}</h1>
                <Link
                  href="/chat"
                  aria-label="채팅으로 돌아가기"
                  className="ml-auto grid size-9 place-items-center rounded-full text-muted hover:bg-milk hover:text-ink"
                >
                  <PanelRight size={18} strokeWidth={1.8} aria-hidden="true" className="hidden desk:block" />
                  <X size={20} strokeWidth={1.8} aria-hidden="true" className="desk:hidden" />
                </Link>
              </div>
              <div key={panelView} className="animate-panel-content min-h-0 flex-1 overflow-y-auto px-5 py-4">
                {panelContent}
              </div>
            </div>
          </section>
        </div>
      </main>

    </div>
  );
}
