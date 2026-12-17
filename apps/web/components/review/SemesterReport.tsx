"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { btn } from "@/components/common/button-styles";
import { EmptyState } from "@/components/common/EmptyState";
import { Faint, GoalStages, Item, MetricTiles, Patterns } from "@/components/review/parts";
import { WeeklyMinutesChart } from "@/components/review/WeeklyMinutesChart";
import { useAskInChat } from "@/hooks/useAskInChat";
import { getSemesterReview } from "@/lib/api/reviews";
import { getSemesters } from "@/lib/api/semesters";
import { cn } from "@/lib/cn";
import { formatFullDate, formatMonthDay } from "@/lib/format";
import { queryKeys } from "@/lib/query-keys";
import { todaySeoul } from "@/lib/week";
import type { SemesterReview } from "@/types/api";

/**
 * 학기 리포트 (가이드 §4.5, service-policy 학기 말 리포트: 결과물 · 과정 · 나에게 맞는 방식 + 그래프 1~2개).
 * - 수치는 서버가 조회할 때마다 계산한다. 화면은 문장으로 옮기기만 하고 퍼센트·평가를 만들지 않는다.
 * - 학기가 막 끝난 뒤에도 그 학기가 먼저 보이게, 이미 시작한 학기 중 가장 최근 것을 처음에 고른다.
 */
export function SemesterReport() {
  const [pickedId, setPickedId] = useState<number | null>(null);
  const semesters = useQuery({
    queryKey: queryKeys.semesters,
    // 오늘 날짜는 렌더링 중에 읽지 않는다
    queryFn: async () => {
      const list = await getSemesters();
      const today = todaySeoul();
      return { list, initialId: (list.find((s) => s.start_date <= today) ?? list.at(-1))?.id ?? null };
    },
    staleTime: 0,
  });
  const id = pickedId ?? semesters.data?.initialId ?? null;
  const report = useQuery({
    queryKey: queryKeys.reviews.semester(id ?? 0),
    queryFn: () => getSemesterReview(id!),
    enabled: id !== null,
    staleTime: 0,
  });
  const chat = useAskInChat();

  if (semesters.isPending) return <Skeleton />;
  if (semesters.isError) return <Failed onRetry={() => void semesters.refetch()} />;
  const { list } = semesters.data;
  const semester = list.find((s) => s.id === id);
  if (!semester) {
    return <EmptyState title="아직 설정한 학기가 없어요" hint="채팅에서 AI와 학기를 정하면 여기에서 돌아볼 수 있어요." />;
  }

  return (
    <>
      <div className="flex flex-wrap items-center justify-center gap-x-2 gap-y-1 text-[14px]">
        {list.length > 1 ? (
          <select
            aria-label="학기 고르기"
            value={semester.id}
            onChange={(e) => setPickedId(Number(e.target.value))}
            className="rounded-full border border-line-strong bg-card px-3 py-1.5 font-bold outline-none focus:border-violet"
          >
            {list.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        ) : (
          <b>{semester.name}</b>
        )}
        <span className="tabular text-muted">
          {formatFullDate(semester.start_date)} – {formatFullDate(semester.end_date)}
        </span>
      </div>

      {report.isPending ? (
        <Skeleton />
      ) : report.isError ? (
        <Failed onRetry={() => void report.refetch()} />
      ) : report.data.counted_until === null ? (
        <EmptyState title="아직 시작하지 않은 학기예요" hint={`${formatMonthDay(semester.start_date)}부터 기록이 쌓여요.`} />
      ) : (
        <Report key={semester.id} report={report.data} countedUntil={report.data.counted_until} />
      )}

      <button
        type="button"
        onClick={() => chat.ask(`학기 #${semester.id} 회고하기`)}
        disabled={chat.disabled}
        className={cn(btn.outline, "w-full py-2.5")}
      >
        AI와 학기 돌아보기
      </button>
    </>
  );
}

function Report({ report, countedUntil }: { report: SemesterReview; countedUntil: string }) {
  const { metrics, goals, milestones, weekly, semester } = report;
  const ongoing = countedUntil < semester.end_date;
  const hasRecords = weekly.some((w) => Object.values(w.metrics).some((n) => n > 0));
  return (
    <ol className="flex flex-col gap-3">
      <Item n={1} title="학기 한 줄 요약">
        <p className="[overflow-wrap:anywhere]">{factLine(report)}</p>
        <p className="mt-1 text-[12.5px] text-muted">
          {ongoing ? `${formatMonthDay(countedUntil)}까지의 기록이에요.` : "학기 전체 기록이에요."}
        </p>
      </Item>

      <Item n={2} title="실제로 쌓인 결과">
        <dl className="tabular mb-2 grid grid-cols-2 gap-2 text-center">
          <Achieved label="달성한 목표" {...goals} />
          <Achieved label="끝낸 단계" {...milestones} />
        </dl>
        <MetricTiles metrics={metrics} />
        <GoalStages semesterId={semester.id} />
      </Item>

      <Item n={3} title="주마다 걸어온 과정">
        {hasRecords ? (
          <WeeklyMinutesChart weekly={weekly} ongoing={ongoing} />
        ) : (
          <Faint>아직 판단할 기록이 충분하지 않아요.</Faint>
        )}
      </Item>

      <Item n={4} title="나에게 맞는 방식">
        <p className="mb-2 text-[12.5px] text-muted">사용자가 알려 준 선호와 기록에서 추론한 패턴 · 지금 기준</p>
        <Patterns />
      </Item>
    </ol>
  );
}

function Achieved({ label, total, completed }: { label: string; total: number; completed: number }) {
  return (
    <div className="flex flex-col-reverse rounded-sm bg-lav-soft/50 py-2.5">
      <dt className="text-[12px] text-muted">{label}</dt>
      <dd>
        <b className="text-[20px]">{completed}</b>
        <span className="text-[13px] text-muted"> / {total}개</span>
      </dd>
    </div>
  );
}

/** 서버가 센 수치를 문장으로만 옮긴다 */
function factLine({ metrics: m, goals, milestones }: SemesterReview): string {
  // [개수, 이어지는 말, 끝맺는 말]
  const parts = (
    [
      [m.completed_task_count, "작업 N개를 완료하고", "작업 N개를 완료했어요"],
      [milestones.completed, "단계 N개를 끝내고", "단계 N개를 끝냈어요"],
      [goals.completed, "목표 N개를 달성하고", "목표 N개를 달성했어요"],
    ] as const
  ).filter(([n]) => n > 0);
  if (parts.length > 0) {
    const text = parts.map(([n, go, end], i) => (i === parts.length - 1 ? end : go).replace("N", String(n)));
    return `이 학기에 ${text.join(", ")}.`;
  }
  const tried = m.partial_task_count + m.postponed_task_count + m.skipped_task_count;
  return tried > 0 ? `이 학기에 작업 ${tried}개의 실행을 기록했어요.` : "판단할 실행 기록이 아직 부족해요.";
}

function Skeleton() {
  return <div className="h-40 animate-pulse rounded-[20px] bg-milk" role="status" aria-label="학기 리포트를 불러오는 중" />;
}

function Failed({ onRetry }: { onRetry: () => void }) {
  return (
    <div className="flex flex-col items-center gap-2 py-10 text-center" role="alert">
      <p className="text-[14px] text-muted">학기 리포트를 불러오지 못했어요.</p>
      <button type="button" onClick={onRetry} className={btn.outline}>
        다시 불러오기
      </button>
    </div>
  );
}
