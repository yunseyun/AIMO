"use client";

import { useState } from "react";
import { cn } from "@/lib/cn";
import { formatMinutes, formatMonthDay } from "@/lib/format";
import type { ReviewMetrics, SemesterReview } from "@/types/api";

type Weekly = SemesterReview["weekly"];

/** 세로축 눈금 간격 후보(분). 4칸 안에 들어가는 가장 작은 값을 쓴다 */
const STEPS = [30, 60, 120, 180, 300, 600, 1200];

const counts = (m: ReviewMetrics) =>
  [
    ["완료", m.completed_task_count],
    ["일부 진행", m.partial_task_count],
    ["미룸", m.postponed_task_count],
    ["건너뜀", m.skipped_task_count],
  ] as const;

/**
 * 주마다 완료한 작업의 예상 시간 (막대 하나 = 한 주). 서버가 준 주별 수치를 그대로 그린다.
 * 마우스를 올리거나 좌우 방향키로 한 주씩 보고, 같은 값을 표로도 볼 수 있다.
 */
export function WeeklyMinutesChart({ weekly, ongoing }: { weekly: Weekly; /** 마지막 주가 진행 중 */ ongoing: boolean }) {
  const [active, setActive] = useState<number | null>(null);
  const minutes = weekly.map((w) => w.metrics.completed_est_minutes);
  const max = Math.max(...minutes);
  const step = STEPS.find((s) => max <= s * 4) ?? Math.ceil(max / 4 / 600) * 600;
  const top = Math.max(1, Math.ceil(max / step)) * step;
  const ticks = Array.from({ length: top / step + 1 }, (_, i) => i * step);
  const peak = max > 0 ? minutes.indexOf(max) : -1;
  const shown = active === null ? undefined : weekly[active];
  /** i번째 막대 가운데의 가로 위치(%) */
  const at = (i: number) => ((i + 0.5) / weekly.length) * 100;

  return (
    <figure>
      <figcaption className="text-[12.5px] text-muted">
        주마다 완료한 작업의 예상 시간{ongoing ? " · 마지막은 진행 중인 이번 주" : ""}
      </figcaption>

      <div className="mt-7 flex gap-2">
        <div aria-hidden="true" className="tabular relative h-[150px] w-11 flex-none text-right text-[11px] text-muted">
          {ticks.map((t) => (
            <span key={t} className="absolute right-0 translate-y-1/2 whitespace-nowrap" style={{ bottom: `${(t / top) * 100}%` }}>
              {t === 0 ? "0" : formatMinutes(t, { compact: true })}
            </span>
          ))}
        </div>

        <div className="min-w-0 flex-1">
          <div
            role="group"
            tabIndex={0}
            aria-label={`주별 완료 시간 그래프, ${weekly.length}주. 좌우 방향키로 한 주씩 볼 수 있어요`}
            className="relative h-[150px] rounded-[4px]"
            onPointerLeave={(e) => {
              // 손가락을 떼도 값은 남기고, 다른 곳을 누르면(blur) 닫는다
              if (e.pointerType === "mouse") setActive(null);
            }}
            onFocus={(e) => {
              if (e.currentTarget.matches(":focus-visible")) setActive((i) => i ?? weekly.length - 1);
            }}
            onBlur={() => setActive(null)}
            onKeyDown={(e) => {
              const move = e.key === "ArrowLeft" ? -1 : e.key === "ArrowRight" ? 1 : 0;
              if (move === 0) return;
              e.preventDefault();
              setActive((i) => Math.min(weekly.length - 1, Math.max(0, (i ?? weekly.length) + move)));
            }}
          >
            {ticks.map((t) => (
              <i
                key={t}
                aria-hidden="true"
                className={cn("absolute inset-x-0 h-px", t === 0 ? "bg-line-strong" : "bg-line")}
                style={{ bottom: `${(t / top) * 100}%` }}
              />
            ))}
            <div className="absolute inset-0 flex" aria-hidden="true">
              {weekly.map((w, i) => (
                // 막대보다 넓은 칸 전체가 반응한다
                <div
                  key={w.week_start}
                  className={cn("flex h-full min-w-0 flex-1 items-end justify-center px-px", active === i && "bg-violet/8")}
                  onPointerEnter={() => setActive(i)}
                  onPointerDown={() => setActive(i)}
                >
                  <i
                    className={cn(
                      "block w-full max-w-5 rounded-t-[4px] transition-colors",
                      active === null || active === i ? "bg-violet" : "bg-lav",
                    )}
                    style={{ height: `${(minutes[i] / top) * 100}%` }}
                  />
                </div>
              ))}
            </div>

            {/* 가장 높은 주만 값을 바로 적는다 */}
            {peak >= 0 && active === null ? (
              <span
                aria-hidden="true"
                className="tabular pointer-events-none absolute mb-0.5 -translate-x-1/2 whitespace-nowrap bg-card px-1 text-[11.5px] leading-tight font-bold"
                style={{ bottom: `${(max / top) * 100}%`, left: `${at(peak)}%` }}
              >
                {formatMinutes(max, { compact: true })}
              </span>
            ) : null}

            <div role="status" className="pointer-events-none">
              {shown ? (
                <div
                  className="tabular absolute bottom-full z-10 mb-1 whitespace-nowrap rounded-[12px] border border-line-strong bg-card px-3 py-2 text-[12px] shadow-[0_4px_14px_rgba(43,42,74,.12)]"
                  style={tooltipSide(at(active!))}
                >
                  <b className="block text-[13.5px]">{formatMinutes(shown.metrics.completed_est_minutes)}</b>
                  <span className="block text-muted">{formatMonthDay(shown.week_start)} 주</span>
                  <span className="block text-muted">
                    {counts(shown.metrics)
                      .filter(([, n]) => n > 0)
                      .map(([label, n]) => `${label} ${n}`)
                      .join(" · ") || "기록 없음"}
                  </span>
                </div>
              ) : null}
            </div>
          </div>

          <div aria-hidden="true" className="tabular relative mt-1 h-4 text-[11px] text-muted">
            {monthLabels(weekly).map(({ i, label }) => (
              <span key={i} className="absolute -translate-x-1/2 whitespace-nowrap" style={{ left: `${at(i)}%` }}>
                {label}
              </span>
            ))}
          </div>
        </div>
      </div>

      <details className="mt-3 text-[13px]">
        <summary className="cursor-pointer text-[12.5px] font-medium text-violet-deep">표로 보기</summary>
        <div className="mt-2 overflow-x-auto">
          <table className="tabular w-full border-collapse whitespace-nowrap text-right">
            <thead className="text-[12px] text-muted">
              <tr>
                <th scope="col" className="py-1 text-left font-normal">
                  주
                </th>
                <th scope="col" className="px-1 font-normal">
                  완료 시간
                </th>
                {counts(weekly[0].metrics).map(([label]) => (
                  <th key={label} scope="col" className="px-1 font-normal">
                    {label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {weekly.map((w) => (
                <tr key={w.week_start} className="border-t border-line">
                  <th scope="row" className="py-1 text-left font-normal">
                    {formatMonthDay(w.week_start)}
                  </th>
                  <td className="px-1">{formatMinutes(w.metrics.completed_est_minutes, { compact: true })}</td>
                  {counts(w.metrics).map(([label, n]) => (
                    <td key={label} className="px-1">
                      {n}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}

/** 말풍선 자리. 양 끝에서는 카드 밖으로 나가지 않게 안쪽으로 펼친다 */
function tooltipSide(percent: number) {
  if (percent < 30) return { left: `${Math.max(0, percent - 5)}%` };
  if (percent > 70) return { right: `${Math.max(0, 95 - percent)}%` };
  return { left: `${percent}%`, transform: "translateX(-50%)" };
}

/** 달이 바뀌는 첫 주에만 달 이름을 붙인다. 첫 주가 다음 달과 너무 가까우면 뺀다 */
function monthLabels(weekly: Weekly) {
  const month = (i: number) => weekly[i].week_start.slice(5, 7);
  const labels = weekly.flatMap((_, i) => (i === 0 || month(i) !== month(i - 1) ? [{ i, label: `${Number(month(i))}월` }] : []));
  return labels.length > 1 && labels[1].i < 2 ? labels.slice(1) : labels;
}
