import { create } from "zustand";
import { persist } from "zustand/middleware";

/*
 * 다람쥐 도구(메모장·계산기·달력·타임어택)의 화면 상태.
 * 메모와 타이머는 이 브라우저(localStorage)에만 남긴다. 서버에는 저장할 곳이 없다.
 * 메모는 로그인 사용자별로 나눠 담아, 같은 브라우저를 쓰는 다른 사람에게 보이지 않게 한다.
 */

export type ToolId = "memo" | "calculator" | "calendar" | "timer";

export interface ToolWindowState {
  id: ToolId;
  x: number;
  y: number;
}

export interface Note {
  id: string;
  text: string;
}

export interface TimerState {
  durationMs: number;
  /** 멈춰 있을 때 남은 시간 */
  remainingMs: number;
  /** 가는 중이면 끝나는 시각(ms), 아니면 null */
  endsAt: number | null;
  finished: boolean;
}

const DEFAULT_TIMER_MS = 25 * 60_000;

interface ToolsState {
  /** 열린 도구 창. 뒤에 있을수록 위에 보인다 */
  windows: ToolWindowState[];
  /** only: 다른 창을 닫고 연다 (좁은 화면) */
  openTool: (win: ToolWindowState, only?: boolean) => void;
  closeTool: (id: ToolId) => void;
  raiseTool: (id: ToolId) => void;
  moveTool: (id: ToolId, x: number, y: number) => void;

  /** 사용자 ID → 메모 목록 (최근에 만든 것이 앞) */
  notes: Record<string, Note[]>;
  setNotes: (owner: string, notes: Note[]) => void;

  timer: TimerState;
  setTimerDuration: (ms: number) => void;
  startTimer: () => void;
  pauseTimer: () => void;
  resetTimer: () => void;
  finishTimer: () => void;
  timerSound: boolean;
  setTimerSound: (on: boolean) => void;
}

const stopped = (durationMs: number): TimerState => ({ durationMs, remainingMs: durationMs, endsAt: null, finished: false });

export const useToolsStore = create<ToolsState>()(
  persist(
    (set) => ({
      windows: [],
      openTool: (win, only = false) =>
        set((s) => {
          // 이미 열려 있으면 자리는 그대로 두고 맨 위로
          const opened = s.windows.find((w) => w.id === win.id) ?? win;
          return { windows: only ? [opened] : [...s.windows.filter((w) => w.id !== win.id), opened] };
        }),
      closeTool: (id) => set((s) => ({ windows: s.windows.filter((w) => w.id !== id) })),
      raiseTool: (id) =>
        set((s) => {
          const win = s.windows.find((w) => w.id === id);
          if (!win || s.windows.at(-1) === win) return s;
          return { windows: [...s.windows.filter((w) => w !== win), win] };
        }),
      moveTool: (id, x, y) => set((s) => ({ windows: s.windows.map((w) => (w.id === id ? { ...w, x, y } : w)) })),

      notes: {},
      setNotes: (owner, notes) => set((s) => ({ notes: { ...s.notes, [owner]: notes } })),

      timer: stopped(DEFAULT_TIMER_MS),
      setTimerDuration: (ms) => set({ timer: stopped(ms) }),
      startTimer: () =>
        set(({ timer }) => {
          const left = timer.finished ? timer.durationMs : timer.remainingMs;
          return { timer: { ...timer, remainingMs: left, endsAt: Date.now() + left, finished: false } };
        }),
      pauseTimer: () =>
        set(({ timer }) =>
          timer.endsAt === null
            ? {}
            : { timer: { ...timer, remainingMs: Math.max(0, timer.endsAt - Date.now()), endsAt: null } },
        ),
      resetTimer: () => set(({ timer }) => ({ timer: stopped(timer.durationMs) })),
      finishTimer: () => set(({ timer }) => ({ timer: { ...timer, remainingMs: 0, endsAt: null, finished: true } })),
      timerSound: false,
      setTimerSound: (timerSound) => set({ timerSound }),
    }),
    { name: "aimo-tools", partialize: ({ notes, timer, timerSound }) => ({ notes, timer, timerSound }) },
  ),
);
