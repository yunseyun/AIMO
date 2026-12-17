"use client";

import { useSyncExternalStore } from "react";
import { useToolsStore } from "@/stores/tools-store";

function subscribe(onChange: () => void) {
  const tick = setInterval(onChange, 250);
  const off = useToolsStore.subscribe(onChange);
  return () => {
    clearInterval(tick);
    off();
  };
}

function secondsLeft() {
  const { endsAt, remainingMs } = useToolsStore.getState().timer;
  return Math.ceil(Math.max(0, endsAt === null ? remainingMs : endsAt - Date.now()) / 1000);
}

/** 타임어택 남은 시간(초). 흐르는 동안 1초마다 다시 그린다 */
export function useTimerSeconds() {
  return useSyncExternalStore(subscribe, secondsLeft, () => 0);
}

/** 1500 → "25:00", 3661 → "61:01" */
export function formatClock(seconds: number) {
  return `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
}
