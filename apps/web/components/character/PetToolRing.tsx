"use client";

import { TOOLS } from "@/components/tools/tools";
import { formatClock, useTimerSeconds } from "@/hooks/useTimerSeconds";
import { useToolsStore, type ToolId } from "@/stores/tools-store";

const INNER = 48;
const OUTER = 106;
const SEGMENT_DEG = 58;
const GAP_DEG = 2.4;
const SPAN = SEGMENT_DEG * TOOLS.length;
/** 발끝에서 고리 중심까지의 높이 (다람쥐 몸 가운데) */
const CENTER_UP = 24;
/** 화면 가장자리와 띄울 거리 */
const EDGE = 4;

/** 위쪽이 0도, 시계 방향. 고리 중심 기준 좌표 */
const polar = (deg: number, r: number) => {
  const rad = (deg * Math.PI) / 180;
  return { x: Math.sin(rad) * r, y: -Math.cos(rad) * r };
};

/**
 * 부채꼴이 향할 방향. 위쪽을 먼저 쓰고, 화면 밖으로 나가면 들어올 때까지 조금씩 돌린다.
 * footX·footY = 다람쥐 발끝의 화면 좌표
 */
export function ringDirection(footX: number, footY: number): number {
  const cy = footY - CENTER_UP;
  const fits = (dir: number) => {
    for (let d = dir - SPAN / 2; d <= dir + SPAN / 2; d += SEGMENT_DEG / 4) {
      const { x, y } = polar(d, OUTER);
      if (footX + x < EDGE || footX + x > window.innerWidth - EDGE) return false;
      if (cy + y < EDGE || cy + y > window.innerHeight - EDGE) return false;
    }
    return true;
  };
  for (let turn = 0; turn <= 180; turn += 10) {
    if (fits(turn)) return turn;
    if (fits(-turn)) return -turn;
  }
  return 0;
}

function segmentPath(from: number, to: number) {
  // clip-path 좌표는 고리 상자의 왼쪽 위가 (0, 0)
  const at = (deg: number, r: number) => {
    const p = polar(deg, r);
    return `${(p.x + OUTER).toFixed(2)} ${(p.y + OUTER).toFixed(2)}`;
  };
  return `M${at(from, OUTER)} A${OUTER} ${OUTER} 0 0 1 ${at(to, OUTER)} L${at(to, INNER)} A${INNER} ${INNER} 0 0 0 ${at(from, INNER)} Z`;
}

interface PetToolRingProps {
  /** ringDirection()으로 정한 방향 */
  direction: number;
  onPick: (id: ToolId) => void;
}

/** 다람쥐 둘레의 도구 고리. 반투명한 회색 유리 조각 4개 */
export function PetToolRing({ direction, onPick }: PetToolRingProps) {
  const running = useToolsStore((s) => s.timer.endsAt !== null);
  const seconds = useTimerSeconds();

  return (
    <div
      role="group"
      aria-label="아이모 도구"
      className="absolute animate-pet-ring"
      style={{ width: OUTER * 2, height: OUTER * 2, left: -OUTER, top: -OUTER - CENTER_UP }}
    >
      {/* 다람쥐에서 조각으로 마우스를 옮기는 동안 고리가 닫히지 않게 빈 가운데도 잡아 준다 */}
      <div
        aria-hidden="true"
        className="pointer-events-auto absolute rounded-full"
        style={{ inset: OUTER - INNER - 2 }}
      />
      {TOOLS.map(({ id, label, icon: Icon }, i) => {
        const from = direction - SPAN / 2 + i * SEGMENT_DEG;
        const center = polar(from + SEGMENT_DEG / 2, (INNER + OUTER) / 2);
        const clock = id === "timer" && running ? formatClock(seconds) : null;
        return (
          <button
            key={id}
            type="button"
            aria-label={clock ? `${label}, ${clock} 남음` : label}
            onClick={() => onPick(id)}
            className="pointer-events-auto absolute inset-0 bg-[rgb(108_106_122/0.36)] text-ink backdrop-blur-[5px] transition-colors hover:bg-violet/85 hover:text-white focus-visible:bg-violet/85 focus-visible:text-white active:bg-violet-deep"
            style={{ clipPath: `path("${segmentPath(from + GAP_DEG / 2, from + SEGMENT_DEG - GAP_DEG / 2)}")` }}
          >
            <span
              className="absolute flex -translate-x-1/2 -translate-y-1/2 flex-col items-center gap-0.5 whitespace-nowrap text-[12px] font-bold leading-tight"
              style={{ left: OUTER + center.x, top: OUTER + center.y }}
            >
              <Icon size={19} strokeWidth={1.9} aria-hidden="true" />
              <span className={clock ? "tabular" : undefined}>{clock ?? label}</span>
            </span>
          </button>
        );
      })}
    </div>
  );
}
