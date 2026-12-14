import type { ReactNode } from "react";
import Link from "next/link";
import { cn } from "@/lib/cn";
import { formatMinutes } from "@/lib/format";
import type { Load } from "@/types/api";

/**
 * 부하 박스 (가이드 §4.2-1). 값은 GET /load 그대로 표시하고 브라우저에서 다시 계산하지 않는다.
 * - load_status: within(여유) · using_buffer(경고만) · needs_adjustment(조정 필요)
 * - 가용 시간 모름(null) → "검증 불가"
 */
interface LoadBoxProps {
  load: Load;
  /** [조정안 보기]: 채팅으로 조정안을 요청한다 (조정안은 B2가 만들고 승인 전에는 아무것도 바꾸지 않는다) */
  onAdjust: () => void;
  /** AI 응답을 기다리는 중이라 요청할 수 없음 */
  adjustDisabled: boolean;
}

export function LoadBox({ load, onAdjust, adjustDisabled }: LoadBoxProps) {
  const unknown = load.usable_minutes === null || load.available_minutes === null;
  const over = load.load_status === "using_buffer" || load.load_status === "needs_adjustment";
  const ratio = unknown
    ? 0
    : load.usable_minutes! > 0
      ? Math.min(1, load.remaining_minutes / load.usable_minutes!)
      : load.remaining_minutes > 0
        ? 1
        : 0;
  const note = loadNote(load, unknown, { onAdjust, adjustDisabled });

  return (
    <section aria-label="이번 주 부하" className="rounded-md bg-milk px-3.5 py-3">
      <div className="flex items-baseline justify-between gap-2 text-[12.5px] text-muted">
        <span>남은 작업</span>
        <b className="tabular text-ink">
          {formatMinutes(load.remaining_minutes)} / {unknown ? "검증 불가" : formatMinutes(load.usable_minutes!)}
        </b>
      </div>

      <div
        className="mb-1.5 mt-2 h-2 overflow-hidden rounded-full bg-lav-soft"
        role="meter"
        aria-label="쓸 수 있는 시간 대비 남은 작업"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(ratio * 100)}
        aria-valuetext={unknown ? "검증 불가" : `${Math.round(ratio * 100)}%`}
      >
        <i
          className={cn(
            "block h-full rounded-full transition-[width,background-color] duration-[600ms] ease-aimo",
            over ? "bg-blush" : "bg-violet",
          )}
          style={{ width: `${ratio * 100}%` }}
        />
      </div>

      {/* "확인 전"은 가용 시간이 제안값(지난주 값·기본 패턴)이라는 뜻이라 가용 시간 문구 맨 앞에 붙인다.
          문장 안에 넣어 두 줄로 넘어가도 둘째 줄이 왼쪽 끝부터 이어지게 한다. */}
      <p className={cn("text-[12px] leading-[18px]", note.tone)}>
        {!unknown && load.availability_confirmed === false ? (
          <span
            className="mr-1.5 inline-flex h-[18px] items-center rounded-full bg-pending-bg px-1.5 align-top text-[11px] leading-none text-muted"
            title="지난주 값이나 기본 패턴으로 정한 가용 시간이에요"
          >
            확인 전
          </span>
        ) : null}
        {note.body}
      </p>
    </section>
  );
}

function loadNote(
  load: Load,
  unknown: boolean,
  { onAdjust, adjustDisabled }: Pick<LoadBoxProps, "onAdjust" | "adjustDisabled">,
): { tone: string; body: ReactNode } {
  if (unknown) {
    return {
      tone: "text-faint",
      body: (
        <>
          가용 시간을 몰라서 시간 초과는 검증할 수 없어요 ·{" "}
          <Link href="/settings" className="font-bold text-violet-deep underline">
            가용 시간 정하기
          </Link>
        </>
      ),
    };
  }
  if (load.load_status === "needs_adjustment") {
    return {
      tone: "text-pink-ink",
      body: (
        <>
          쓸 수 있는 시간을 {formatMinutes(load.overload_minutes ?? 0)} 넘었어요 ·{" "}
          <button
            type="button"
            onClick={onAdjust}
            disabled={adjustDisabled}
            className="font-bold underline disabled:cursor-not-allowed disabled:opacity-50"
          >
            조정안 보기
          </button>
        </>
      ),
    };
  }
  if (load.load_status === "using_buffer") {
    return {
      tone: "text-acorn-deep",
      body: `남겨 둔 여유 시간까지 쓰는 계획이에요 (${formatMinutes(load.overload_minutes ?? 0)} 더 필요)`,
    };
  }
  return {
    tone: "text-faint",
    body: `주 ${formatMinutes(load.available_minutes!)} 중 여유 ${formatMinutes(load.available_minutes! - load.usable_minutes!)}을 남겼어요`,
  };
}
