"use client";

import { useState } from "react";
import { petReact } from "@/components/character/pet-reactions";
import { btn } from "@/components/common/button-styles";
import { Switch } from "@/components/settings/Switch";
import { formatClock, useTimerSeconds } from "@/hooks/useTimerSeconds";
import { cn } from "@/lib/cn";
import { useToolsStore } from "@/stores/tools-store";

const PRESETS = [10, 25, 50];
const MAX_MINUTES = 180;
const RADIUS = 62;
const ROUND = 2 * Math.PI * RADIUS;

/** 타임어택. 시간을 정해 두고 집중한다. 창을 닫아도 시간은 계속 간다 */
export function TimerTool() {
  const { timer, timerSound, setTimerDuration, startTimer, pauseTimer, resetTimer, setTimerSound } = useToolsStore();
  const seconds = useTimerSeconds();
  const [custom, setCustom] = useState("");

  const running = timer.endsAt !== null;
  const minutes = timer.durationMs / 60_000;
  const fresh = !running && !timer.finished && timer.remainingMs === timer.durationMs;
  const customMinutes = Number(custom);
  const customValid = Number.isInteger(customMinutes) && customMinutes >= 1 && customMinutes <= MAX_MINUTES;
  const left = Math.min(1, (seconds * 1000) / timer.durationMs);

  const start = () => {
    startTimer();
    if (fresh || timer.finished) petReact("time_start");
  };

  return (
    <div className="flex flex-col items-center">
      <div className="relative grid size-[144px] place-items-center">
        <svg viewBox="0 0 144 144" className="absolute inset-0 -rotate-90" aria-hidden="true">
          <circle cx="72" cy="72" r={RADIUS} fill="none" strokeWidth="9" className="stroke-lav-soft" />
          <circle
            cx="72"
            cy="72"
            r={RADIUS}
            fill="none"
            strokeWidth="9"
            strokeLinecap="round"
            strokeDasharray={ROUND}
            strokeDashoffset={ROUND * (1 - left)}
            className={cn("stroke-violet transition-[stroke-dashoffset] duration-300", left === 0 && "opacity-0")}
          />
        </svg>
        <div className="text-center">
          <p role="timer" className="tabular text-[31px] font-bold leading-tight">
            {formatClock(seconds)}
          </p>
          <p className="text-[12px] text-muted" role="status">
            {timer.finished ? "시간 끝! 수고했어요" : running ? "집중하는 중" : fresh ? `${minutes}분` : "잠시 멈춤"}
          </p>
        </div>
      </div>

      <div className="mt-3 flex gap-2">
        {running ? (
          <button type="button" onClick={pauseTimer} className={btn.outline}>
            일시정지
          </button>
        ) : (
          <button type="button" onClick={start} className={btn.primary}>
            {timer.finished ? "한 번 더" : fresh ? "시작" : "이어서"}
          </button>
        )}
        {fresh ? null : (
          <button type="button" onClick={resetTimer} className={btn.ghost}>
            처음으로
          </button>
        )}
      </div>

      {/* 시간은 멈춘 처음 상태이거나 끝난 뒤에만 바꾼다 (가는 중에 실수로 지우지 않게) */}
      {fresh || timer.finished ? (
        <div className="mt-4 w-full">
          <div className="flex justify-center gap-1.5">
            {PRESETS.map((m) => (
              <button
                key={m}
                type="button"
                aria-pressed={minutes === m}
                onClick={() => setTimerDuration(m * 60_000)}
                className={cn(
                  "rounded-full border px-3 py-1 text-[13px]",
                  minutes === m ? "border-lav bg-lav-soft font-bold text-violet-deep" : "border-line text-muted hover:text-ink",
                )}
              >
                {m}분
              </button>
            ))}
          </div>
          <form
            className="mt-2 flex items-center justify-center gap-1.5 text-[13px]"
            onSubmit={(e) => {
              e.preventDefault();
              if (!customValid) return;
              setTimerDuration(customMinutes * 60_000);
              setCustom("");
            }}
          >
            <label htmlFor="timer-minutes" className="text-muted">
              직접 입력
            </label>
            <input
              id="timer-minutes"
              inputMode="numeric"
              value={custom}
              onChange={(e) => setCustom(e.target.value.replace(/\D/g, "").slice(0, 3))}
              placeholder={`1~${MAX_MINUTES}`}
              className="tabular w-[68px] rounded-full border border-line-strong bg-milk px-3 py-1 text-center outline-none placeholder:text-faint focus:border-violet focus:bg-card"
            />
            <span>분</span>
            <button type="submit" disabled={!customValid} className="rounded-full px-2 py-1 font-bold text-violet-deep disabled:text-faint">
              적용
            </button>
          </form>
        </div>
      ) : null}

      <div className="mt-4 flex w-full items-center justify-between border-t border-line pt-3 text-[13px]">
        <span>끝나면 소리로 알리기</span>
        <Switch label="끝나면 소리로 알리기" checked={timerSound} onChange={setTimerSound} />
      </div>
    </div>
  );
}
