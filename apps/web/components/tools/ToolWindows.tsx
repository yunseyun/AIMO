"use client";

import { useEffect, type ComponentType } from "react";
import { petReact } from "@/components/character/pet-reactions";
import { CalculatorTool } from "@/components/tools/CalculatorTool";
import { CalendarTool } from "@/components/tools/CalendarTool";
import { MemoTool } from "@/components/tools/MemoTool";
import { TimerTool } from "@/components/tools/TimerTool";
import { ToolWindow } from "@/components/tools/ToolWindow";
import { playChime } from "@/components/tools/chime";
import { openToolNear } from "@/components/tools/open-tool";
import { useToolsStore, type ToolId } from "@/stores/tools-store";

const CONTENT: Record<ToolId, ComponentType> = {
  memo: MemoTool,
  calculator: CalculatorTool,
  calendar: CalendarTool,
  timer: TimerTool,
};

/** 이보다 오래 지난 타이머(브라우저를 닫아 둔 사이 끝남)는 알리지 않고 처음으로 돌린다 */
const STALE_MS = 10 * 60_000;

/** 열린 도구 창들. 탭을 옮겨도 닫히지 않게 AppShell에 둔다. 타임어택이 끝나면 창을 다시 열어 알린다 */
export function ToolWindows() {
  const windows = useToolsStore((s) => s.windows);
  const endsAt = useToolsStore((s) => s.timer.endsAt);

  useEffect(() => {
    if (endsAt === null) return;
    const timeout = setTimeout(
      () => {
        const { finishTimer, resetTimer, timerSound } = useToolsStore.getState();
        if (Date.now() - endsAt > STALE_MS) return resetTimer();
        finishTimer();
        openToolNear("timer");
        petReact("time_up");
        if (timerSound) playChime();
      },
      Math.max(0, endsAt - Date.now()),
    );
    return () => clearTimeout(timeout);
  }, [endsAt]);

  // DOM 순서를 바꾸면 입력 중이던 포커스가 풀리므로 순서는 고정하고 z-index로만 올린다
  return (
    <div className="pointer-events-none fixed inset-0 z-30 isolate">
      {windows
        .map((win, i) => ({ win, z: i + 1 }))
        .sort((a, b) => a.win.id.localeCompare(b.win.id))
        .map(({ win, z }) => {
          const Content = CONTENT[win.id];
          return (
            <div key={win.id} className="absolute inset-0" style={{ zIndex: z }}>
              <ToolWindow win={win}>
                <Content />
              </ToolWindow>
            </div>
          );
        })}
    </div>
  );
}
