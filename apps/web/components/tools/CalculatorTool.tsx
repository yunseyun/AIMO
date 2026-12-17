"use client";

import { useEffect, useRef, useState } from "react";
import { Delete } from "lucide-react";
import { CALC_EMPTY, displayExpr, pressKey } from "@/lib/calculator";
import { cn } from "@/lib/cn";

const KEYS: { key: string; label: string; name?: string }[] = [
  { key: "C", label: "C", name: "모두 지우기" },
  { key: "B", label: "", name: "한 글자 지우기" },
  { key: "%", label: "%", name: "퍼센트" },
  { key: "/", label: "÷", name: "나누기" },
  ...["7", "8", "9"].map((n) => ({ key: n, label: n })),
  { key: "*", label: "×", name: "곱하기" },
  ...["4", "5", "6"].map((n) => ({ key: n, label: n })),
  { key: "-", label: "−", name: "빼기" },
  ...["1", "2", "3"].map((n) => ({ key: n, label: n })),
  { key: "+", label: "+", name: "더하기" },
  { key: "0", label: "0" },
  { key: ".", label: ".", name: "소수점" },
  { key: "=", label: "=", name: "계산하기" },
];

const FROM_KEYBOARD: Record<string, string> = { Enter: "=", Backspace: "B", Delete: "C", x: "*", X: "*" };

/** 계산기. 버튼과 키보드 모두 쓸 수 있다 */
export function CalculatorTool() {
  const [state, setState] = useState(CALC_EMPTY);
  const padRef = useRef<HTMLDivElement>(null);
  // 열자마자 키보드로 칠 수 있게
  useEffect(() => padRef.current?.focus({ preventScroll: true }), []);
  const press = (key: string) => setState((s) => pressKey(s, key));

  return (
    <div
      ref={padRef}
      tabIndex={-1}
      className="outline-none"
      onKeyDown={(e) => {
        if (e.ctrlKey || e.metaKey || e.altKey) return;
        // Tab으로 버튼에 올라가 있으면 Enter는 그 버튼을 누른다
        if (e.key === "Enter" && e.target !== e.currentTarget) return;
        const key = FROM_KEYBOARD[e.key] ?? e.key;
        if (!KEYS.some((k) => k.key === key)) return;
        e.preventDefault();
        press(key);
      }}
    >
      <div className="mb-3 rounded-sm border border-line bg-milk px-3 py-2 text-right">
        <p className="tabular h-5 overflow-hidden text-[12.5px] text-muted">
          {state.history ? `${displayExpr(state.history)} =` : ""}
        </p>
        <p
          role="status"
          className={cn(
            "tabular min-h-9 break-all font-bold leading-9",
            state.error ? "text-[16px] text-pink-ink" : state.expr.length > 12 ? "text-[18px]" : "text-[26px]",
          )}
        >
          {state.error ?? (displayExpr(state.expr) || "0")}
        </p>
      </div>
      <div className="grid grid-cols-4 gap-2">
        {KEYS.map(({ key, label, name }) => (
          <button
            key={key}
            type="button"
            aria-label={name}
            // 마우스로 눌러도 포커스는 계산기에 남겨 키보드로 이어서 칠 수 있게 한다
            onMouseDown={(e) => {
              e.preventDefault();
              padRef.current?.focus({ preventScroll: true });
            }}
            onClick={() => press(key)}
            className={cn(
              "grid h-11 place-items-center rounded-sm text-[17px] font-medium transition-[background-color,scale] active:scale-95",
              key === "0" && "col-span-2",
              key === "="
                ? "bg-violet text-white hover:bg-violet-deep"
                : "/*-+".includes(key)
                  ? "bg-lav-soft text-violet-deep hover:bg-lav/60"
                  : "CB%".includes(key)
                    ? "bg-pending-bg text-muted hover:bg-lav-soft"
                    : "border border-line bg-card hover:bg-milk",
            )}
          >
            {key === "B" ? <Delete size={18} strokeWidth={1.8} aria-hidden="true" /> : label}
          </button>
        ))}
      </div>
    </div>
  );
}
