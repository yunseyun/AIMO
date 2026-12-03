"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { APP_TABS, viewFromPathname } from "@/lib/navigation";
import { cn } from "@/lib/cn";

/** 세그먼트 탭 5칸. 선택 표시가 0.5s 동안 미끄러지듯 이동한다 (§1.4, §2.1) */
export function AppTabs() {
  const view = viewFromPathname(usePathname());
  const activeIndex = Math.max(
    0,
    APP_TABS.findIndex((t) => t.view === view),
  );

  return (
    <nav aria-label="주요 화면" className="px-3 pt-3 desk:px-4">
      <div className="relative grid grid-cols-5 rounded-full bg-lav-soft/45 p-1">
        <span
          aria-hidden="true"
          className="absolute inset-y-1 left-1 rounded-full bg-card shadow-[0_1px_2px_rgba(43,42,74,.08),0_4px_14px_rgba(124,92,224,.12)] transition-transform duration-500 ease-aimo"
          style={{
            width: `calc((100% - 8px) / ${APP_TABS.length})`,
            transform: `translateX(${activeIndex * 100}%)`,
          }}
        />
        {APP_TABS.map((tab) => {
          const active = tab.view === view;
          return (
            <Link
              key={tab.view}
              href={tab.href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "relative z-10 rounded-full py-2 text-center text-[13.5px] font-medium transition-colors desk:text-[14px]",
                active ? "text-violet-deep" : "text-muted hover:text-ink",
              )}
            >
              {tab.label}
            </Link>
          );
        })}
      </div>
    </nav>
  );
}
