"use client";

import { AcornIcon } from "@/components/common/icons";
import { TOOLS } from "@/components/tools/tools";
import { formatClock, useTimerSeconds } from "@/hooks/useTimerSeconds";
import { useToolsStore, type ToolId } from "@/stores/tools-store";

const INNER = 48;
const OUTER = 110;
const SEGMENT_DEG = 48;
/** 조각 사이 간격과 안쪽·바깥쪽 모서리 둥글기 (px) */
const GAP = 5;
const CORNER: Record<number, number> = { [INNER]: 7, [OUTER]: 14 };
/** 왼쪽부터. 먹이주기는 다람쥐 머리 위 가운데 */
const ITEMS = [...TOOLS.slice(0, 2), { id: "feed" as const, label: "먹이주기", icon: AcornIcon }, ...TOOLS.slice(2)];
const SPAN = SEGMENT_DEG * ITEMS.length;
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

/**
 * 조각 하나의 모양. from·to는 이웃 조각과의 경계 각도.
 * 옆면을 경계선에서 똑같은 거리만큼 나란히 띄워 간격이 안쪽과 바깥쪽에서 같고, 네 모서리는 둥글다.
 */
function segmentPath(from: number, to: number) {
  // 반지름 r에서 길이 px만큼 벌어지는 각도
  const spread = (px: number, r: number) => (Math.asin(px / r) * 180) / Math.PI;
  // clip-path 좌표는 고리 상자의 왼쪽 위가 (0, 0)
  const at = (deg: number, r: number) => {
    const p = polar(deg, r);
    return `${(p.x + OUTER).toFixed(2)} ${(p.y + OUTER).toFixed(2)}`;
  };
  const half = GAP / 2;
  /** 옆면 위의 점 */
  const left = (r: number) => at(from + spread(half, r), r);
  const right = (r: number) => at(to - spread(half, r), r);
  /** 모서리를 깎기 시작하는 호 위의 점 */
  const leftArc = (r: number) => at(from + spread(half + CORNER[r], r), r);
  const rightArc = (r: number) => at(to - spread(half + CORNER[r], r), r);
  return [
    `M${leftArc(OUTER)}`,
    `A${OUTER} ${OUTER} 0 0 1 ${rightArc(OUTER)}`,
    `Q${right(OUTER)} ${right(OUTER - CORNER[OUTER])}`,
    `L${right(INNER + CORNER[INNER])}`,
    `Q${right(INNER)} ${rightArc(INNER)}`,
    `A${INNER} ${INNER} 0 0 0 ${leftArc(INNER)}`,
    `Q${left(INNER)} ${left(INNER + CORNER[INNER])}`,
    `L${left(OUTER - CORNER[OUTER])}`,
    `Q${left(OUTER)} ${leftArc(OUTER)}`,
    "Z",
  ].join(" ");
}

interface PetToolRingProps {
  /** ringDirection()으로 정한 방향 */
  direction: number;
  /** 남은 도토리. 아직 모르면 undefined */
  acorns: number | undefined;
  onFeed: () => void;
  onPick: (id: ToolId) => void;
}

/** 다람쥐 둘레의 도구 고리. 반투명한 회색 유리 조각 5개 (도구 4개 + 먹이주기) */
export function PetToolRing({ direction, acorns, onFeed, onPick }: PetToolRingProps) {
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
      {ITEMS.map(({ id, label, icon: Icon }, i) => {
        const from = direction - SPAN / 2 + i * SEGMENT_DEG;
        const center = polar(from + SEGMENT_DEG / 2, (INNER + OUTER) / 2);
        const clock = id === "timer" && running ? formatClock(seconds) : null;
        return (
          <button
            key={id}
            type="button"
            aria-label={
              clock ? `${label}, ${clock} 남음` : id === "feed" && acorns !== undefined ? `${label}, 도토리 ${acorns}개 있음` : label
            }
            onClick={() => (id === "feed" ? onFeed() : onPick(id))}
            className="pointer-events-auto absolute inset-0 bg-[rgb(108_106_122/0.17)] text-ink backdrop-blur-[8px] transition-colors hover:bg-violet/85 hover:text-white focus-visible:bg-violet/85 focus-visible:text-white active:bg-violet-deep"
            style={{ clipPath: `path("${segmentPath(from, from + SEGMENT_DEG)}")` }}
          >
            <span
              className="absolute flex -translate-x-1/2 -translate-y-1/2 flex-col items-center gap-0.5 whitespace-nowrap text-[12px] font-bold leading-tight"
              style={{ left: OUTER + center.x, top: OUTER + center.y }}
            >
              {id === "feed" ? <AcornIcon width={20} height={20} /> : <Icon width={19} height={19} strokeWidth={1.9} aria-hidden="true" />}
              <span className={clock ? "tabular" : undefined}>{clock ?? label}</span>
            </span>
          </button>
        );
      })}
    </div>
  );
}
