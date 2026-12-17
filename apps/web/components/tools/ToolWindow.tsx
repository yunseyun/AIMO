"use client";

import { useEffect, useRef, type PointerEvent, type ReactNode } from "react";
import { X } from "lucide-react";
import { toolInfo } from "@/components/tools/tools";
import { useToolsStore, type ToolWindowState } from "@/stores/tools-store";

interface ToolWindowProps {
  win: ToolWindowState;
  children: ReactNode;
}

/** 제목 줄을 끌어 옮길 수 있는 작은 창. Esc로 닫는다. 뒤 화면은 그대로 쓸 수 있다(모달 아님) */
export function ToolWindow({ win, children }: ToolWindowProps) {
  const { label, icon: Icon, width } = toolInfo(win.id);
  const ref = useRef<HTMLDivElement>(null);
  const grabRef = useRef<{ dx: number; dy: number } | null>(null);
  const { closeTool, raiseTool, moveTool } = useToolsStore.getState();

  useEffect(() => {
    // 안쪽 입력칸이 스스로 포커스를 잡지 않았으면 창에 둔다 (Esc·계산기 키보드 입력)
    const el = ref.current!;
    if (!el.contains(document.activeElement)) el.focus({ preventScroll: true });
  }, []);

  const onPointerDown = (e: PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0 || (e.target as Element).closest("button")) return;
    const r = ref.current!.getBoundingClientRect();
    grabRef.current = { dx: r.left - e.clientX, dy: r.top - e.clientY };
    e.currentTarget.setPointerCapture(e.pointerId);
  };
  const onPointerMove = (e: PointerEvent<HTMLDivElement>) => {
    const grab = grabRef.current;
    if (grab) moveTool(win.id, e.clientX + grab.dx, e.clientY + grab.dy);
  };
  const onPointerEnd = () => {
    grabRef.current = null;
  };

  return (
    <div
      ref={ref}
      role="dialog"
      aria-label={label}
      tabIndex={-1}
      onPointerDownCapture={() => raiseTool(win.id)}
      onKeyDown={(e) => {
        if (e.key === "Escape" && !e.nativeEvent.isComposing) closeTool(win.id);
      }}
      className="pointer-events-auto absolute flex max-h-[calc(100dvh-16px)] max-w-[calc(100vw-16px)] animate-message-rise flex-col overflow-hidden rounded-md border border-line-strong bg-card shadow-[0_2px_4px_rgba(43,42,74,.06),0_14px_36px_rgba(43,42,74,.18)] outline-none"
      style={{
        width,
        // 창을 줄이거나 끝까지 끌어도 제목 줄은 화면 안에 남는다
        left: `clamp(8px, ${win.x}px, max(8px, 100vw - ${width + 8}px))`,
        top: `clamp(8px, ${win.y}px, 100dvh - 56px)`,
      }}
    >
      <div
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerEnd}
        onPointerCancel={onPointerEnd}
        className="flex flex-none cursor-grab touch-none select-none items-center gap-2 border-b border-line bg-milk py-2 pl-4 pr-2 active:cursor-grabbing"
      >
        <Icon size={17} strokeWidth={1.9} aria-hidden="true" className="text-violet-deep" />
        <h2 className="text-[14.5px] font-bold">{label}</h2>
        <button
          type="button"
          onClick={() => closeTool(win.id)}
          aria-label={`${label} 닫기`}
          className="ml-auto grid size-8 place-items-center rounded-full text-muted hover:bg-lav-soft/60 hover:text-ink"
        >
          <X size={17} strokeWidth={1.9} aria-hidden="true" />
        </button>
      </div>
      <div className="min-h-0 overflow-y-auto p-4">{children}</div>
    </div>
  );
}
